import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from components import theme

PLOT_BG = theme.PLOT_BG
PANEL_BG = theme.PANEL_BG
GRID = theme.GRID
TEXT = theme.TEXT
MUTED = theme.MUTED
ACCENT = theme.ACCENT

_CORNER_WINDOW_M = 100.0

_DARK = dict(
    paper_bgcolor=PLOT_BG,
    plot_bgcolor=PANEL_BG,
    font=dict(color=TEXT, family="Segoe UI, sans-serif", size=13),
    hovermode="x unified",
    legend=dict(orientation="h", y=1.06, yanchor="bottom", bgcolor="rgba(0,0,0,0)"),
)

_ROW_TITLES = ["Speed (km/h)", "Delta (s)", "Throttle (%)", "Brake (%)", "Gear"]


def _corner_label(corner) -> str:
    letter = corner.get("letter", "")
    if letter is None or (isinstance(letter, float) and np.isnan(letter)):
        letter = ""
    return f"T{int(corner['corner'])}{letter}"


def _add_corner_guides(fig, aligned: dict, corners, highlight) -> None:
    grid = np.asarray(aligned["grid"], dtype=float)
    x_min, x_max = float(grid[0]), float(grid[-1])
    top_speed = float(np.nanmax(aligned["a"]["Speed"].to_numpy(dtype=float)))
    for _, corner in ([] if corners is None else corners.iterrows()):
        distance = float(corner["corner_distance"])
        if not (x_min <= distance <= x_max):
            continue
        start = max(x_min, distance - _CORNER_WINDOW_M)
        end = min(x_max, distance + _CORNER_WINDOW_M)
        if end > start:
            fig.add_shape(
                type="rect", x0=start, x1=end, y0=0, y1=1,
                xref="x", yref="paper",
                fillcolor="rgba(255,255,255,0.015)", line_width=0, layer="below",
            )
        fig.add_shape(
            type="line", x0=distance, x1=distance, y0=0, y1=1,
            xref="x", yref="paper",
            line=dict(color=GRID, width=1, dash="dot"),
        )
        fig.add_annotation(
            x=distance, y=top_speed, xref="x", yref="y",
            text=_corner_label(corner), showarrow=False, yshift=6,
            font=dict(size=10, color=MUTED), yanchor="bottom",
        )
    if highlight is not None:
        distance = float(highlight)
        if x_min <= distance <= x_max:
            fig.add_shape(
                type="rect",
                x0=max(x_min, distance - _CORNER_WINDOW_M),
                x1=min(x_max, distance + _CORNER_WINDOW_M),
                y0=0, y1=1, xref="x", yref="paper",
                fillcolor=theme.rgba(ACCENT, 0.07), line_width=0, layer="below",
            )


def telemetry_figure(aligned: dict, corners=None, highlight=None,
                     follow_distance: float | None = None) -> go.Figure:
    colors = {
        key: theme.dark_safe(aligned.get("colors", {}).get(key, "#8B9097"))
        for key in ("a", "b")
    }
    names = (aligned["driver_a"], aligned["driver_b"])
    x = aligned["a"]["Distance"].to_numpy()

    fig = make_subplots(
        rows=5, cols=1, shared_xaxes=True, vertical_spacing=0.05,
        subplot_titles=_ROW_TITLES, x_title="Distance (m)",
    )

    traces = [
        (1, "Speed"),
        (3, "Throttle"),
        (4, "Brake"),
        (5, "Gear"),
    ]
    for row, col in traces:
        for key in ("a", "b"):
            fig.add_trace(
                go.Scatter(
                    x=x, y=aligned[key][col],
                    name=names[0 if key == "a" else 1],
                    line=dict(color=colors[key], width=2),
                    legendgroup=key, showlegend=row == 1,
                ),
                row=row, col=1,
            )

    delta = aligned["delta"]["Delta_s"].to_numpy(dtype=float)
    fig.add_trace(
        go.Scatter(
            x=x, y=np.clip(delta, 0.0, None), mode="lines",
            line=dict(width=0), fill="tozeroy",
            fillcolor=theme.rgba(ACCENT, 0.16),
            hoverinfo="skip", showlegend=False,
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=np.clip(delta, None, 0.0), mode="lines",
            line=dict(width=0), fill="tozeroy",
            fillcolor=theme.rgba(colors["b"], 0.15),
            hoverinfo="skip", showlegend=False,
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=aligned["delta"]["Delta_s"], name="Delta",
            line=dict(color=ACCENT, width=2),
        ),
        row=2, col=1,
    )

    # Follow-along lap position crosshair (vertical line across all rows
    # plus value markers on each trace at that distance).
    if follow_distance is not None and len(x):
        fd = float(follow_distance)
        fig.add_shape(
            type="line",
            x0=fd, x1=fd, y0=0, y1=1,
            xref="x", yref="paper",
            line=dict(color=theme.ACCENT, width=2, dash="dot"),
            layer="above",
        )

        def _mark(row: int, col: str) -> None:
            for key in ("a", "b"):
                series = aligned[key][col].to_numpy(dtype=float)
                yv = float(np.interp(fd, x, series))
                fig.add_trace(
                    go.Scatter(
                        x=[fd], y=[yv], mode="markers",
                        marker=dict(size=9, color=colors[key], symbol="circle",
                                    line=dict(width=1, color="#FFFFFF")),
                        showlegend=False, hoverinfo="none",
                    ),
                    row=row, col=1,
                )

        for row, col in traces:
            _mark(row, col)
        d = float(np.interp(fd, x, aligned["delta"]["Delta_s"].to_numpy(dtype=float)))
        fig.add_trace(
            go.Scatter(
                x=[fd], y=[d], mode="markers",
                marker=dict(size=9, color=theme.ACCENT, symbol="circle",
                            line=dict(width=1, color="#FFFFFF")),
                showlegend=False, hoverinfo="none",
            ),
            row=2, col=1,
        )

    fig.update_layout(height=760, margin=dict(l=60, r=20, t=40, b=40), **_DARK)
    fig.update_xaxes(showgrid=True, gridcolor=GRID, zeroline=False)
    for ax in fig.select_annotations():
        ax.font.color = MUTED
        ax.font.size = 12
    for i, ax in enumerate(fig.select_yaxes()):
        ax.showgrid = i != 4
        ax.gridcolor = GRID
        ax.zeroline = False
        ax.showline = False
    fig.update_xaxes(showline=False)
    if (corners is not None and len(corners)) or highlight is not None:
        _add_corner_guides(fig, aligned, corners, highlight)
    return fig
