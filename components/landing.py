"""Landing page layout (Decide/Learn surface).

Hero section, feature strips, season/session slides, and CTA band.
Self-contained Dash layout served at `/`; the dashboard lives at `/dash`.
"""

from __future__ import annotations

from dash import html, dcc

from components import theme

_BRAND_MARK_SVG = """
<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"34\" height=\"32\" viewBox=\"0 0 31 32\">
  <path d=\"M0 27 L9 5 L13 5 L4 27 Z\" fill=\"#E10600\"/>
  <path d=\"M9 27 L18 5 L22 5 L13 27 Z\" fill=\"#E10600\" fill-opacity=\"0.72\"/>
  <path d=\"M18 27 L27 5 L31 5 L22 27 Z\" fill=\"#E10600\" fill-opacity=\"0.44\"/>
</svg>
""".strip()


def landing_layout() -> html.Div:
    return html.Div(
        className="pw-landing",
        children=[
            dcc.Location(id="landing-url", refresh=False),

            # ---- Hero ---------------------------------------------------------
            html.Header(
                className="pw-hero pw-anim-enter",
                children=[
                    html.Div(
                        className="pw-hero-inner",
                        children=[
                            html.Div(
                                className="pw-hero-brand",
                                children=[
                                    html.Img(
                                        src="data:image/svg+xml;base64,"
                                        + __import__("base64").b64encode(
                                            _BRAND_MARK_SVG.encode("utf-8")
                                        ).decode("ascii"),
                                        alt="Pit Wall Telemetry mark",
                                        className="pw-hero-brand-mark",
                                    ),
                                    html.Div(
                                        "Pit Wall Telemetry",
                                        className="pw-hero-brand-name",
                                    ),
                                ],
                            ),
                            html.Div(
                                className="pw-hero-copy",
                                children=[
                                    html.H1(
                                        "Telemetry that wins corners.",
                                        className="pw-hero-title",
                                    ),
                                    html.P(
                                        "Compare two drivers — or two laps of one — "
                                        "point-by-point across speed, delta, throttle, "
                                        "brake and gear. Synced crosshair, track-map "
                                        "sector advantage, corner-by-corner analysis "
                                        "and stint-level tyre degradation.",
                                        className="pw-hero-sub",
                                    ),
                                    html.Div(
                                        className="pw-hero-cta",
                                        children=[
                                            html.Button(
                                                "Open Console",
                                                id="btn-open-console",
                                                className="pw-btn pw-btn-primary pw-anim-enter pw-anim-enter-1",
                                                n_clicks=0,
                                            ),
                                            html.Button(
                                                "Seasons 2020–2026",
                                                id="btn-seasons",
                                                className="pw-btn pw-btn-ghost pw-anim-enter pw-anim-enter-2",
                                                n_clicks=0,
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            ),

            # ---- Features ------------------------------------------------------
            html.Section(
                className="pw-features pw-anim-enter pw-anim-enter-3",
                children=[
                    html.Div(
                        className="pw-section-head",
                        children=[
                            html.H2("Built for the pit wall", className="pw-section-title"),
                            html.P(
                                "Everything you need to read a lap, without the clutter.",
                                className="pw-section-sub",
                            ),
                        ],
                    ),
                    html.Div(
                        className="pw-feature-grid",
                        children=[
                            _feature_card(
                                "Synced 5-trace comparison",
                                "Speed, delta time, throttle, brake and gear on a "
                                "shared distance grid with linked zoom, unified "
                                "crosshair and sign-shaded delta.",
                                "Speed · Delta · Throttle · Brake · Gear",
                            ),
                            _feature_card(
                                "Track map with sector advantage",
                                "Circuit outline from GPS data with corner apex "
                                "markers; each segment coloured by the faster driver.",
                                "Corner apex · Sector heat · Follow-along dot",
                            ),
                            _feature_card(
                                "Corner-by-corner analysis",
                                "Vmin, braking onset, throttle pick-up and corner "
                                "delta between the two drivers, exportable to CSV.",
                                "Vmin · Brake · Throttle · Delta",
                            ),
                            _feature_card(
                                "Stint-level tyre degradation",
                                "Per-stint linear fits with R², compound colours and "
                                "compound-normalised lap-time offsets.",
                                "Deg slope · R² · Compound offsets",
                            ),
                        ],
                    ),
                ],
            ),

            # ---- Sessions / seasons slides ------------------------------------
            html.Section(
                className="pw-sessions pw-anim-enter pw-anim-enter-4",
                children=[
                    html.Div(
                        className="pw-section-head",
                        children=[
                            html.H2("Every session, every season", className="pw-section-title"),
                            html.P(
                                "Qualifying, Race, Sprint, Sprint Qualifying, "
                                "Sprint Shootout and Practice 1–3 from 2020 to 2026.",
                                className="pw-section-sub",
                            ),
                        ],
                    ),
                    html.Div(
                        className="pw-session-slides",
                        children=[
                            _session_slide("2026", "Current season", [
                                "Max Verstappen", "Lando Norris", "Charles Leclerc",
                                "Oscar Piastri", "George Russell", "Lewis Hamilton",
                            ]),
                            _session_slide("2025", "Recent season", [
                                "Max Verstappen", "Lando Norris", "Charles Leclerc",
                                "Oscar Piastri", "George Russell", "Lewis Hamilton",
                            ]),
                            _session_slide("2024", "Recent season", [
                                "Max Verstappen", "Lando Norris", "Charles Leclerc",
                                "Sergio Perez", "Lewis Hamilton", "Fernando Alonso",
                            ]),
                        ],
                    ),
                ],
            ),

            # ---- CTA band ------------------------------------------------------
            html.Section(
                className="pw-cta pw-anim-enter pw-anim-enter-5",
                children=[
                    html.Div(
                        className="pw-cta-card",
                        children=[
                            html.H2("Ready to open the console?", className="pw-cta-title"),
                            html.P(
                                "First load of a session downloads from the F1 API; "
                                "after that it runs from your local disk cache.",
                                className="pw-cta-sub",
                            ),
                            html.Button(
                                "Launch Dashboard",
                                id="btn-launch-dashboard",
                                className="pw-btn pw-btn-primary",
                                                n_clicks=0,
                            ),
                        ],
                    ),
                ],
            ),

            # ---- Navigation trigger (hidden store + redirect) ------------------
            html.Div(id="landing-redirect", style={"display": "none"}),
        ],
    )


def _feature_card(title: str, body: str, chips_text: str) -> html.Div:
    return html.Div(
        className="pw-feature-card pw-hover-lift",
        children=[
            html.Div(title, className="pw-feature-title"),
            html.P(body, className="pw-feature-body"),
            html.Div(
                [html.Span(c, className="pw-feature-chip") for c in chips_text.split(" · ")],
                className="pw-feature-chips",
            ),
        ],
    )


def _session_slide(year: str, label: str, drivers: list[str]) -> html.Div:
    return html.Div(
        className="pw-session-slide pw-hover-lift",
        children=[
            html.Div(year, className="pw-session-year"),
            html.Div(label, className="pw-session-label"),
            html.Div(
                [html.Span(d, className="pw-session-driver") for d in drivers],
                className="pw-session-drivers",
            ),
        ],
    )
