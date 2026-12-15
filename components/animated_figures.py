"""Plotly frame builders for animated figures.

Adds replay-style animation to the telemetry crosshair markers and the
track-map follow-along dot without leaving the Dash + Plotly stack.

Frame traces are matched to base-figure traces by *index*, so the order in
which traces are appended must match exactly between the base figure and each
frame.  The base figure already appends its follow markers/dot at the end (see
``components/telemetry_plots.py`` ``_mark`` and ``components/track_map.py``
follow dot), so frames reuse that same ordering.
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go

from components import theme

# Row order in the 5-row telemetry subplot (see telemetry_plots.py `traces`).
_TELEMETRY_ROWS = [(1, "Speed"), (3, "Throttle"), (4, "Brake"), (5, "Gear")]


def _step_indices(n: int, max_frames: int = 180) -> np.ndarray:
    """Evenly spaced frame indices over n samples, capped at max_frames."""
    if n <= max_frames:
        return np.arange(n)
    return np.linspace(0, n - 1, max_frames).round().astype(int)


def _marker_color(aligned: dict, key: str) -> str:
    return theme.dark_safe(
        aligned.get("colors", {}).get(key, theme.MUTED)
    )


def telemetry_marker_traces(aligned: dict, fd: float) -> list[go.Scatter]:
    """The 9 follow-along marker traces appended by ``telemetry_figure``.

    Order (must match ``telemetry_figure``'s ``_mark`` exactly):
      Speed A, Speed B, Throttle A, Throttle B, Brake A, Brake B,
      Gear A, Gear B, Delta
    """
    x = aligned["a"]["Distance"].to_numpy(dtype=float)
    traces: list[go.Scatter] = []

    for _row, col in _TELEMETRY_ROWS:
        for key in ("a", "b"):
            series = aligned[key][col].to_numpy(dtype=float)
            yv = float(np.interp(fd, x, series))
            traces.append(
                go.Scatter(
                    x=[fd],
                    y=[yv],
                    mode="markers",
                    marker=dict(
                        size=8,
                        color=_marker_color(aligned, key),
                        symbol="circle",
                        line=dict(width=1.5, color="#FFFFFF"),
                    ),
                    showlegend=False,
                    hoverinfo="none",
                )
            )

    d = float(
        np.interp(fd, x, aligned["delta"]["Delta_s"].to_numpy(dtype=float))
    )
    traces.append(
        go.Scatter(
            x=[fd],
            y=[d],
            mode="markers",
            marker=dict(
                size=8,
                color=theme.ACCENT,
                symbol="circle",
                line=dict(width=1.5, color="#FFFFFF"),
            ),
            showlegend=False,
            hoverinfo="none",
        )
    )
    return traces


def build_telemetry_frames(
    aligned: dict,
    dist_min: float,
    dist_max: float,
    max_frames: int = 180,
) -> list[go.Frame]:
    """Frames that sweep the follow-along markers across all 5 telemetry rows.

    Each frame's ``data`` holds the 9 marker traces at one distance sample, in
    the same order/index as the base figure's trailing marker traces, so Plotly
    updates them in place.
    """
    x = aligned["a"]["Distance"].to_numpy(dtype=float)
    indices = _step_indices(len(x), max_frames)
    frames: list[go.Frame] = []
    for step_i, idx in enumerate(indices):
        fd = float(x[idx])
        frames.append(
            go.Frame(
                data=telemetry_marker_traces(aligned, fd),
                name=str(step_i),
            )
        )
    return frames


def follow_dot_trace(aligned: dict, fd: float, rotation_deg: float = 0.0) -> go.Scatter:
    """The follow-along position dot appended by ``track_map_figure`` (last trace)."""
    import numpy as np

    frame = aligned["a"]
    x = frame["X"].to_numpy(dtype=float)
    y = frame["Y"].to_numpy(dtype=float)
    dist = frame["Distance"].to_numpy(dtype=float)
    colors = {
        key: theme.dark_safe(aligned.get("colors", {}).get(key, "#9C9CAA"))
        for key in ("a", "b")
    }

    angle = np.deg2rad(rotation_deg)
    cos_a, sin_a = np.cos(angle), np.sin(angle)
    xr = x * cos_a - y * sin_a
    yr = x * sin_a + y * cos_a

    index = int(np.argmin(np.abs(dist - float(fd))))
    fx, fy = float(xr[index]), float(yr[index])

    return go.Scatter(
        x=[fx],
        y=[fy],
        mode="markers",
        marker=dict(
            size=16,
            color=colors["a"],
            symbol="circle",
            line=dict(width=2, color="#FFFFFF"),
        ),
        showlegend=False,
        hoverinfo="skip",
        hovertemplate=f"Lap position: {fd:.0f} m<extra></extra>",
    )


def build_track_map_frames(
    aligned: dict,
    rotation_deg: float,
    dist_min: float,
    dist_max: float,
    max_frames: int = 180,
) -> list[go.Frame]:
    """Frames that move the follow-along dot along driver A's track path.

    Each frame carries a single trace (the follow dot) which Plotly matches to
    the base figure's final trace.
    """
    x = aligned["a"]["Distance"].to_numpy(dtype=float)
    indices = _step_indices(len(x), max_frames)
    frames: list[go.Frame] = []
    for step_i, idx in enumerate(indices):
        fd = float(x[idx])
        frames.append(
            go.Frame(
                data=[follow_dot_trace(aligned, fd, rotation_deg)],
                name=str(step_i),
            )
        )
    return frames


def add_animation_controls(fig: go.Figure, frame_duration: int = 120) -> go.Figure:
    """Attach Play / Pause buttons to a figure that already has frames.

    Play/Pulse run client-side via Plotly.js once ``fig.frames`` is set — no
    Python callback needed for the animation loop itself.
    """
    fig.update_layout(
        updatemenus=[
            dict(
                type="buttons",
                direction="left",
                x=0.0,
                y=1.12,
                xanchor="left",
                yanchor="top",
                showactive=False,
                pad=dict(r=10, t=10),
                buttons=[
                    dict(
                        label="Play",
                        method="animate",
                        args=[
                            None,
                            dict(
                                frame=dict(
                                    duration=frame_duration, redraw=True
                                ),
                                fromcurrent=True,
                                transition=dict(duration=0, easing="linear"),
                            ),
                        ],
                    ),
                    dict(
                        label="Pause",
                        method="animate",
                        args=[
                            [None],
                            dict(
                                frame=dict(duration=0, redraw=False),
                                mode="immediate",
                                transition=dict(duration=0),
                            ),
                        ],
                    ),
                ],
            )
        ],
    )
    return fig


def attach_slider_steps(fig: go.Figure, n_frames: int) -> go.Figure:
    """Populate the animation slider with one step per frame."""
    steps = []
    for i in range(n_frames):
        steps.append(
            dict(
                method="animate",
                args=[
                    [str(i)],
                    dict(
                        mode="immediate",
                        frame=dict(duration=0, redraw=True),
                        transition=dict(duration=0),
                    ),
                ],
                label=str(i),
            )
        )
    if fig.layout.sliders:
        fig.layout.sliders[0]["steps"] = steps
    return fig
