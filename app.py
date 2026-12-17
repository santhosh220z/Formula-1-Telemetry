import base64
import datetime
import os
from urllib.parse import parse_qs, quote

import dash
from dash import dcc, html, Input, Output, State, no_update, callback_context
import pandas as pd
import plotly.graph_objects as go
from flask import session as flask_session, redirect as flask_redirect, request as flask_request

from components import theme
from components import landing
from components import login
from components import minitabs
from components.stint_plots import stint_evolution_figure
from components.tables import corner_frame, stint_frame, winner_cells
from components.telemetry_plots import telemetry_figure
from components.track_map import track_map_figure
from components.animated_figures import (
    build_telemetry_frames,
    build_track_map_frames,
    add_animation_controls,
)
from core import f1_auth, session_manager, telemetry_resampler
from core.telemetry_resampler import values_at_distance
from core.summary import lap_summary

SESSION_LABELS = {
    "Q": "Qualifying", "R": "Race",
    "S": "Sprint", "SQ": "Sprint Qualifying", "SS": "Sprint Shootout",
    "FP1": "Practice 1", "FP2": "Practice 2", "FP3": "Practice 3",
}

# Original angular speed-streak mark. Deliberately not a reproduction of the
# Formula 1 logo: it reads as forward motion without borrowing trademark.
_BRAND_MARK_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="34" height="32" viewBox="0 0 31 32">
  <path d="M0 27 L9 5 L13 5 L4 27 Z" fill="#E10600"/>
  <path d="M9 27 L18 5 L22 5 L13 27 Z" fill="#E10600" fill-opacity="0.72"/>
  <path d="M18 27 L27 5 L31 5 L22 27 Z" fill="#E10600" fill-opacity="0.44"/>
</svg>
""".strip()


def _brand_mark() -> html.Img:
    payload = base64.b64encode(_BRAND_MARK_SVG.encode("utf-8")).decode("ascii")
    return html.Img(
        src="data:image/svg+xml;base64," + payload,
        className="pw-brand-mark",
        alt="Pit Wall Telemetry mark",
    )


app = dash.Dash(__name__, suppress_callback_exceptions=True)
app.title = "Pit Wall Telemetry"

# ---- Authentication --------------------------------------------------------
# Server-side session secret. Override with PIT_WALL_SECRET_KEY in production.
app.server.secret_key = os.environ.get(
    "PIT_WALL_SECRET_KEY", "pit-wall-dev-secret-change-in-production"
)
app.server.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

_PUBLIC_PATHS = ("/", "/login", "/auth/login", "/auth/logout")
_OPEN_PREFIXES = ("/assets/", "/_reload-hash", "/_favicon.ico")
# Dash callback outputs the anonymous landing/login shell may invoke.
_ANON_OUTPUTS = {"page-container.children", "url.pathname"}

_LOGIN_ERRORS = {
    "1": "Please sign in to access the console.",
    "expired": "Your F1 TV session expired. Sign in again.",
    "missing": "Enter your F1 TV email and password.",
    "server": "Sign-in failed unexpectedly. Try again.",
}

# Last known F1 TV authentication posture, surfaced in the top bar.
_AUTH_STATE = {"mode": "unknown"}


def _is_authenticated() -> bool:
    return bool(flask_session.get("authenticated"))


def _auth_check() -> tuple[bool, str]:
    """Return (usable, error_code) for the stored F1 TV token."""
    try:
        status = f1_auth.status()
    except Exception:
        return False, "server"
    if not status.get("valid"):
        return False, "expired" if status.get("has_token") else "missing"
    return True, ""


def _safe_next(candidate) -> str:
    """Only allow local dashboard paths as the post-login target."""
    if not candidate:
        return "/dash"
    candidate = str(candidate)
    path = candidate.split("?", 1)[0]
    if (
        not candidate.startswith("/")
        or candidate[1:2] in ("/", "\\")
        or any(ord(ch) < 32 for ch in candidate)
        or path in ("/login", "/auth/login", "/auth/logout", "/")
    ):
        return "/dash"
    return candidate


@app.server.before_request
def _auth_guard():
    """Block unauthenticated access to every route except public ones."""
    path = flask_request.path
    if path in _PUBLIC_PATHS or path.startswith(_OPEN_PREFIXES):
        return None
    if path.startswith("/_dash-"):
        if _is_authenticated():
            pass  # authenticated Dash routes still go through the token check
        elif path == "/_dash-update-component":
            payload = flask_request.get_json(silent=True) or {}
            if str(payload.get("output", "")) in _ANON_OUTPUTS:
                return None
            return flask_redirect("/login?next=%2Fdash")
        else:
            return None  # layout/dependencies/suites render the public shell
    if not _is_authenticated():
        target = path
        if flask_request.query_string:
            target += "?" + flask_request.query_string.decode("utf-8", "replace")
        return flask_redirect("/login?next=" + quote(target, safe=""))
    ok, code = _auth_check()
    if not ok:
        flask_session.clear()
        _AUTH_STATE["mode"] = "required"
        return flask_redirect(f"/login?error={code}")
    _AUTH_STATE["mode"] = "ok"
    return None


@app.server.route("/auth/login", methods=["POST"])
def _auth_login():
    next_url = _safe_next(flask_request.form.get("next"))
    if flask_request.form.get("use_stored"):
        ok, code = _auth_check()
        if ok:
            flask_session["authenticated"] = True
            _AUTH_STATE["mode"] = "ok"
            return flask_redirect(next_url)
        flask_session["login_error"] = _LOGIN_ERRORS.get(code, _LOGIN_ERRORS["server"])
        return flask_redirect("/login")
    username = (flask_request.form.get("username") or "").strip()
    password = flask_request.form.get("password") or ""
    if not username or not password:
        flask_session["login_error"] = _LOGIN_ERRORS["missing"]
        return flask_redirect("/login")
    try:
        result = f1_auth.sign_in(username, password)
    except f1_auth.F1AuthError as exc:
        flask_session["login_error"] = (
            "Direct email/password login may not be supported by F1 TV. "
            "Please run the CLI auth first:\n"
            "venv\\Scripts\\python -m fastf1 auth f1tv --authenticate\n"
            "Then click \"Continue with saved F1 TV token\" below.\n\n"
            f"Original error: {exc}"
        )
        return flask_redirect("/login")
    except Exception:
        app.logger.exception("Unexpected F1 TV sign-in failure")
        flask_session["login_error"] = _LOGIN_ERRORS["server"]
        return flask_redirect("/login")
    if not result.get("valid", False):
        flask_session["login_error"] = (
            "Your F1 TV credentials or subscription are not valid. "
            "Try running the CLI auth first:\n"
            "venv\\Scripts\\python -m fastf1 auth f1tv --authenticate\n"
            "Then click \"Continue with saved F1 TV token\" below."
        )
        return flask_redirect("/login")
    flask_session["authenticated"] = True
    _AUTH_STATE["mode"] = "ok"
    return flask_redirect(next_url)


@app.server.route("/auth/logout", methods=["GET", "POST"])
def _auth_logout():
    flask_session.clear()
    try:
        f1_auth.sign_out()
    except Exception:
        app.logger.exception("Could not clear the stored F1 TV token")
    _AUTH_STATE["mode"] = "required"
    return flask_redirect("/login")

_SESSION_CACHE: dict = {}
_CANDIDATES_CACHE: dict = {}
_ANALYSIS_CACHE: dict = {}
_FRAME_CACHE: dict = {}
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
        "Sign in once at /login with your F1 TV account; the stored login lasts "
        "about four days. An active F1 TV Access, Pro or Premium plan is required.\n\n"
        "Headless fallback:\n"
        "venv\\Scripts\\python -m fastf1 auth f1tv --authenticate"
    )


def _auth_state_update(detail: str) -> None:
    _AUTH_STATE["mode"] = "required" if _auth_hint(detail) else "unknown"


def _auth_chip() -> html.Div:
    mode = _AUTH_STATE.get("mode", "unknown")
    if mode == "ok":
        return html.Div(
            className="pw-status-chip is-live",
            children=[
                html.Span(className="pw-dot"),
                "F1 TV connected",
                html.A("Sign out", href="/auth/logout", className="pw-chip-link"),
            ],
        )
    if mode == "required":
        return html.Div(
            className="pw-status-chip is-error",
            children=[
                html.Span(className="pw-dot"),
                "F1 TV sign-in required",
                html.A("Sign in", href="/login", className="pw-chip-link"),
            ],
        )
    return html.Div(
        className="pw-status-chip",
        children=[html.Span(className="pw-dot"), "F1 TV not checked"],
    )


def _error(message, exc=None):
    children = [html.Div(message, className="pw-error")]
    hint = _auth_hint(exc if exc is not None else message)
    if hint:
        children.append(html.Pre(hint, className="pw-auth-hint"))
    return html.Div(children)


def _empty_state(title: str, body: str = "") -> html.Div:
    return html.Div(
        className="pw-empty",
        children=[
            html.Div(title, className="pw-empty-title"),
            html.Div(body, className="pw-empty-body") if body else None,
        ],
    )


def _empty_figure(message: str = "") -> go.Figure:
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
            xref="paper", yref="paper", font=dict(color=theme.MUTED, size=13),
        )
    return fig


def _legend_item(color: str, label: str, shape: str = "bar") -> html.Div:
    swatch_class = "pw-legend-swatch is-dot" if shape == "dot" else "pw-legend-swatch"
    return html.Div(
        className="pw-legend-item",
        children=[
            html.Span(className=swatch_class, style={"background": color}),
            html.Span(label),
        ],
    )


def _track_legend(aligned: dict) -> html.Div:
    colors = aligned.get("colors", {})
    return html.Div(
        className="pw-legend",
        children=[
            _legend_item(theme.dark_safe(colors.get("a", theme.MUTED)), aligned["driver_a"]),
            _legend_item(theme.dark_safe(colors.get("b", theme.MUTED)), aligned["driver_b"]),
            html.Div("Segment colour marks the faster driver in each sector", className="pw-legend-note"),
        ],
    )


# ============================================================================
# Dashboard layout (extracted into a function so it can be routed to)
# ============================================================================

def dashboard_layout() -> html.Div:
    """The full telemetry dashboard — mounted at any path other than `/`."""

    return html.Div(
        className="pw-page",
        children=[
            # ---- Top bar ------------------------------------------------------
            html.Header(
                className="pw-topbar pw-anim-enter",
                children=[
                    html.Div(
                        className="pw-brand",
                        children=[
                            _brand_mark(),
                            html.Div(
                                className="pw-brand-text",
                                children=[
                                    html.Div("Pit Wall Telemetry", className="pw-brand-name"),
                                    html.Div("F1 comparison console", className="pw-brand-sub"),
                                ],
                            ),
                        ],
                    ),
                    html.Div(
                        className="pw-topbar-context",
                        children=[
                            html.Div(id="topbar-context", className="pw-topbar-chips"),
                            html.Div(id="topbar-session", className="pw-topbar-chips"),
                        ],
                    ),
                    html.Div(id="auth-status", className="pw-auth-status", children=[_auth_chip()]),
                ],
            ),

            html.Div(
                className="pw-shell",
                children=[
                    # ---- Control rail --------------------------------------------
                    html.Aside(
                        className="pw-sidebar pw-anim-enter pw-anim-enter-1",
                        children=[
                            html.Div(
                                className="pw-rail-group",
                                children=[
                                    html.Div("Event", className="pw-rail-title"),
                                    html.Div(
                                        className="pw-field",
                                        children=[
                                            html.Label("Season", className="pw-label", htmlFor="season-year"),
                                            dcc.Dropdown(id="season-year", clearable=False),
                                        ],
                                    ),
                                    html.Div(
                                        className="pw-field",
                                        children=[
                                            html.Label("Grand Prix", className="pw-label", htmlFor="gp-select"),
                                            dcc.Dropdown(id="gp-select", clearable=False),
                                        ],
                                    ),
                                    html.Div(
                                        className="pw-field",
                                        children=[
                                            html.Label("Session", className="pw-label", htmlFor="session-select"),
                                            dcc.Dropdown(id="session-select", clearable=False),
                                        ],
                                    ),
                                    html.Div(id="event-meta", className="pw-meta"),
                                ],
                            ),

                            html.Div(
                                className="pw-rail-group",
                                children=[
                                    html.Div("Drivers", className="pw-rail-title"),
                                    html.Div(
                                        className="pw-field",
                                        children=[
                                            html.Label("Driver A", className="pw-label", htmlFor="driver-a"),
                                            dcc.Dropdown(id="driver-a", clearable=False),
                                        ],
                                    ),
                                    html.Div(
                                        className="pw-field",
                                        children=[
                                            html.Label("Lap A", className="pw-label", htmlFor="lap-a"),
                                            dcc.Dropdown(id="lap-a", clearable=False),
                                        ],
                                    ),
                                    html.Div(
                                        className="pw-field",
                                        children=[
                                            html.Label("Driver B", className="pw-label", htmlFor="driver-b"),
                                            dcc.Dropdown(id="driver-b", clearable=False),
                                        ],
                                    ),
                                    html.Div(
                                        className="pw-field",
                                        children=[
                                            html.Label("Lap B", className="pw-label", htmlFor="lap-b"),
                                            dcc.Dropdown(id="lap-b", clearable=False),
                                        ],
                                    ),
                                ],
                            ),

                            html.Div(
                                className="pw-rail-group",
                                children=[
                                    html.Div("Data access", className="pw-rail-title"),
                                    html.P(
                                        "F1 gates telemetry behind an F1 TV account. Sign in once at "
                                        "/login, then sessions stream from the API or the local disk cache.",
                                        className="pw-rail-note",
                                    ),
                                    html.A(
                                        "Open F1 TV sign-in",
                                        href="/login",
                                        className="pw-rail-link",
                                    ),
                                ],
                            ),
                        ],
                    ),

                    # ---- Main column ---------------------------------------------
                    html.Main(
                        className="pw-main",
                        children=[
                            html.Div(
                                className="pw-content",
                                children=[
                                    # Verdict band
                                    html.Div(id="driver-cards", className="pw-verdict pw-anim-enter pw-anim-enter-2"),

                                    # KPI strip
                                    html.Div(id="stats-strip", className="pw-mt-5 pw-anim-enter pw-anim-enter-3"),

                                    # ---- Minitab navigation ----------------------
                                    minitabs.minitab_nav(),

                                    # Telemetry section
                                    html.Div(
                                        id="minitab-section-telemetry",
                                        className="pw-minitab-section",
                                        style={"display": "block"},
                                        children=[
                                            html.Div(
                                                className="pw-panel pw-mt-5 pw-anim-enter pw-anim-enter-4",
                                                children=[
                                                    dcc.Store(id="replay-store"),
                                                    html.Div(
                                                        className="pw-panel-head",
                                                        children=[
                                                            html.Div("Synced telemetry", className="pw-panel-title"),
                                                            html.Div(
                                                                className="pw-panel-controls",
                                                                children=[
                                                                    dcc.Checklist(
                                                                        id="corner-guides",
                                                                        options=[{"label": " Corner guides", "value": "on"}],
                                                                        value=["on"],
                                                                        className="pw-toggle",
                                                                        style={"marginLeft": "auto"},
                                                                    ),
                                                                    html.Button(
                                                                        "Replay",
                                                                        id="btn-replay",
                                                                        className="pw-btn pw-btn-ghost",
                                                                        n_clicks=0,
                                                                        title="Animate the follow-along crosshair",
                                                                    ),
                                                                ],
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div(
                                                        className="pw-panel-body pw-panel-body-flush",
                                                        children=[
                                                            dcc.Loading(
                                                                id="loading-telemetry",
                                                                type="circle",
                                                                color="var(--f1-red-bright)",
                                                                children=[
                                                                    dcc.Graph(
                                                                        id="telemetry-chart",
                                                                        config={"displayModeBar": False},
                                                                    ),
                                                                ],
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div(
                                                        className="pw-panel-head",
                                                        style={"borderTop": "1px solid var(--pit-line)", "borderBottom": "none"},
                                                        children=[
                                                            html.Div("Lap position", className="pw-panel-title"),
                                                            html.Div(
                                                                "Drag to scrub the lap; the map and readout follow.",
                                                                className="pw-panel-note",
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div(
                                                        className="pw-panel-body",
                                                        children=[
                                                            html.Div(
                                                                className="pw-follow",
                                                                children=[
                                                                    html.Div(
                                                                        className="pw-follow-slider",
                                                                        children=[
                                                                            dcc.Slider(
                                                                                id="follow-slider",
                                                                                min=0, max=1, step=1, value=0,
                                                                                marks={},
                                                                                tooltip={"placement": "bottom", "always_visible": False},
                                                                            ),
                                                                        ],
                                                                    ),
                                                                ],
                                                            ),
                                                            html.Div(id="pos-readout", className="pw-readout pw-mt-3"),
                                                        ],
                                                    ),
                                                ],
                                            ),
                                        ],
                                    ),

                                    # Track map section
                                    html.Div(
                                        id="minitab-section-track",
                                        className="pw-minitab-section",
                                        style={"display": "none"},
                                        children=[
                                            html.Div(
                                                className="pw-panel pw-mt-5 pw-anim-enter pw-anim-enter-5",
                                                children=[
                                                    html.Div(
                                                        className="pw-panel-head",
                                                        children=[
                                                            html.Div("Track and advantage", className="pw-panel-title"),
                                                            html.Div(
                                                                "Sector margins per corner-to-corner split",
                                                                className="pw-panel-note",
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div(
                                                        className="pw-panel-body pw-panel-body-flush",
                                                        children=[
                                                            dcc.Loading(
                                                                id="loading-track",
                                                                type="circle",
                                                                color="var(--f1-red-bright)",
                                                                children=[
                                                                    dcc.Graph(id="track-map", config={"displayModeBar": False}),
                                                                ],
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div(id="track-legend"),
                                                ],
                                            ),
                                        ],
                                    ),

                                    # Corners section
                                    html.Div(
                                        id="minitab-section-corners",
                                        className="pw-minitab-section",
                                        style={"display": "none"},
                                        children=[
                                            html.Div(
                                                className="pw-panel pw-mt-5 pw-anim-enter pw-anim-enter-5",
                                                children=[
                                                    html.Div(
                                                        className="pw-panel-head",
                                                        children=[
                                                            html.Div("Corner breakdown", className="pw-panel-title"),
                                                            html.Div(
                                                                "Minimum speed, braking onset, throttle pick-up and local time cost",
                                                                className="pw-panel-note",
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div(
                                                        className="pw-panel-body pw-panel-body-flush",
                                                        children=[
                                                            dcc.Loading(
                                                                id="loading-corner",
                                                                type="circle",
                                                                color="var(--f1-red-bright)",
                                                                children=[html.Div(id="corner-table")],
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div(
                                                        className="pw-panel-head",
                                                        style={"borderTop": "1px solid var(--pit-line)", "borderBottom": "none"},
                                                        children=[
                                                            html.Button(
                                                                "Export corner CSV",
                                                                id="btn-download-corner",
                                                                className="pw-download",
                                                                n_clicks=0,
                                                            ),
                                                            dcc.Download(id="download-corner-csv"),
                                                        ],
                                                    ),
                                                ],
                                            ),
                                        ],
                                    ),

                                    # Stints section
                                    html.Div(
                                        id="minitab-section-stints",
                                        className="pw-minitab-section",
                                        style={"display": "none"},
                                        children=[
                                            html.Div(
                                                className="pw-row pw-row-2-even pw-mt-5 pw-anim-enter pw-anim-enter-6",
                                                children=[
                                                    html.Div(
                                                        className="pw-col",
                                                        children=[
                                                            html.Div(
                                                                className="pw-panel",
                                                                children=[
                                                                    html.Div(
                                                                        className="pw-panel-head",
                                                                        children=[
                                                                            html.Div("Tyre stints", className="pw-panel-title"),
                                                                            html.Div(
                                                                                "Dots carry compound colour; dotted lines are per-stint linear fits",
                                                                                className="pw-panel-note",
                                                                            ),
                                                                        ],
                                                                    ),
                                                                    html.Div(
                                                                        className="pw-panel-body pw-panel-body-flush",
                                                                        children=[
                                                                            dcc.Loading(
                                                                                id="loading-stint",
                                                                                type="circle",
                                                                                color="var(--f1-red-bright)",
                                                                                children=[
                                                                                    dcc.Graph(id="stint-chart", config={"displayModeBar": False}),
                                                                                ],
                                                                            ),
                                                                        ],
                                                                    ),
                                                                ],
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div(
                                                        className="pw-col",
                                                        children=[
                                                            html.Div(
                                                                className="pw-panel",
                                                                children=[
                                                                    html.Div(
                                                                        className="pw-panel-head",
                                                                        children=[
                                                                            html.Div("Stint model", className="pw-panel-title"),
                                                                            html.Div(
                                                                                "Minimum three laps per stint",
                                                                                className="pw-panel-note",
                                                                            ),
                                                                        ],
                                                                    ),
                                                                    html.Div(
                                                                        className="pw-panel-body pw-panel-body-flush",
                                                                        children=[
                                                                            dcc.Loading(
                                                                                id="loading-stint-table",
                                                                                type="circle",
                                                                                color="var(--f1-red-bright)",
                                                                                children=[html.Div(id="stint-table")],
                                                                            ),
                                                                        ],
                                                                    ),
                                                                    html.Div(
                                                                        className="pw-panel-head",
                                                                        style={"borderTop": "1px solid var(--pit-line)", "borderBottom": "none"},
                                                                        children=[
                                                                            html.Button(
                                                                                "Export stint CSV",
                                                                                id="btn-download-stint",
                                                                                className="pw-download",
                                                                                n_clicks=0,
                                                                                style={"marginRight": "auto"},
                                                                            ),
                                                                            dcc.Download(id="download-stint-csv"),
                                                                            html.Div(
                                                                                id="compound-offset-caption",
                                                                                className="pw-panel-note",
                                                                            ),
                                                                        ],
                                                                    ),
                                                                ],
                                                            ),
                                                        ],
                                                    ),
                                                ],
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            ),
        ],
    )


# ============================================================================
# Root layout — page container routed by pathname
# ============================================================================

app.layout = html.Div(
    [
        dcc.Location(id="url", refresh=False),
        html.Div(id="page-container"),
    ]
)


@app.callback(
    Output("page-container", "children"),
    Input("url", "pathname"),
    State("url", "search"),
)
def _route(pathname, search):
    """Serve the landing page at `/`, login when unauthenticated, dashboard elsewhere."""
    if pathname in (None, "", "/", "/landing"):
        return landing.landing_layout()

    if pathname == "/login":
        params = parse_qs((search or "").lstrip("?"))
        error = flask_session.pop("login_error", None) or _LOGIN_ERRORS.get(
            (params.get("error") or [""])[0]
        )
        next_url = _safe_next((params.get("next") or [None])[0])
        ok, code = _auth_check()
        if _is_authenticated():
            if ok:
                return dashboard_layout()
            flask_session.clear()
            _AUTH_STATE["mode"] = "required"
            error = error or _LOGIN_ERRORS.get(code)
            next_url = "/dash"
        return login.login_layout(error=error, next_url=next_url, token_ready=ok)

    # Protected routes: require authentication (server before_request also blocks)
    if not _is_authenticated():
        return login.login_layout(
            error=_LOGIN_ERRORS["1"],
            next_url=_safe_next(pathname + (search or "")),
        )
    ok, code = _auth_check()
    if not ok:
        flask_session.clear()
        _AUTH_STATE["mode"] = "required"
        return login.login_layout(
            error=_LOGIN_ERRORS.get(code), next_url="/dash", token_ready=False
        )
    return dashboard_layout()


# ============================================================================
# Landing page CTAs
# ============================================================================

@app.callback(
    Output("url", "pathname"),
    Input("btn-open-console", "n_clicks"),
    Input("btn-launch-dashboard", "n_clicks"),
    Input("btn-seasons", "n_clicks"),
    prevent_initial_call=True,
)
def _launch_console(*_):
    return "/dash"


# ============================================================================
# Minitab switching — toggles visibility of the four sections
# ============================================================================

_MINITAB_KEYS = ("telemetry", "track", "corners", "stints")


@app.callback(
    [Output(f"minitab-section-{key}", "style") for key in _MINITAB_KEYS]
    + [Output(f"minitab-{key}", "className") for key in _MINITAB_KEYS],
    [Input(f"minitab-{key}", "n_clicks") for key in _MINITAB_KEYS],
    prevent_initial_call=True,
)
def _switch_minitab(*clicks):
    active = (callback_context.triggered_id or "minitab-telemetry").replace("minitab-", "")
    styles = [
        {"display": "block"} if key == active else {"display": "none"}
        for key in _MINITAB_KEYS
    ]
    classes = [
        "pw-minitab is-active" if key == active else "pw-minitab"
        for key in _MINITAB_KEYS
    ]
    return styles + classes


app.clientside_callback(
    """
    function (n) {
        if (!n) { return window.dash_clientside.no_update; }
        ["telemetry-chart", "track-map"].forEach(function (id) {
            var gd = document.getElementById(id);
            if (!gd || !window.Plotly) { return; }
            var frames = gd._transitionData && gd._transitionData._frames;
            if (frames && frames.length) {
                var playing = window.Plotly.animate(gd, null, {
                    frame: {duration: 45, redraw: true},
                    transition: {duration: 0},
                    fromcurrent: false,
                    mode: "immediate"
                });
                if (playing && playing.catch) { playing.catch(function () {}); }
            }
        });
        return n;
    }
    """,
    Output("replay-store", "data"),
    Input("btn-replay", "n_clicks"),
    prevent_initial_call=True,
)


# ============================================================================
# Existing dashboard callbacks (unchanged logic)
# ============================================================================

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
        events = []
    if not events:
        # Fallback: common F1 Grands Prix so the UI stays usable when the API
        # is unreachable (no internet or F1 TV token not yet authenticated).
        events = [
            "Bahrain Grand Prix", "Saudi Arabian Grand Prix", "Australian Grand Prix",
            "Japanese Grand Prix", "Chinese Grand Prix", "Miami Grand Prix",
            "Emilia Romagna Grand Prix", "Monaco Grand Prix", "Canadian Grand Prix",
            "Spanish Grand Prix", "Austrian Grand Prix", "British Grand Prix",
            "Hungarian Grand Prix", "Belgian Grand Prix", "Dutch Grand Prix",
            "Italian Grand Prix", "Azerbaijan Grand Prix", "Singapore Grand Prix",
            "United States Grand Prix", "Mexico City Grand Prix", "Brazilian Grand Prix",
            "Las Vegas Grand Prix", "Qatar Grand Prix", "Abu Dhabi Grand Prix",
        ]
    return [{"label": e, "value": e} for e in events], events[0]


@app.callback(
    Output("session-select", "options"),
    Output("session-select", "value"),
    Output("event-meta", "children"),
    Output("topbar-context", "children"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    prevent_initial_call=True,
)
def _load_sessions(year, event):
    if not year or not event:
        return [], None, "", []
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

    chips = [
        html.Div(
            className="pw-context-chip",
            children=[html.Span("Season", className="pw-chip-key"), html.Span(str(year))],
        ),
        html.Div(
            className="pw-context-chip",
            children=[html.Span("GP", className="pw-chip-key"), html.Span(str(event))],
        ),
    ]
    return (
        [{"label": SESSION_LABELS.get(c, c), "value": c} for c in codes],
        codes[0] if codes else None,
        meta,
        chips,
    )


@app.callback(
    Output("topbar-session", "children"),
    Input("session-select", "value"),
)
def _topbar_session(code):
    if not code:
        return []
    return [
        html.Div(
            className="pw-context-chip",
            children=[
                html.Span("Session", className="pw-chip-key"),
                html.Span(SESSION_LABELS.get(code, code)),
            ],
        )
    ]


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
        candidates = None
    if candidates is None or len(candidates) < 2:
        # Fallback: 2026 grid so the UI stays usable when FastF1 cannot be reached.
        fallback = [
            ("VER", "Max Verstappen", "#FF2E1F"),
            ("NOR", "Lando Norris", "#FF8700"),
            ("LEC", "Charles Leclerc", "#DC0000"),
            ("PIA", "Oscar Piastri", "#FF8700"),
            ("RUS", "George Russell", "#53B2E3"),
            ("HAM", "Lewis Hamilton", "#53B2E3"),
            ("ALO", "Fernando Alonso", "#009347"),
            ("STR", "Lance Stroll", "#009347"),
            ("TSU", "Yuki Tsunoda", "#2B44D9"),
            ("HUL", "Nico Hulkenberg", "#2B44D9"),
        ]
        options = [
            {"label": f"{code} \u2014 {name}", "value": code}
            for code, name, _color in fallback
        ]
        return options, fallback[0][0], options, fallback[1][0]

    codes = list(candidates.index)
    options = [
        {"label": f"{c} \u2014 {candidates.loc[c, 'name']}", "value": c} for c in codes
    ]
    return options, codes[0], options, codes[1]


def _driver_card_html(candidates, session, year, event, driver_code: str,
                       tag: str, lap_label: str, lap_time_s):
    """One half of the verdict band: portrait, identity and the lap time."""
    if driver_code not in candidates.index:
        return _empty_state("Driver unavailable", f"{driver_code} did not set a lap in this session.")
    row = candidates.loc[driver_code]
    name = row["name"] if pd.notna(row["name"]) and str(row["name"]).strip() else driver_code
    team = row["team"] if pd.notna(row["team"]) else ""
    color = row.get("color", theme.MUTED)
    if pd.isna(color):
        color = theme.MUTED
    color = theme.dark_safe(str(color))

    photo = None
    try:
        image_bytes = session_manager.download_driver_headshot(
            session, driver_code, year, event
        )
    except Exception:
        image_bytes = None
    if image_bytes:
        src = "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")
        photo = html.Img(src=src, alt=f"Portrait of {name}", className="pw-driver-photo")
    else:
        photo = html.Div(driver_code, className="pw-driver-photo-missing")

    time_node = html.Div("n/a", className="pw-driver-stat-v")
    lap_node = html.Div(lap_label or "Fastest", className="pw-driver-stat-k")
    if lap_time_s is not None:
        time_node = html.Div(_fmt_lap_precise(lap_time_s), className="pw-driver-stat-v")
        lap_node = html.Div(f"Lap {lap_label}", className="pw-driver-stat-k")

    return html.Div(
        className="pw-driver-card",
        style={"--pw-driver-color": color},
        children=[
            html.Div(className="pw-driver-photo-wrap", children=photo),
            html.Div(
                className="pw-driver-info",
                children=[
                    html.Div(
                        className="pw-driver-top",
                        children=[
                            html.Span(driver_code, className="pw-driver-code"),
                            html.Span(tag, className="pw-driver-tag"),
                        ],
                    ),
                    html.Div(name, className="pw-driver-name"),
                    html.Div(team, className="pw-driver-team"),
                    html.Div(
                        className="pw-driver-stat",
                        children=[lap_node, time_node],
                    ),
                ],
            ),
        ],
    )


def _lap_readout(session, driver, lap_label):
    """"(label, seconds) for the selected lap; falls back to the best lap."""
    try:
        lap = _resolve_lap(session, lap_label, driver)
    except Exception:
        return None, None
    try:
        seconds = float(lap["LapTime"].total_seconds())
    except Exception:
        return None, None
    number = int(lap["LapNumber"])
    suffix = " (best)" if str(lap_label) in ("fastest", "None") else ""
    return f"Lap {number}{suffix}", seconds


@app.callback(
    Output("driver-cards", "children"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    Input("session-select", "value"),
    Input("driver-a", "value"),
    Input("driver-b", "value"),
    Input("lap-a", "value"),
    Input("lap-b", "value"),
    prevent_initial_call=True,
)
def _render_driver_cards(year, event, code, driver_a, driver_b, lap_a, lap_b):
    if not (year and event and code and driver_a and driver_b):
        return _empty_state("No session selected", "Choose a season, Grand Prix and session to begin.")
    try:
        session = _cached_session(year, event, code)
        candidates = _cached_candidates(year, event, code)
    except Exception as exc:
        _auth_state_update(str(exc))
        return _error(f"Session load failed: {exc}", exc)

    label_a, time_a = _lap_readout(session, driver_a, lap_a)
    label_b, time_b = _lap_readout(session, driver_b, lap_b)

    card_a = _driver_card_html(candidates, session, year, event, driver_a, "A", label_a, time_a)
    card_b = _driver_card_html(candidates, session, year, event, driver_b, "B", label_b, time_b)
    divider = html.Div(
        className="pw-versus",
        children=[
            html.Div(className="pw-versus-label", children="VS"),
            html.Div(className="pw-versus-line"),
        ],
    )
    return [
        html.Div(className="pw-verdict-side pw-content-update", children=card_a),
        divider,
        html.Div(className="pw-verdict-side pw-content-update", children=card_b),
    ]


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
        # Fallback: common lap numbers when FastF1 cannot be reached.
        opts_a = [
            {"label": "Fastest (default)", "value": "fastest"},
            {"label": "Lap 1", "value": 1},
            {"label": "Lap 10", "value": 10},
            {"label": "Lap 20", "value": 20},
            {"label": "Lap 30", "value": 30},
            {"label": "Lap 40", "value": 40},
            {"label": "Lap 50", "value": 50},
        ]
        opts_b = list(opts_a)
        return opts_a, "fastest", opts_b, "fastest"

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
    Output("follow-slider", "min"),
    Output("follow-slider", "max"),
    Output("follow-slider", "marks"),
    Output("track-legend", "children"),
    Output("auth-status", "children"),
    Input("season-year", "value"),
    Input("gp-select", "value"),
    Input("session-select", "value"),
    Input("driver-a", "value"),
    Input("driver-b", "value"),
    Input("lap-a", "value"),
    Input("lap-b", "value"),
    Input("corner-guides", "value"),
    prevent_initial_call=True,
)
def _run_analysis(year, event, code, driver_a, driver_b, lap_a, lap_b, guides):
    if not (year and event and code and driver_a and driver_b):
        empty = _empty_figure("Pick a season, Grand Prix, session and two drivers.")
        return (
            empty, empty,
            html.Div("Select drivers and laps."), 0, 1, 0, {},
            html.Div(), _auth_chip(),
        )

    if driver_a == driver_b and str(lap_a) == str(lap_b):
        empty = _empty_figure("Same driver on both sides \u2014 pick two different laps.")
        return (
            empty, empty,
            html.Div("Same driver on both sides: pick two different laps to compare a driver against themselves."),
            0, 1, 0, {}, html.Div(), _auth_chip(),
        )

    try:
        if not session_manager.has_timing_data(_cached_session(year, event, code)):
            empty = _empty_figure("This session has no lap timing data.")
            return (
                empty, empty,
                _error("This session loaded without lap timing data, so no telemetry comparison is possible.",
                       "timing data has not been loaded yet"),
                0, 1, 0, {}, html.Div(), _auth_chip(),
            )
    except Exception as exc:
        _auth_state_update(str(exc))
        empty = _empty_figure("Lap timing data unavailable.")
        return (
            empty, empty, _error(f"Lap timing data unavailable: {exc}", exc),
            0, 1, 0, {}, html.Div(), _auth_chip(),
        )

    try:
        bundle = _analysis_bundle(year, event, code, driver_a, driver_b, lap_a, lap_b)
    except Exception as exc:
        _auth_state_update(str(exc))
        empty = _empty_figure("Analysis failed for this driver/lap pair.")
        return (
            empty, empty,
            _error(f"Analysis failed: {exc}. Try different drivers or laps, or clear .fastf1_cache if data looks stale.", exc),
            0, 1, 0, {}, html.Div(), _auth_chip(),
        )

    _AUTH_STATE["mode"] = "ok"

    aligned = bundle["aligned"]
    breakdown = bundle["breakdown"]
    grid = aligned["grid"]
    dist_min, dist_max = float(grid[0]), float(grid[-1])

    marks = {}
    if dist_max > dist_min:
        step = max(1, int((dist_max - dist_min) // 10))
        marks = {d: f"{d}" for d in range(int(dist_min), int(dist_max) + 1, step)}

    telemetry_fig = telemetry_figure(
        aligned,
        corners=breakdown if "on" in (guides or []) else None,
        highlight=None,
        follow_distance=dist_min,
    )
    # --- animation frames: sweep the follow markers across all rows ----------
    telemetry_frames = build_telemetry_frames(aligned, dist_min, dist_max)
    telemetry_fig.frames = telemetry_frames
    add_animation_controls(telemetry_fig)

    track_fig = track_map_figure(
        aligned, bundle["corners_df"], bundle["rotation"],
        bundle["sectors"], highlight_distance=None, follow_distance=dist_min,
    )
    track_frames = build_track_map_frames(aligned, bundle["rotation"], dist_min, dist_max)
    track_fig.frames = track_frames
    add_animation_controls(track_fig)

    lap_times = bundle["lap_times"]
    summary = bundle["summary"].set_index("driver")
    row_a, row_b = summary.loc[driver_a], summary.loc[driver_b]
    delta = lap_times["b"] - lap_times["a"]
    speed_a = "n/a" if pd.isna(row_a["top_speed_kmh"]) else f"{row_a['top_speed_kmh']:.0f} km/h"
    speed_b = "n/a" if pd.isna(row_b["top_speed_kmh"]) else f"{row_b['top_speed_kmh']:.0f} km/h"

    if abs(delta) < 0.001:
        verdict_text = "Dead heat"
    elif delta < 0:
        verdict_text = f"{driver_b} faster by {abs(delta):.3f} s"
    else:
        verdict_text = f"{driver_a} faster by {abs(delta):.3f} s"

    stats = html.Div(
        className="pw-stats pw-content-update",
        children=[
            html.Div(className="pw-stat", children=[
                html.Span(f"{driver_a} lap time", className="pw-stat-k"),
                html.Span(_fmt_lap_precise(lap_times["a"]), className="pw-stat-v"),
            ]),
            html.Div(className="pw-stat", children=[
                html.Span(f"{driver_b} lap time", className="pw-stat-k"),
                html.Span(_fmt_lap_precise(lap_times["b"]), className="pw-stat-v"),
            ]),
            html.Div(className="pw-stat", children=[
                html.Span("Delta (B - A)", className="pw-stat-k"),
                html.Span(f"{delta:+.3f} s", className="pw-stat-v accent"),
                html.Span(verdict_text, className="pw-stat-sub"),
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

    return (
        telemetry_fig, track_fig, stats,
        dist_min, dist_max, marks,
        _track_legend(aligned), _auth_chip(),
    )


@app.callback(
    Output("pos-readout", "children"),
    Output("follow-slider", "value"),
    Input("follow-slider", "value"),
    State("season-year", "value"),
    State("gp-select", "value"),
    State("session-select", "value"),
    State("driver-a", "value"),
    State("driver-b", "value"),
    State("lap-a", "value"),
    State("lap-b", "value"),
    prevent_initial_call=True,
)
def _update_follow_readout(fd, year, event, code, driver_a, driver_b, lap_a, lap_b):
    """Update the position readout and clamp the slider without re-running analysis.

    Uses the cached _analysis_bundle so dragging the slider does not re-download
    session data or rebuild animation frames.
    """
    if not (year and event and code and driver_a and driver_b):
        return "", 0
    try:
        bundle = _analysis_bundle(year, event, code, driver_a, driver_b, lap_a, lap_b)
    except Exception:
        return "", 0

    aligned = bundle["aligned"]
    grid = aligned["grid"]
    dist_min, dist_max = float(grid[0]), float(grid[-1])

    fd = max(dist_min, min(dist_max, float(fd)))
    pos = values_at_distance(aligned["a"], fd)

    readout = html.Div(
        className="pw-readout",
        children=[
            html.Span("Position", className="pw-readout-key"),
            html.Span(f"{fd:.0f} m"),
            html.Span("Speed", className="pw-readout-key"),
            html.Span(f"{pos['speed']:.0f} km/h"),
            html.Span("Gear", className="pw-readout-key"),
            html.Span(f"{pos['gear']:.0f}"),
            html.Span("Throttle", className="pw-readout-key"),
            html.Span(f"{pos['throttle']:.0f}%"),
            html.Span("Brake", className="pw-readout-key"),
            html.Span(f"{pos['brake']:.0f}%"),
        ],
    )
    return readout, fd


@app.callback(
    Output("corner-table", "children"),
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
        return html.Div()
    if driver_a == driver_b and str(lap_a) == str(lap_b):
        return _empty_state("Pick two laps", "Compare the same driver against a different lap of their own.")
    try:
        bundle = _analysis_bundle(year, event, code, driver_a, driver_b, lap_a, lap_b)
    except Exception:
        return html.Div()

    breakdown = bundle["breakdown"]
    if breakdown is None or breakdown.empty:
        return _empty_state(
            "No corners mapped",
            "This circuit did not return corner markers, so a per-corner breakdown is unavailable.",
        )

    frame = corner_frame(breakdown)
    styles = winner_cells(frame, breakdown, driver_a, driver_b)
    style_map = {}
    for r_i, row in styles.iterrows():
        for col, val in row.items():
            if val == "winner":
                style_map[(r_i, col)] = {"color": theme.ACCENT, "fontWeight": "700"}

    header = html.Thead(html.Tr([html.Th(c) for c in frame.columns]))
    rows = []
    for r_i, (_, row) in enumerate(frame.iterrows()):
        cells = [
            html.Td(str(row[col]), style=style_map.get((r_i, col), {}))
            for col in frame.columns
        ]
        rows.append(html.Tr(cells))
    table = html.Div(
        className="pw-table-wrap",
        children=[html.Table([header, html.Tbody(rows)], className="pw-table")],
    )
    return table


@app.callback(
    Output("download-corner-csv", "data"),
    Input("btn-download-corner", "n_clicks"),
    State("season-year", "value"),
    State("gp-select", "value"),
    State("session-select", "value"),
    State("driver-a", "value"),
    State("driver-b", "value"),
    State("lap-a", "value"),
    State("lap-b", "value"),
    prevent_initial_call=True,
)
def _download_corner_csv(n_clicks, year, event, code, driver_a, driver_b, lap_a, lap_b):
    if not n_clicks or not (year and event and code and driver_a and driver_b):
        return no_update
    if driver_a == driver_b and str(lap_a) == str(lap_b):
        return no_update
    try:
        bundle = _analysis_bundle(year, event, code, driver_a, driver_b, lap_a, lap_b)
    except Exception:
        return no_update
    breakdown = bundle["breakdown"]
    if breakdown is None or breakdown.empty:
        return no_update
    frame = corner_frame(breakdown)
    csv_text = frame.to_csv(index=False)
    return dict(content=csv_text, filename=f"corners-{year}-{code}.csv", type="text/csv")


@app.callback(
    Output("stint-chart", "figure"),
    Output("stint-table", "children"),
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
        return _empty_figure("Pick two drivers to see their stints."), html.Div(), ""
    try:
        stats, offsets, all_laps = _cached_stints(year, event, code)
    except Exception as exc:
        _auth_state_update(str(exc))
        return _empty_figure(), _error(f"Stint model unavailable: {exc}", exc), ""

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
        table = _empty_state(
            "No stint qualified",
            "A stint needs at least three valid laps before a degradation fit is possible.",
        )
    else:
        sv = stint_frame(stats)
        header = html.Thead(html.Tr([html.Th(c) for c in sv.columns]))
        rows = [html.Tr([html.Td(str(row[c])) for c in sv.columns]) for _, row in sv.iterrows()]
        table = html.Div(
            className="pw-table-wrap",
            children=[html.Table([header, html.Tbody(rows)], className="pw-table")],
        )

    caption = ""
    if not offsets.empty:
        caption = "Compound offsets vs fastest:  " + "   ".join(
            f"{r['Compound']} {r['offset_s']:+.1f}s" for _, r in offsets.iterrows()
        )
    return fig, table, caption


@app.callback(
    Output("download-stint-csv", "data"),
    Input("btn-download-stint", "n_clicks"),
    State("season-year", "value"),
    State("gp-select", "value"),
    State("session-select", "value"),
    State("driver-a", "value"),
    State("driver-b", "value"),
    prevent_initial_call=True,
)
def _download_stint_csv(n_clicks, year, event, code, driver_a, driver_b):
    if not n_clicks or not (year and event and code and driver_a and driver_b):
        return no_update
    try:
        stats, offsets, all_laps = _cached_stints(year, event, code)
    except Exception:
        return no_update
    pair = [driver_a, driver_b]
    if not stats.empty:
        stats = stats[stats["driver"].isin(pair)]
    if stats.empty:
        return no_update
    sv = stint_frame(stats)
    csv = dict(
        content=sv.to_csv(index=False),
        filename=f"stints-{year}-{code}.csv",
        type="text/csv",
    )
    return csv


if __name__ == "__main__":
    app.run(debug=True)
