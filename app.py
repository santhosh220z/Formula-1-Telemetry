import base64
import datetime

import dash
from dash import dcc, html, Input, Output, no_update
import pandas as pd
import plotly.graph_objects as go

from components import theme
from components.stint_plots import stint_evolution_figure
from components.tables import corner_frame, stint_frame, winner_cells
from components.telemetry_plots import telemetry_figure
from components.track_map import track_map_figure
from core import session_manager, telemetry_resampler
from core.telemetry_resampler import values_at_distance
from core.summary import lap_summary

SESSION_LABELS = {
    "Q": "Qualifying", "R": "Race",
    "S": "Sprint", "SQ": "Sprint Qualifying", "SS": "Sprint Shootout",
    "FP1": "Practice 1", "FP2": "Practice 2", "FP3": "Practice 3",
}

app = dash.Dash(__name__, suppress_callback_exceptions=True)
app.title = "Pit Wall Telemetry"

# Module-level caches replace st.cache_resource / st.cache_data. The dev server
# runs in one process, so plain dicts give us the same effect: sessions are
# loaded once and analysis artifacts are keyed on (year, event, code, drivers,
# laps) so dragging the follow slider only re-renders figures.
_SESSION_CACHE: dict = {}
_CANDIDATES_CACHE: dict = {}
_ANALYSIS_CACHE: dict = {}
_STINT_CACHE: dict = {}


def _cached_session(year, event, code):
    key = (year, event, code)
    session = _SESSION_CACHE.get(key)
    if session is None:
        session = session_manager.load_session(year, event, code)
        _SESSION_CACHE[key] = session
    return session


def _cached_candidates(year, event, code):
    key = (year, event, code)
    candidates = _CANDIDATES_CACHE.get(key)
    if candidates is None:
        candidates = session_manager.driver_candidates(_cached_session(year, event, code))
        _CANDIDATES_CACHE[key] = candidates
    return candidates


def _resolve_lap(session, lap_label, driver):
    if lap_label in (None, "fastest"):
        return session_manager.best_lap(session, driver)
    laps = session_manager.laps_of(session, driver)
    match = laps[laps["LapNumber"] == int(lap_label)]
    if match.empty:
        raise ValueError(f"Lap {lap_label} has no valid time for {driver}")
    return match.iloc[0]


def _analysis_bundle(year, event, code, driver_a, driver_b, lap_a, lap_b):
    key = (year, event, code, driver_a, driver_b, str(lap_a), str(lap_b))
    bundle = _ANALYSIS_CACHE.get(key)
    if bundle is not None:
        return bundle

    session = _cached_session(year, event, code)
    lap_obj_a = _resolve_lap(session, lap_a, driver_a)
    lap_obj_b = _resolve_lap(session, lap_b, driver_b)
    aligned = telemetry_resampler.build_aligned_telemetry(
        session, driver_a, driver_b, lap_a=lap_obj_a, lap_b=lap_obj_b
    )
    lap_time_a = float(lap_obj_a["LapTime"].total_seconds())
    lap_time_b = float(lap_obj_b["LapTime"].total_seconds())

    corners_df, rotation = session_manager.get_circuit_info(session)
    candidates = _cached_candidates(year, event, code)
    color_a = str(candidates.loc[driver_a, "color"])
    color_b = str(candidates.loc[driver_b, "color"])
    if driver_a == driver_b:
        base = color_b if color_b.lower() not in ("nan", "none") else theme.MUTED
        color_b = theme.variant(base)
    aligned["colors"] = {"a": color_a, "b": color_b}

    from core import corner_analyzer

    breakdown = corner_analyzer.corner_breakdown(aligned, corners_df)
    sectors = corner_analyzer.corner_advantage(aligned, breakdown)
    bundle = {
        "aligned": aligned,
        "breakdown": breakdown,
        "sectors": sectors,
        "corners_df": corners_df,
        "rotation": float(rotation) if rotation is not None else 0.0,
        "lap_times": {"a": lap_time_a, "b": lap_time_b},
        "summary": lap_summary(aligned, lap_time_a, lap_time_b),
    }
    _ANALYSIS_CACHE[key] = bundle
    return bundle


def _cached_stints(year, event, code):
    key = (year, event, code)
    data = _STINT_CACHE.get(key)
    if data is None:
        from core import tire_model

        session = _cached_session(year, event, code)
        stats, offsets = tire_model.stint_degradation(session)
        data = (stats, offsets, tire_model.valid_laps(session))
        _STINT_CACHE[key] = data
    return data


def _fmt_lap_precise(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes}:{seconds % 60:06.3f}"


def _auth_hint(detail: str) -> str:
    text = str(detail).lower()
    tokens = (
        "datanotloadederror",
        "sessionnotavailableerror",
        "no data for this session",
        "has not been loaded yet",
        "failed to load",
    )
    if not any(token in text for token in tokens):
        return ""
    return (
        "F1 now requires an F1 TV subscription to serve timing and telemetry data. "
        "Sign in once with your F1 TV account:\n\n"
        "venv\\Scripts\\python -m fastf1 auth f1tv --authenticate\n\n"
        "The stored login lasts about four days; after that run the command again. "
        "An active F1 TV Access, Pro or Premium plan is required."
    )


def _error(message, exc=None):
    children = [html.Div(message, className="pw-error")]
    hint = _auth_hint(exc if exc is not None else message)
    if hint:
        children.append(html.Pre(hint, className="pw-auth-hint"))
    return html.Div(children)


def _empty_figure(message: str = ""):
    fig = go.Figure()
    fig.update_layout(
        paper_bgcolor=theme.PANEL_BG,
        plot_bgcolor=theme.PANEL_BG,
        font=dict(color=theme.MUTED),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        margin=dict(l=10, r=10, t=10, b=10),
    )
    if message:
        fig.add_annotation(
            text=message, showarrow=False, x=0.5, y=0.5,
            xref="paper", yref="paper", font=dict(color=theme.MUTED, size=14),
        )
    return fig


app.layout = html.Div(
    className="pw-page",
    children=[
        dcc.Location(id="url", refresh=False),

        html.Div(
            className="pw-shell",
            children=[
                # Sidebar
                html.Div(
                    className="pw-sidebar",
                    children=[
                        html.H2("Pit Wall Telemetry"),
                        html.Div("Telemetry comparison console", className="pw-caption"),
                        html.Label("Season"),
                        dcc.Dropdown(id="season-year", clearable=False),
                        html.Label("Grand Prix"),
                        dcc.Dropdown(id="gp-select", clearable=False),
                        html.Label("Session"),
                        dcc.Dropdown(id="session-select", clearable=False),
                        html.Div(id="event-meta", className="pw-meta"),
                        dcc.Checklist(
                            id="corner-guides",
                            options=[{"label": " Corner guides", "value": "on"}],
                            value=["on"],
                            className="pw-toggle",
                        ),
                        html.Hr(className="pw-hr"),
                        html.Div(className="pw-status", children=[
                            html.Code("venv\\Scripts\\python -m fastf1 auth f1tv --authenticate"),
                            html.Br(),
                            "F1 gates telemetry behind an F1 TV account. Sign in once; "
                            "then streams come from the API or disk cache.",
                        ]),
                    ],
                ),

                # Main view
                html.Div(
                    className="pw-main",
                    children=[
                        html.Div(className="pw-pickers", children=[
                            html.Div(className="pw-picker-col", children=[
                                html.Label("Driver A"),
                                dcc.Dropdown(id="driver-a", clearable=False),
                                html.Label("Driver B"),
                                dcc.Dropdown(id="driver-b", clearable=False),
                            ]),
                            html.Div(className="pw-picker-col", children=[
                                html.Label("Lap A"),
                                dcc.Dropdown(id="lap-a", clearable=False),
                                html.Label("Lap B"),
                                dcc.Dropdown(id="lap-b", clearable=False),
                            ]),
                        ]),
                        html.Div(id="driver-cards"),
                        html.Div(id="stats-strip"),
                        html.H3("Synced telemetry", className="pw-section"),
                        dcc.Markdown("Zoom or pan any trace; every viewport moves together on the shared distance axis.", className="pw-note"),
                        dcc.Graph(id="telemetry-chart", config={"displayModeBar": False}),
                        html.H3("Lap position", className="pw-section"),
                        dcc.Slider(
                            id="follow-slider",
                            min=0, max=1, step=1, value=0,
                            marks={},
                            tooltip={"placement": "bottom", "always_visible": False},
                        ),
                        html.Div(id="pos-readout", className="pw-note"),
                        html.Div(className="pw-row", children=[
                            html.Div(className="pw-col", children=[
                                html.H3("Track & advantage", className="pw-section"),
                                dcc.Markdown("Segment colors: the faster driver in each corner-to-corner sector. Hover for the margin.", className="pw-note"),
                                dcc.Graph(id="track-map", config={"displayModeBar": False}),
                            ]),
                            html.Div(className="pw-col pw-col-wide", children=[
                                html.H3("Corner breakdown", className="pw-section"),
                                dcc.Markdown("Per corner: minimum speed, braking onset, throttle pick-up and the local time cost.", className="pw-note"),
                                html.Div(id="corner-table"),
                                dcc.Download(id="download-corner-csv"),
                            ]),
                        ]),
                        html.H3("Tyre stints", className="pw-section"),
                        dcc.Markdown("Dots carry compound color; a ring marks the first lap on a new set. Dotted lines are per-stint linear fits.", className="pw-note"),
                        html.Div(className="pw-row", children=[
                            html.Div(className="pw-col pw-col-wide", children=[
                                dcc.Graph(id="stint-chart", config={"displayModeBar": False}),
                            ]),
                            html.Div(className="pw-col", children=[
                                html.Div(id="stint-table"),
                                dcc.Download(id="download-stint-csv"),
                                html.Div(id="compound-offset-caption"),
                            ]),
                        ]),
                    ],
                ),
            ],
        ),
    ],
)


@app.callback(
    Output("season-year", "options"),
    Output("season-year", "value"),
    Input("url", "pathname"),
    prevent_initial_call=False,
)
def _load_years(_):
    years = list(range(datetime.date.today().year, 2019, -1))
    return [{"label": str(y), "value": y} for y in years], years[0]


@app.callback(
    Output("gp-select", "options"),
    Output("gp-select", "value"),
    Input("season-year", "value"),
    prevent_initial_call=True,
)
def _load_events(year):
    try:
        events = session_manager.available_events(year)
    except Exception:
        return [], None
    if not events:
        return [], None
    return [{"label": e, "value": e} for e in events], events[0]


@app.callback(
    Output("session-select", "options"),
    Output("session-select", "value"),
    Output("event-meta", "children"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    prevent_initial_call=True,
)
def _load_sessions(year, event):
    if not year or not event:
        return [], None, ""
    try:
        codes = session_manager.available_sessions(year, event)
    except Exception:
        codes = ["FP1", "FP2", "FP3", "Q", "R"]
    meta = ""
    try:
        m = session_manager.event_summary(year, event)
        parts = []
        if m.get("round"):
            parts.append(f"Round {m['round']}")
        if m.get("location"):
            parts.append(m["location"])
        if m.get("date"):
            parts.append(m["date"])
        meta = " \u00b7 ".join(parts)
    except Exception:
        pass
    return (
        [{"label": SESSION_LABELS.get(c, c), "value": c} for c in codes],
        codes[0] if codes else None,
        meta,
    )


@app.callback(
    Output("driver-a", "options"),
    Output("driver-a", "value"),
    Output("driver-b", "options"),
    Output("driver-b", "value"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    Input("session-select", "value"),
    prevent_initial_call=True,
)
def _load_drivers(year, event, code):
    if not (year and event and code):
        return [], None, [], None
    try:
        candidates = _cached_candidates(year, event, code)
    except Exception:
        return [], None, [], None
    if len(candidates) < 2:
        return [], None, [], None

    codes = list(candidates.index)
    options = [
        {"label": f"{c} \u2014 {candidates.loc[c, 'name']}", "value": c} for c in codes
    ]
    return options, codes[0], options, codes[1]


@app.callback(
    Output("driver-cards", "children"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    Input("session-select", "value"),
    Input("driver-a", "value"),
    Input("driver-b", "value"),
    prevent_initial_call=True,
)
def _render_driver_cards(year, event, code, driver_a, driver_b):
    if not (year and event and code and driver_a and driver_b):
        return html.Div()
    try:
        session = _cached_session(year, event, code)
        candidates = _cached_candidates(year, event, code)
    except Exception as exc:
        return _error(f"Session load failed: {exc}", exc)

    def card(driver_code, tag):
        if driver_code not in candidates.index:
            return html.Div()
        row = candidates.loc[driver_code]
        name = row["name"] if pd.notna(row["name"]) and str(row["name"]).strip() else driver_code
        team = row["team"] if pd.notna(row["team"]) else ""
        color = row.get("color", "#8B9097")
        if pd.isna(color):
            color = "#8B9097"
        photo = None
        try:
            image_bytes = session_manager.download_driver_headshot(session, driver_code, year, event)
        except Exception:
            image_bytes = None
        if image_bytes:
            src = "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")
            photo = html.Img(src=src, width=96, alt=f"Portrait of {name}", className="pw-driver-photo")
        return html.Div(
            className="pw-driver-card",
            children=[
                photo if photo is not None else html.Div(driver_code, className="pw-driver-photo-missing"),
                html.Div(className="pw-driver-info", children=[
                    html.Div(className="pw-driver-top", children=[
                        html.Span(className="pw-driver-dot", style={"background": color}),
                        html.Span(driver_code, className="pw-driver-code"),
                        html.Span(tag, className="pw-driver-tag"),
                    ]),
                    html.Div(name, className="pw-driver-name"),
                    html.Div(team, className="pw-driver-team"),
                ]),
            ],
        )

    return html.Div(
        className="pw-driver-cards",
        children=[card(driver_a, "A"), card(driver_b, "B")],
    )


@app.callback(
    Output("lap-a", "options"),
    Output("lap-a", "value"),
    Output("lap-b", "options"),
    Output("lap-b", "value"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    Input("session-select", "value"),
    Input("driver-a", "value"),
    Input("driver-b", "value"),
    prevent_initial_call=True,
)
def _build_lap_options(year, event, code, driver_a, driver_b):
    if not (year and event and code and driver_a and driver_b):
        return [], None, [], None
    try:
        session = _cached_session(year, event, code)
        laps_a = session_manager.laps_of(session, driver_a)
        laps_b = session_manager.laps_of(session, driver_b)
    except Exception:
        return [], None, [], None

    def options_for(laps):
        if laps.empty:
            return [], None
        opts = [{"label": "Fastest (default)", "value": "fastest"}]
        opts += [
            {"label": f"Lap {int(n)} \u00b7 {_fmt_lap_precise(float(t.total_seconds()))}", "value": int(n)}
            for n, t in zip(laps["LapNumber"], laps["LapTime"])
            if pd.notna(t)
        ]
        return opts, opts[0]["value"]

    opts_a, val_a = options_for(laps_a)
    opts_b, val_b = options_for(laps_b)
    return opts_a, val_a, opts_b, val_b


@app.callback(
    Output("telemetry-chart", "figure"),
    Output("track-map", "figure"),
    Output("stats-strip", "children"),
    Output("pos-readout", "children"),
    Output("follow-slider", "min"),
    Output("follow-slider", "max"),
    Output("follow-slider", "value"),
    Output("follow-slider", "marks"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    Input("session-select", "value"),
    Input("driver-a", "value"),
    Input("driver-b", "value"),
    Input("lap-a", "value"),
    Input("lap-b", "value"),
    Input("follow-slider", "value"),
    Input("corner-guides", "value"),
    prevent_initial_call=True,
)
def _run_analysis(year, event, code, driver_a, driver_b, lap_a, lap_b, follow_dist, guides):
    if not (year and event and code and driver_a and driver_b):
        empty = _empty_figure("Pick a season, Grand Prix, session and two drivers.")
        return empty, empty, html.Div("Select drivers and laps."), "", 0, 1, 0, {}

    if driver_a == driver_b and str(lap_a) == str(lap_b):
        empty = _empty_figure("Same driver on both sides \u2014 pick two different laps.")
        return (
            empty, empty,
            html.Div("Same driver on both sides: pick two different laps to compare a driver against themselves."),
            "", 0, 1, 0, {},
        )

    try:
        if not session_manager.has_timing_data(_cached_session(year, event, code)):
            empty = _empty_figure("This session has no lap timing data.")
            return (
                empty, empty,
                _error("This session loaded without lap timing data, so no telemetry comparison is possible.",
                       "timing data has not been loaded yet"),
                "", 0, 1, 0, {},
            )
    except Exception as exc:
        empty = _empty_figure("Lap timing data unavailable.")
        return empty, empty, _error(f"Lap timing data unavailable: {exc}", exc), "", 0, 1, 0, {}

    try:
        bundle = _analysis_bundle(year, event, code, driver_a, driver_b, lap_a, lap_b)
    except Exception as exc:
        empty = _empty_figure("Analysis failed for this driver/lap pair.")
        return (
            empty, empty,
            _error(f"Analysis failed: {exc}. Try different drivers or laps, or clear .fastf1_cache if data looks stale.", exc),
            "", 0, 1, 0, {},
        )

    aligned = bundle["aligned"]
    breakdown = bundle["breakdown"]
    grid = aligned["grid"]
    dist_min, dist_max = float(grid[0]), float(grid[-1])

    marks = {}
    if dist_max > dist_min:
        step = max(1, int((dist_max - dist_min) // 10))
        marks = {d: f"{d}" for d in range(int(dist_min), int(dist_max) + 1, step)}

    fd = follow_dist if follow_dist is not None else dist_min
    fd = max(dist_min, min(dist_max, float(fd)))

    telemetry_fig = telemetry_figure(
        aligned,
        corners=breakdown if "on" in (guides or []) else None,
        highlight=None,
        follow_distance=fd,
    )
    track_fig = track_map_figure(
        aligned, bundle["corners_df"], bundle["rotation"],
        bundle["sectors"], highlight_distance=None, follow_distance=fd,
    )

    lap_times = bundle["lap_times"]
    summary = bundle["summary"].set_index("driver")
    row_a, row_b = summary.loc[driver_a], summary.loc[driver_b]
    delta = lap_times["b"] - lap_times["a"]
    speed_a = "n/a" if pd.isna(row_a["top_speed_kmh"]) else f"{row_a['top_speed_kmh']:.0f} km/h"
    speed_b = "n/a" if pd.isna(row_b["top_speed_kmh"]) else f"{row_b['top_speed_kmh']:.0f} km/h"

    stats = html.Div(
        className="pw-stats",
        children=[
            html.Div(className="pw-stat", children=[
                html.Span(f"{driver_a} lap", className="pw-stat-k"),
                html.Span(_fmt_lap_precise(lap_times["a"]), className="pw-stat-v"),
            ]),
            html.Div(className="pw-stat", children=[
                html.Span(f"{driver_b} lap", className="pw-stat-k"),
                html.Span(_fmt_lap_precise(lap_times["b"]), className="pw-stat-v"),
            ]),
            html.Div(className="pw-stat", children=[
                html.Span("Lap delta (B-A)", className="pw-stat-k"),
                html.Span(f"{delta:+.3f} s", className="pw-stat-v accent"),
            ]),
            html.Div(className="pw-stat", children=[
                html.Span(f"{driver_a} top speed", className="pw-stat-k"),
                html.Span(speed_a, className="pw-stat-v"),
            ]),
            html.Div(className="pw-stat", children=[
                html.Span(f"{driver_b} top speed", className="pw-stat-k"),
                html.Span(speed_b, className="pw-stat-v"),
            ]),
        ],
    )

    pos = values_at_distance(aligned["a"], fd)
    readout = html.Div(
        className="pw-note",
        children=[
            f"Position: {fd:.0f} m \u00b7 "
            f"Speed {pos['speed']:.0f} km/h \u00b7 "
            f"Gear {pos['gear']:.0f} \u00b7 "
            f"Throttle {pos['throttle']:.0f}% \u00b7 "
            f"Brake {pos['brake']:.0f}%",
        ],
    )

    return telemetry_fig, track_fig, stats, readout, dist_min, dist_max, fd, marks


@app.callback(
    Output("corner-table", "children"),
    Output("download-corner-csv", "data"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    Input("session-select", "value"),
    Input("driver-a", "value"),
    Input("driver-b", "value"),
    Input("lap-a", "value"),
    Input("lap-b", "value"),
    prevent_initial_call=True,
)
def _corner_table(year, event, code, driver_a, driver_b, lap_a, lap_b):
    if not (year and event and code and driver_a and driver_b):
        return html.Div(), no_update
    if driver_a == driver_b and str(lap_a) == str(lap_b):
        return html.Div("Pick two different laps for a same-driver comparison."), no_update
    try:
        bundle = _analysis_bundle(year, event, code, driver_a, driver_b, lap_a, lap_b)
    except Exception:
        return html.Div(), no_update

    breakdown = bundle["breakdown"]
    frame = corner_frame(breakdown)
    styles = winner_cells(frame, breakdown)
    style_map = {}
    for r_i, row in styles.iterrows():
        for col, val in row.items():
            if val == "winner":
                style_map[(r_i, col)] = {"color": theme.ACCENT, "fontWeight": "600"}

    header = html.Thead(html.Tr([html.Th(c) for c in frame.columns]))
    rows = []
    for r_i, (_, row) in enumerate(frame.iterrows()):
        cells = [
            html.Td(str(row[col]), style=style_map.get((r_i, col), {}))
            for col in frame.columns
        ]
        rows.append(html.Tr(cells))
    table = html.Table([header, html.Tbody(rows)], className="pw-table")
    csv_text = frame.to_csv(index=False)
    return table, dict(content=csv_text, filename=f"corners-{year}-{code}.csv", type="text/csv")


@app.callback(
    Output("stint-chart", "figure"),
    Output("stint-table", "children"),
    Output("download-stint-csv", "data"),
    Output("compound-offset-caption", "children"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    Input("session-select", "value"),
    Input("driver-a", "value"),
    Input("driver-b", "value"),
    prevent_initial_call=True,
)
def _stints(year, event, code, driver_a, driver_b):
    if not (year and event and code and driver_a and driver_b):
        return _empty_figure("Pick two drivers to see their stints."), html.Div(), no_update, ""
    try:
        stats, offsets, all_laps = _cached_stints(year, event, code)
    except Exception as exc:
        return _empty_figure(), _error(f"Stint model unavailable: {exc}", exc), no_update, ""

    pair = [driver_a, driver_b]
    if not stats.empty:
        stats = stats[stats["driver"].isin(pair)]
    if not all_laps.empty:
        evolution = all_laps[all_laps["Driver"].isin(pair)]
    else:
        evolution = all_laps

    colors = {driver_a: theme.MUTED, driver_b: theme.MUTED}
    try:
        candidates = _cached_candidates(year, event, code)
        colors = {
            driver_a: str(candidates.loc[driver_a, "color"]),
            driver_b: str(candidates.loc[driver_b, "color"]),
        }
    except Exception:
        pass

    fig = stint_evolution_figure(evolution, stats, colors)

    if stats.empty:
        table = html.Div("No stint reached the 3-lap minimum in this session.", className="pw-note")
        csv = no_update
    else:
        sv = stint_frame(stats)
        header = html.Thead(html.Tr([html.Th(c) for c in sv.columns]))
        rows = [html.Tr([html.Td(str(row[c])) for c in sv.columns]) for _, row in sv.iterrows()]
        table = html.Table([header, html.Tbody(rows)], className="pw-table")
        csv = dict(
            content=sv.to_csv(index=False),
            filename=f"stints-{year}-{code}.csv",
            type="text/csv",
        )

    caption = ""
    if not offsets.empty:
        caption = "Compound medians vs fastest compound: " + "  ".join(
            f"{r['Compound']} {r['offset_s']:+.1f}s" for _, r in offsets.iterrows()
        )
    return fig, table, csv, caption


if __name__ == "__main__":
    app.run(debug=True)
