"""Minitab navigation for the telemetry panel.

Renders the tab strip that toggles visibility of the four telemetry sections
(telemetry, track map, corners, stints) via `_switch_minitab` in `app.py`.
"""

from __future__ import annotations

from dash import html

TABS = [
    ("telemetry", "Telemetry"),
    ("track", "Track Map"),
    ("corners", "Corners"),
    ("stints", "Stints"),
]


def minitab_nav() -> html.Div:
    """The tab strip rendered above the telemetry sections."""
    items = [
        html.Button(
            label,
            id=f"minitab-{key}",
            className="pw-minitab is-active" if i == 0 else "pw-minitab",
            n_clicks=0,
            type="button",
        )
        for i, (key, label) in enumerate(TABS)
    ]
    return html.Div(
        className="pw-minitab-nav",
        children=[
            html.Div("View", className="pw-minitab-label"),
            html.Div(items, className="pw-minitab-items"),
        ],
    )
