import numpy as np
import plotly.graph_objects as go

from components import theme
from core.telemetry_resampler import values_at_distance

_TIE_COLOR = theme.TIE_COLOR


def _rotate(x, y, degrees):
    angle = np.deg2rad(degrees)
    cos_a, sin_a = np.cos(angle), np.sin(angle)
    return x * cos_a - y * sin_a, x * sin_a + y * cos_a


def _is_nan(value) -> bool:
    try:
        return bool(np.isnan(value))
    except TypeError:
        return value is None


def _seg_color(faster, aligned: dict, colors: dict) -> str:
    if _is_nan(faster):
        return _TIE_COLOR
    return colors["a"] if faster == aligned["driver_a"] else colors["b"]


def _add_direction_arrow(fig, x, y, dist, focus=None) -> None:
    if len(dist) < 2:
        return
    if focus is None:
        index = 0
    else:
        index = int(np.argmin(np.abs(dist - float(focus))))
    ahead = int(np.searchsorted(dist, float(dist[index]) + 120.0))
    ahead = min(ahead, len(dist) - 1)
    if ahead == index:
        index = max(ahead - 1, 0)
    if ahead == index:
        return
    fig.add_annotation(
        x=float(x[ahead]), y=float(y[ahead]),
        ax=float(x[index]), ay=float(y[index]),
        xref="x", yref="y", axref="x", ayref="y",
        showarrow=True, arrowhead=2, arrowsize=1.2, arrowwidth=2,
        arrowcolor=theme.MUTED, text="",
    )


def track_map_figure(
    aligned: dict,
    corners=None,
    rotation_deg: float = 0.0,
    sectors=None,
    highlight_distance=None,
    follow_distance: float | None = None,
) -> go.Figure:
    colors = {
        key: theme.dark_safe(aligned.get("colors", {}).get(key, "#9C9CAA"))
        for key in ("a", "b")
    }
    frame = aligned["a"]
    x, y = _rotate(frame["X"].to_numpy(), frame["Y"].to_numpy(), rotation_deg)
    dist = frame["Distance"].to_numpy()

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x, y=y, mode="lines",
            line=dict(color=theme.TRACK_OUTLINE, width=12),
            hoverinfo="skip", showlegend=False,
        )
    )

    if sectors is not None and len(sectors):
        for _, seg in sectors.iterrows():
            mask = (dist >= seg["start"]) & (dist < seg["end"])
            if not mask.any():
                continue
            winner = "Dead heat" if _is_nan(seg["faster"]) else f"{seg['faster']} faster"
            fig.add_trace(
                go.Scatter(
                    x=x[mask], y=y[mask], mode="lines",
                    line=dict(color=_seg_color(seg["faster"], aligned, colors), width=5),
                    customdata=[(int(seg["seg"]), float(seg["adv_s"]), winner)] * int(mask.sum()),
                    hovertemplate="Sector %{customdata[0]} · %{customdata[2]} · %{customdata[1]:+.2f} s<extra></extra>",
                    showlegend=False,
                )
            )

    if corners is not None and len(corners):
        cx, cy = _rotate(corners["X"].to_numpy(), corners["Y"].to_numpy(), rotation_deg)
        letters = corners["Letter"].fillna("").astype(str)
        labels = [
            f"T{int(n)}{letter}".strip()
            for n, letter in zip(corners["Number"], letters)
        ]
        fig.add_trace(
            go.Scatter(
                x=cx, y=cy, mode="markers+text", text=labels,
                textposition="top center",
                marker=dict(size=8, color=theme.TEXT, symbol="circle-open", line=dict(width=1.5)),
                textfont=dict(size=12, color=theme.TEXT, family=theme.FONT_DISPLAY),
                name="Corners",
                hovertemplate="%{text}<extra></extra>",
            )
        )

    fig.update_layout(
        paper_bgcolor=theme.PANEL_BG, plot_bgcolor=theme.PANEL_BG,
        font=dict(color=theme.TEXT, family=theme.FONT_BODY),
        showlegend=False,
        margin=dict(l=12, r=12, t=12, b=12),
        hoverlabel=dict(
            bgcolor="#1C1C25",
            bordercolor="#343444",
            font=dict(color=theme.TEXT, family=theme.FONT_MONO, size=12),
        ),
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, scaleanchor="x", scaleratio=1)
    _add_direction_arrow(fig, x, y, dist, highlight_distance)

    if highlight_distance is not None and len(dist):
        index = int(np.argmin(np.abs(dist - float(highlight_distance))))
        fig.add_trace(
            go.Scatter(
                x=[x[index]], y=[y[index]], mode="markers",
                marker=dict(size=13, color=theme.ACCENT, symbol="circle-open",
                            line=dict(width=2)),
                hoverinfo="skip", showlegend=False,
            )
        )
        local = np.abs(dist - dist[index]) <= 250.0
        view_x, view_y = x[local], y[local]
    else:
        view_x, view_y = x, y

    # Follow-along lap position marker (driver colour fill + heading arrow).
    follow_dist = follow_distance if follow_distance is not None else highlight_distance
    if follow_dist is not None and len(dist):
        index = int(np.argmin(np.abs(dist - float(follow_dist))))
        fx, fy = float(x[index]), float(y[index])
        driver_color = colors["a"]
        fig.add_trace(
            go.Scatter(
                x=[fx], y=[fy], mode="markers",
                marker=dict(size=16, color=driver_color, symbol="circle",
                            line=dict(width=2, color="#FFFFFF")),
                hovertemplate=f"Lap position: {follow_dist:.0f} m<extra></extra>",
                showlegend=False,
            )
        )
        # Small tangent arrow showing direction of travel at this point.
        n = len(dist)
        p0 = max(index - 1, 0)
        p1 = min(index + 1, n - 1)
        if p1 != p0:
            dx = x[p1] - x[p0]
            dy = y[p1] - y[p0]
            length = (dx * dx + dy * dy) ** 0.5
            if length > 0:
                scale = 70.0 / length
                ax, ay = fx + dx * scale, fy + dy * scale
            else:
                ax, ay = fx, fy
        else:
            ax, ay = fx, fy
        fig.add_annotation(
            x=ax, y=ay, ax=fx, ay=fy,
            xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=3, arrowsize=1.5, arrowwidth=3,
            arrowcolor=driver_color,
        )

    if len(view_x):
        pad_x = max(80.0, 0.25 * float(np.ptp(view_x)))
        pad_y = max(80.0, 0.25 * float(np.ptp(view_y)))
        fig.update_xaxes(range=[float(view_x.min()) - pad_x, float(view_x.max()) + pad_x])
        fig.update_yaxes(range=[float(view_y.min()) - pad_y, float(view_y.max()) + pad_y])

    return fig
