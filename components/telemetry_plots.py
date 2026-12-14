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
    font=dict(color=TEXT, family=theme.FONT_BODY, size=13),
    hovermode="x unified",
    hoverlabel=dict(
        bgcolor="#1C1C25",
        bordercolor="#343444",
        font=dict(color=TEXT, family=theme.FONT_MONO, size=12),
        align="left",
    ),
    legend=dict(
        orientation="h",
        y=1.045,
        yanchor="bottom",
        x=0,
        xanchor="left",
        bgcolor="rgba(0,0,0,0)",
        font=dict(color=MUTED, family=theme.FONT_MONO, size=11),
        itemclick="toggle",
        itemdoubleclick="toggleothers",
    ),
    margin=dict(l=64, r=24, t=52, b=52),
)

# Uppercase row captions: Plotly cannot letter-space annotation text, so the
# condensed display face carries the label styling instead.
_ROW_TITLES = ["SPEED (KM/H)", "DELTA (S)", "THROTTLE (%)", "BRAKE (%)", "GEAR"]
_SUBPLOT_TITLES = list(_ROW_TITLES)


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
                fillcolor="rgba(255,255,255,0.02)", line_width=0, layer="below",
            )
        fig.add_shape(
            type="line", x0=distance, x1=distance, y0=0, y1=1,
            xref="x", yref="paper",
            line=dict(color=GRID, width=1, dash="dot"),
        )
        fig.add_annotation(
            x=distance, y=top_speed, xref="x", yref="y",
            text=_corner_label(corner), showarrow=False, yshift=8,
            font=dict(size=10, color=MUTED, family=theme.FONT_MONO), yanchor="bottom",
        )
    if highlight is not None:
        distance = float(highlight)
        if x_min <= distance <= x_max:
            fig.add_shape(
                type="rect",
                x0=max(x_min, distance - _CORNER_WINDOW_M),
                x1=min(x_max, distance + _CORNER_WINDOW_M),
                y0=0, y1=1, xref="x", yref="paper",
                fillcolor=theme.rgba(ACCENT, 0.08), line_width=0, layer="below",
            )


def telemetry_figure(aligned: dict, corners=None, highlight=None,
                     follow_distance: float | None = None) -> go.Figure:
    colors = {
        key: theme.dark_safe(aligned.get("colors", {}).get(key, "#9C9CAA"))
        for key in ("a", "b")
    }
    names = (aligned["driver_a"], aligned["driver_b"])
    x = aligned["a"]["Distance"].to_numpy()

    fig = make_subplots(
        rows=5, cols=1, shared_xaxes=True, vertical_spacing=0.055,
        subplot_titles=_SUBPLOT_TITLES,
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
                    line=dict(color=colors[key], width=1.8, shape="linear"),
                    legendgroup=key, showlegend=row == 1,
                    hovertemplate="%{y:.1f}<extra>" + names[0 if key == "a" else 1] + "</extra>",
                ),
                row=row, col=1,
            )

    delta = aligned["delta"]["Delta_s"].to_numpy(dtype=float)
    fig.add_trace(
        go.Scatter(
            x=x, y=np.clip(delta, 0.0, None), mode="lines",
            line=dict(width=0), fill="tozeroy",
            fillcolor=theme.rgba(ACCENT, 0.18),
            hoverinfo="skip", showlegend=False,
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=np.clip(delta, None, 0.0), mode="lines",
            line=dict(width=0), fill="tozeroy",
            fillcolor=theme.rgba(colors["b"], 0.16),
            hoverinfo="skip", showlegend=False,
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=aligned["delta"]["Delta_s"], name="Delta",
            line=dict(color=ACCENT, width=2),
            hovertemplate="%{y:+.3f} s<extra>Delta</extra>",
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
            line=dict(color=theme.ACCENT, width=1.5, dash="dot"),
            layer="above",
        )

        def _mark(row: int, col: str) -> None:
            for key in ("a", "b"):
                series = aligned[key][col].to_numpy(dtype=float)
                yv = float(np.interp(fd, x, series))
                fig.add_trace(
                    go.Scatter(
                        x=[fd], y=[yv], mode="markers",
                        marker=dict(size=8, color=colors[key], symbol="circle",
                                    line=dict(width=1.5, color="#FFFFFF")),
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
                marker=dict(size=8, color=theme.ACCENT, symbol="circle",
                            line=dict(width=1.5, color="#FFFFFF")),
                showlegend=False, hoverinfo="none",
            ),
            row=2, col=1,
        )

    fig.update_layout(height=820, **_DARK)
    fig.update_xaxes(showgrid=True, gridcolor=GRID, gridwidth=1, zeroline=False)
    # Row captions become left-aligned gutter labels instead of the default
    # centred subplot titles, which float in the middle of a dense chart.
    subplot_titles = list(fig.layout.annotations[:])
    for index, ax in enumerate(subplot_titles):
        if ax.text not in _SUBPLOT_TITLES:
            continue
        row = index + 1
        try:
            domain = fig.get_subplot(row, 1).yaxis.domain
        except Exception:
            domain = None
        ax.xref = "x domain"
        ax.x = 0.004
        ax.xanchor = "left"
        if domain is not None:
            ax.yref = "paper"
            ax.y = float(domain[1]) - 0.004
            ax.yanchor = "top"
        ax.font.color = MUTED
        ax.font.size = 11
        ax.font.family = theme.FONT_DISPLAY
        ax.bgcolor = "rgba(10, 10, 15, 0.78)"
        ax.borderpad = 3
    for i, ax in enumerate(fig.select_yaxes()):
        ax.showgrid = i != 4
        ax.gridcolor = GRID
        ax.gridwidth = 1
        ax.zeroline = False
        ax.showline = False
        ax.tickfont = dict(color=MUTED, size=11, family=theme.FONT_MONO)
        ax.title.font = dict(color=MUTED, size=11, family=theme.FONT_MONO)
    for ax in fig.select_xaxes():
        ax.tickfont = dict(color=MUTED, size=11, family=theme.FONT_MONO)
        ax.title.font = dict(color=MUTED, size=11, family=theme.FONT_MONO)
    fig.update_xaxes(showline=False)
    if (corners is not None and len(corners)) or highlight is not None:
        _add_corner_guides(fig, aligned, corners, highlight)
    return fig
