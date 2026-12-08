import datetime
import html
import io

import pandas as pd
import streamlit as st

from components import theme
from components.stint_plots import stint_evolution_figure
from components.tables import corner_frame, stint_frame, winner_cells
from components.telemetry_plots import telemetry_figure
from components.track_map import track_map_figure
from core import session_manager, telemetry_resampler
from core.summary import lap_summary

st.set_page_config(page_title="Pit Wall Telemetry", layout="wide")

try:
    css = open("style.css", encoding="utf-8").read()
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
except OSError:
    st.warning("style.css missing; falling back to default theme.")

SESSION_LABELS = {
    "Q": "Qualifying", "R": "Race",
    "S": "Sprint", "SQ": "Sprint Qualifying", "SS": "Sprint Shootout",
    "FP1": "Practice 1", "FP2": "Practice 2", "FP3": "Practice 3",
}


@st.cache_data(show_spinner="Loading race calendar…")
def _events(year: int) -> list:
    return session_manager.available_events(year)


@st.cache_data(show_spinner=False)
def _sessions(year: int, event: str) -> list:
    return session_manager.available_sessions(year, event)


@st.cache_data(show_spinner=False)
def _event_meta(year: int, event: str) -> dict:
    return session_manager.event_summary(year, event)


@st.cache_resource(show_spinner="Fetching session from F1 live timing (first load can take a minute)…")
def _session(year: int, event: str, code: str):
    return session_manager.load_session(year, event, code)


@st.cache_data(show_spinner=False)
def _drivers(year: int, event: str, code: str) -> pd.DataFrame:
    return session_manager.driver_candidates(_session(year, event, code))


@st.cache_data(show_spinner=False)
def _circuit(year: int, event: str, code: str):
    return session_manager.get_circuit_info(_session(year, event, code))


@st.cache_data(show_spinner=False)
def _lap_list(year: int, event: str, code: str, driver: str) -> pd.DataFrame:
    laps = session_manager.laps_of(_session(year, event, code), driver)
    return pd.DataFrame(
        {
            "lap": laps["LapNumber"].to_numpy(dtype=int),
            "time_s": laps["LapTime"].dt.total_seconds().to_numpy(),
        }
    )


@st.cache_data(show_spinner=False)
def _stints(year: int, event: str, code: str):
    from core import tire_model

    session = _session(year, event, code)
    stats, offsets = tire_model.stint_degradation(session)
    return stats, offsets, tire_model.valid_laps(session)


@st.cache_data(show_spinner="Aligning telemetry on the distance grid…")
def _analysis(year: int, event: str, code: str, driver_a: str, driver_b: str, lap_a: str, lap_b: str) -> dict:
    session = _session(year, event, code)

    def resolve(lap_label: str, driver: str):
        number = session_manager.parse_lap_label(lap_label)
        if number is None:
            return session_manager.best_lap(session, driver)
        laps = session_manager.laps_of(session, driver)
        match = laps[laps["LapNumber"] == number]
        if match.empty:
            raise ValueError(f"Lap {number} has no valid time for {driver}")
        return match.iloc[0]

    lap_obj_a = resolve(lap_a, driver_a)
    lap_obj_b = resolve(lap_b, driver_b)
    aligned = telemetry_resampler.build_aligned_telemetry(
        session, driver_a, driver_b, lap_a=lap_obj_a, lap_b=lap_obj_b
    )
    lap_times = {
        "a": float(lap_obj_a["LapTime"].total_seconds()),
        "b": float(lap_obj_b["LapTime"].total_seconds()),
    }

    from core import corner_analyzer

    corners_df, rotation = _circuit(year, event, code)
    candidates = _drivers(year, event, code)
    color_a = str(candidates.loc[driver_a, "color"])
    color_b = str(candidates.loc[driver_b, "color"])
    if driver_a == driver_b:
        base = color_b if color_b.lower() not in ("nan", "none") else theme.MUTED
        color_b = theme.variant(base)
    aligned["colors"] = {"a": color_a, "b": color_b}

    breakdown = corner_analyzer.corner_breakdown(aligned, corners_df)
    sectors = corner_analyzer.corner_advantage(aligned, breakdown)

    return {
        "aligned": aligned,
        "corners_df": corners_df,
        "rotation": float(rotation) if rotation is not None else 0.0,
        "breakdown": breakdown,
        "sectors": sectors,
        "summary": lap_summary(aligned, lap_times["a"], lap_times["b"]),
    }


def _format_lap(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes}:{seconds % 60:04.1f}"


def _format_lap_precise(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes}:{seconds % 60:06.3f}"


def _stats_strip(data: dict) -> str:
    summary = data["summary"].set_index("driver")
    aligned = data["aligned"]
    driver_a, driver_b = aligned["driver_a"], aligned["driver_b"]
    row_a, row_b = summary.loc[driver_a], summary.loc[driver_b]
    delta = data["summary"].attrs.get("delta_s", float("nan"))
    delta_text = "n/a" if pd.isna(delta) else f"{delta:+.3f} s"
    speed_a = "n/a" if pd.isna(row_a["top_speed_kmh"]) else f"{row_a['top_speed_kmh']:.0f} km/h"
    speed_b = "n/a" if pd.isna(row_b["top_speed_kmh"]) else f"{row_b['top_speed_kmh']:.0f} km/h"
    cells = [
        (f"{driver_a} lap", _format_lap_precise(row_a["lap_time_s"]), ""),
        (f"{driver_b} lap", _format_lap_precise(row_b["lap_time_s"]), ""),
        ("Lap delta (B-A)", delta_text, "accent"),
        (f"{driver_a} top speed", speed_a, ""),
        (f"{driver_b} top speed", speed_b, ""),
    ]
    parts = []
    for label, value, style_class in cells:
        class_name = f"pw-stat-v {style_class}".strip()
        parts.append(
            f'<div class="pw-stat"><span class="pw-stat-k">{html.escape(label)}</span>'
            f'<span class="{class_name}">{html.escape(value)}</span></div>'
        )
    return f'<div class="pw-stats">{"".join(parts)}</div>'


def _driver_card(year: int, event: str, session_code: str, code: str, row: pd.Series, tag: str) -> None:
    name = row["name"] if pd.notna(row["name"]) and str(row["name"]).strip() else code
    team = row["team"] if pd.notna(row["team"]) else ""
    color = row.get("color", "#8B9097")
    if pd.isna(color):
        color = "#8B9097"
    session = _session(year, event, session_code)
    image_bytes = session_manager.download_driver_headshot(session, code, year, event)
    image = io.BytesIO(image_bytes) if image_bytes else None

    with st.container(key=f"driver-card-{tag.lower()}"):
        photo_col, info_col = st.columns([1, 2], gap="small", vertical_alignment="center")
        with photo_col:
            if image:
                st.image(image, width=96, alt=f"Portrait of {name}")
            else:
                st.markdown(
                    f'<div class="pw-driver-photo-missing">{html.escape(code)}</div>',
                    unsafe_allow_html=True,
                )
        with info_col:
            st.markdown(
                f'<div class="pw-driver-info">'
                f'<div class="pw-driver-top">'
                f'<span class="pw-driver-dot" style="background:{html.escape(str(color))};"></span>'
                f'<span class="pw-driver-code">{html.escape(code)}</span>'
                f'<span class="pw-driver-tag">{tag}</span>'
                f'</div>'
                f'<div class="pw-driver-name">{html.escape(str(name))}</div>'
                f'<div class="pw-driver-team">{html.escape(str(team))}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )


_AUTH_HINT_TOKENS = (
    "datanotloadederror",
    "sessionnotavailableerror",
    "no data for this session",
    "has not been loaded yet",
    "failed to load",
)


def _auth_hint(detail: str) -> None:
    text = detail.lower()
    if not any(token in text for token in _AUTH_HINT_TOKENS):
        return
    st.info(
        "F1 now requires an F1 TV subscription to serve timing and telemetry data. "
        "Sign in once with your F1 TV account:\n\n"
        "`venv\\Scripts\\python -m fastf1 auth f1tv --authenticate`\n\n"
        "The stored login lasts about four days; after that run the command again. "
        "An active F1 TV Access, Pro or Premium plan is required. Reload the page "
        "after signing in; the first load may still take a minute."
    )


def _section(title: str):
    st.markdown(f'<div class="pw-section">{title}</div>', unsafe_allow_html=True)


def _winner_style(frame, breakdown):
    markers = winner_cells(frame, breakdown)
    css = markers.replace({"winner": f"color: {theme.ACCENT}; font-weight: 600;"})
    return frame.style.apply(lambda _: css, axis=None)


def _table_height(rows: int) -> int:
    return min(700, 80 + 35 * max(rows, 1))


def _main_view(triple: dict):
    year, event, code = triple["year"], triple["event"], triple["code"]
    try:
        candidates = _drivers(year, event, code)
    except Exception as exc:
        _auth_hint(f"{type(exc).__name__}: {exc}")
        st.error(f"Session load failed: {exc}")
        return

    if len(candidates) < 2:
        st.error("This session does not have two drivers with recorded telemetry.")
        return

    try:
        has_timing = session_manager.has_timing_data(_session(year, event, code))
    except Exception as exc:
        _auth_hint(f"{type(exc).__name__}: {exc}")
        st.error(f"Lap timing data is unavailable for this session: {exc}")
        return
    if not has_timing:
        _auth_hint("timing data has not been loaded yet")
        st.error("This session loaded without lap timing data, so no telemetry comparison is possible.")
        return

    key_ctx = f"{year}-{event}-{code}"
    params = st.query_params
    col_a, col_b = st.columns(2, gap="small")
    with col_a:
        driver_a = st.selectbox(
            "Driver A", candidates.index,
            index=_restore_index(params, "drv_a", list(candidates.index)),
            key=f"driver-a-{key_ctx}",
        )
    with col_b:
        driver_b = st.selectbox(
            "Driver B", candidates.index,
            index=_restore_index(params, "drv_b", list(candidates.index), 1),
            key=f"driver-b-{key_ctx}",
        )
    if driver_a == driver_b:
        st.info("Same driver on both sides: this compares two of their laps against each other.")

    with col_a:
        _driver_card(year, event, code, driver_a, candidates.loc[driver_a], "A")
    with col_b:
        _driver_card(year, event, code, driver_b, candidates.loc[driver_b], "B")

    try:
        laps_a = _lap_list(year, event, code, driver_a)
        laps_b = _lap_list(year, event, code, driver_b)
    except Exception as exc:
        _auth_hint(f"{type(exc).__name__}: {exc}")
        st.error(f"Lap metadata failed: {exc}")
        return

    if laps_a.empty or laps_b.empty:
        missing = driver_a if laps_a.empty else driver_b
        st.warning(f"{missing} has no timed laps in this session; pick another driver to compare.")
        return

    options_a = ["Fastest (default)"] + [f"Lap {int(n)} · {_format_lap(t)}" for n, t in zip(laps_a["lap"], laps_a["time_s"])]
    options_b = ["Fastest (default)"] + [f"Lap {int(n)} · {_format_lap(t)}" for n, t in zip(laps_b["lap"], laps_b["time_s"])]
    with col_a:
        lap_a = st.selectbox("Lap A", options_a, index=_restore_index(params, "lap_a", options_a), key=f"lap-a-{key_ctx}-{driver_a}-a")
    with col_b:
        lap_b = st.selectbox("Lap B", options_b, index=_restore_index(params, "lap_b", options_b), key=f"lap-b-{key_ctx}-{driver_b}-b")

    if driver_a == driver_b and lap_a == lap_b:
        st.warning("Lap A and Lap B are the same lap; pick two different laps for a same-driver comparison.")
        return

    st.query_params.update(
        year=str(year), gp=event, code=code,
        drv_a=driver_a, drv_b=driver_b, lap_a=lap_a, lap_b=lap_b,
    )

    with st.spinner("Composing analysis…"):
        try:
            data = _analysis(year, event, code, driver_a, driver_b, lap_a, lap_b)
        except Exception as exc:
            _auth_hint(f"{type(exc).__name__}: {exc}")
            st.error(f"Analysis failed on this session: {exc}. Try different drivers, laps, or clear .fastf1_cache if data looks stale.")
            return

    colors = data["aligned"].get("colors", {"a": "#8B9097", "b": "#8B9097"})
    pair_ctx = f"{key_ctx}-{driver_a}-{driver_b}"
    corner_state = st.session_state.get(f"corner-table-{pair_ctx}")
    selected_rows = []
    if isinstance(corner_state, dict):
        selected_rows = (corner_state.get("selection") or {}).get("rows", [])
    selected_corner = (
        data["breakdown"].iloc[selected_rows[0]]
        if selected_rows and selected_rows[0] < len(data["breakdown"])
        else None
    )
    highlight = float(selected_corner["corner_distance"]) if selected_corner is not None else None
    guides = data["breakdown"] if triple.get("guides", True) else None
    head = f"""
    <div class="pw-head">
      <div class="pw-event">{event} &middot; {SESSION_LABELS.get(code, code)} {year}</div>
      <div class="pw-meta">delta = B minus A &middot; positive means driver A faster at that point in the lap</div>
    </div>
    <div style="display:flex; gap:10px; margin:10px 0 2px 0;">
      <span class="pw-chip"><span class="pw-dot" style="background:{colors['a']};"></span>{driver_a}<span class="pw-tag">A</span></span>
      <span class="pw-chip"><span class="pw-dot" style="background:{colors['b']};"></span>{driver_b}<span class="pw-tag">B</span></span>
    </div>
    """
    st.markdown(head, unsafe_allow_html=True)
    st.markdown(_stats_strip(data), unsafe_allow_html=True)

    _section("Synced telemetry")
    st.markdown('<div class="pw-note">Zoom or pan any trace; every viewport moves together on the shared distance axis.</div>', unsafe_allow_html=True)
    st.plotly_chart(
        telemetry_figure(data["aligned"], corners=guides, highlight=highlight),
        width="stretch", config={"displayModeBar": False},
    )

    map_col, table_col = st.columns([5, 7], gap="small")
    with map_col:
        _section("Track &amp; advantage")
        st.markdown('<div class="pw-note">Segment colors: the faster driver in each corner-to-corner sector. Hover for the margin.</div>', unsafe_allow_html=True)
        st.plotly_chart(
            track_map_figure(
                data["aligned"], data["corners_df"], data["rotation"],
                data["sectors"], highlight_distance=highlight,
            ),
            width="stretch", config={"displayModeBar": False},
        )
    with table_col:
        _section("Corner breakdown")
        st.markdown('<div class="pw-note">Per corner: minimum speed, braking onset, throttle pick-up and the local time cost. Select a row to focus it on the map and telemetry.</div>', unsafe_allow_html=True)
        corner_view = corner_frame(data["breakdown"])
        st.dataframe(
            _winner_style(corner_view, data["breakdown"]),
            hide_index=True,
            height=_table_height(len(corner_view)),
            key=f"corner-table-{pair_ctx}",
            on_select="rerun",
            selection_mode="single-row",
        )
        st.download_button(
            "Download corner CSV",
            corner_view.to_csv(index=False).encode("utf-8"),
            file_name=f"corners-{year}-{code}.csv",
            mime="text/csv",
            key=f"corner-csv-{pair_ctx}",
        )

    _section("Tyre stints")
    st.markdown('<div class="pw-note">Dots carry compound color; a ring marks the first lap on a new set. Dotted lines are per-stint linear fits.</div>', unsafe_allow_html=True)
    try:
        all_stats, offsets, all_laps = _stints(year, event, code)
    except Exception as exc:
        _auth_hint(f"{type(exc).__name__}: {exc}")
        st.warning(f"Stint model unavailable: {exc}")
        all_stats, offsets, all_laps = pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    pair = [driver_a, driver_b]
    if not all_stats.empty:
        stats = all_stats[all_stats["driver"].isin(pair)]
    else:
        stats = all_stats
    if not all_laps.empty:
        evolution = all_laps[all_laps["Driver"].isin(pair)]
    else:
        evolution = all_laps
    stint_colors = {driver_a: colors["a"], driver_b: colors["b"]}
    _left, _right = st.columns([7, 5], gap="small")
    with _left:
        st.plotly_chart(
            stint_evolution_figure(evolution, stats, stint_colors),
            width="stretch", config={"displayModeBar": False},
        )
    with _right:
        if stats.empty:
            st.info("No stint reached the 3-lap minimum in this session, so there are no fits to tabulate; lap points still render on the left.")
        else:
            stint_view = stint_frame(stats)
            st.dataframe(
                stint_view,
                hide_index=True,
                height=_table_height(len(stint_view)),
                key=f"stint-table-{pair_ctx}",
            )
            st.download_button(
                "Download stint CSV",
                stint_view.to_csv(index=False).encode("utf-8"),
                file_name=f"stints-{year}-{code}.csv",
                mime="text/csv",
                key=f"stint-csv-{pair_ctx}",
            )
        if not offsets.empty:
            offset_text = "  ".join(
                f"{row['Compound']} {row['offset_s']:+.1f}s" for _, row in offsets.iterrows()
            )
            st.caption(f"Compound medians vs fastest compound: {offset_text}")


def _restore_index(params, key: str, options: list, default: int = 0) -> int:
    value = params.get(key)
    if value in options:
        return options.index(value)
    return default


def _param_int(params, key: str, allowed: list):
    try:
        value = int(params.get(key, ""))
    except (TypeError, ValueError):
        return None
    return value if value in allowed else None


def _sidebar() -> dict:
    st.sidebar.title("Pit Wall Telemetry")
    st.sidebar.caption("Telemetry comparison console")

    params = st.query_params

    years = list(range(datetime.date.today().year, 2019, -1))
    year = _param_int(params, "year", years)
    if year is None:
        year = years[0]
    year = st.sidebar.selectbox("Season", years, index=years.index(year), key="season-year")
    st.query_params.update(year=str(year))

    triple = {"year": year, "event": None, "code": None}
    try:
        events = _events(year)
    except Exception as exc:
        st.sidebar.error(f"Race calendar unavailable: {exc}")
        return triple
    if not events:
        st.sidebar.warning("No events found for this season yet.")
        return triple

    event = st.sidebar.selectbox(
        "Grand Prix", events, index=_restore_index(params, "gp", events), key=f"gp-{year}",
    )
    try:
        meta = _event_meta(year, event)
    except Exception:
        meta = None
    if meta:
        date_text = f" · {meta['date']}" if meta.get("date") else ""
        st.sidebar.caption(f"Round {meta['round']} · {meta['location']}{date_text}")
    try:
        codes = _sessions(year, event)
    except Exception as exc:
        st.sidebar.warning(f"Session list unavailable ({exc}); showing default sessions.")
        codes = ["FP1", "FP2", "FP3", "Q", "R"]
    default_index = codes.index("Q") if "Q" in codes else 0
    code_label = st.sidebar.selectbox(
        "Session", codes, format_func=lambda c: SESSION_LABELS.get(c, c),
        index=_restore_index(params, "code", codes, default_index),
        key=f"session-{year}-{event}",
    )
    st.query_params.update(gp=event, code=code_label)
    guides = st.sidebar.toggle(
        "Corner guides", value=True, key="corner-guides",
        help="Dotted apex lines and corner windows on the telemetry chart.",
    )
    triple = {"year": year, "event": event, "code": code_label, "guides": guides}
    st.sidebar.markdown(
        '<div class="pw-status">F1 gates this data behind an F1 TV account. Sign in once with '
        '<code>venv\\Scripts\\python -m fastf1 auth f1tv --authenticate</code>; after that streams come from the API or disk cache.</div>',
        unsafe_allow_html=True,
    )
    return triple


triple = _sidebar()
if triple["event"] is None:
    st.info("Select a season, Grand Prix and session from the sidebar to load telemetry.")
    st.stop()

_main_view(triple)
