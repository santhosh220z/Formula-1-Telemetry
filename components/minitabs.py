"""Minitab wrapper for the telemetry panel.

Replaces the vertical stack of chart → track map → corners → stints with
tabbed sub-views inside a single panel. Switching tabs swaps children of
`minitab-content` — no layout shift, no page reload.
"""

from __future__ import annotations

from dash import html, dcc

TABS = [
    ("telemetry", "Telemetry"),
    ("track", "Track Map"),
    ("corners", "Corners"),
    ("stints", "Stints"),
]


def minitab_nav() -> html.Div:
    """The tab strip rendered inside the telemetry panel head."""
    items = []
    for i, (key, label) in enumerate(TABS):
        active = "is-active" if i == 0 else ""
        items.append(
            html.Div(
                label,
                id=f"minitab-{key}",
                className=f"pw-minitab {active}",
                n_clicks=0,
                **{"data-tab": key},
            )
        )
    return html.Div(
        className="pw-minitab-nav",
        children=[
            html.Div("View", className="pw-minitab-label"),
            html.Div(items, className="pw-minitab-items"),
        ],
    )


def minitab_content() -> html.Div:
    """Placeholder div whose children are swapped by the tab callback."""
    return html.Div(id="minitab-content", className="pw-minitab-content")


def tab_label_for(key: str) -> str:
    for k, label in TABS:
        if k == key:
            return label
    return key
