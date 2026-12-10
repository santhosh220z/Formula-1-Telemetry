import numpy as np
import pandas as pd


def aligned():
    distance = np.arange(0.0, 1000.0, 10.0)
    time = distance / 50.0
    frame_a = pd.DataFrame(
        {
            "Distance": distance,
            "Time": time,
            "Speed": 180.0 + 0 * distance,
            "Throttle": 90.0 + 0 * distance,
            "Brake": 0.0 + 0 * distance,
            "Gear": 8.0 + 0 * distance,
            "X": distance,
            "Y": np.zeros_like(distance),
        }
    )
    frame_b = frame_a.copy()
    frame_b["Time"] = time + 0.2 * (distance - 500.0) / 500.0
    return {
        "driver_a": "A",
        "driver_b": "B",
        "a": frame_a,
        "b": frame_b,
        "delta": pd.DataFrame({"Distance": distance, "Delta_s": frame_b["Time"] - frame_a["Time"]}),
        "grid": distance,
        "colors": {"a": "#1f77b4", "b": "#ff7f0e"},
    }


def breakdown():
    return pd.DataFrame(
        [
            {"corner": 1, "letter": "", "corner_distance": 200.0, "faster": "A"},
            {"corner": 2, "letter": "A", "corner_distance": 600.0, "faster": "B"},
        ]
    )


def test_telemetry_figure_draws_corner_lines_and_labels():
    from components.telemetry_plots import telemetry_figure

    fig = telemetry_figure(aligned(), corners=breakdown())

    lines = [s for s in fig.layout.shapes if s.type == "line"]
    rects = [s for s in fig.layout.shapes if s.type == "rect"]
    labels = [a.text for a in fig.layout.annotations if a.text in ("T1", "T2A")]

    assert len(lines) == 2
    assert len(rects) == 2
    assert labels == ["T1", "T2A"]


def test_telemetry_figure_highlight_adds_accent_window():
    from components.telemetry_plots import telemetry_figure

    plain = telemetry_figure(aligned(), corners=breakdown())
    highlighted = telemetry_figure(aligned(), corners=breakdown(), highlight=600.0)

    assert len(highlighted.layout.shapes) == len(plain.layout.shapes) + 1
    assert len(highlighted.layout.annotations) == len(plain.layout.annotations)


def test_telemetry_figure_without_corners_has_no_guides():
    from components.telemetry_plots import telemetry_figure

    fig = telemetry_figure(aligned())

    assert len(fig.layout.shapes) == 0


def test_telemetry_figure_shades_delta_sign_regions():
    from components.telemetry_plots import telemetry_figure

    fig = telemetry_figure(aligned())

    fills = [t for t in fig.data if getattr(t, "fill", None) == "tozeroy"]
    assert len(fills) == 2
    assert all(t.yaxis == "y2" for t in fills)
    positives = [t for t in fills if float(np.nanmax(t.y)) > 0]
    negatives = [t for t in fills if float(np.nanmin(t.y)) < 0]
    assert len(positives) == 1 and len(negatives) == 1
    assert float(np.nanmin(positives[0].y)) >= 0
    assert float(np.nanmax(negatives[0].y)) <= 0


def test_track_map_highlight_sets_axis_range():
    from components.track_map import track_map_figure

    plain = track_map_figure(aligned())
    highlighted = track_map_figure(aligned(), highlight_distance=600.0)

    assert plain.layout.xaxis.range is not None
    x0, x1 = highlighted.layout.xaxis.range
    assert x0 <= 600.0 <= x1
    assert (x1 - x0) < (plain.layout.xaxis.range[1] - plain.layout.xaxis.range[0])


def test_track_map_draws_direction_arrow():
    from components.track_map import track_map_figure

    fig = track_map_figure(aligned())

    arrows = [a for a in fig.layout.annotations if a.showarrow]
    assert len(arrows) == 1


def test_track_map_sectors_name_the_faster_driver():
    from components.track_map import track_map_figure

    sectors = pd.DataFrame(
        [{"seg": 1, "start": 0.0, "end": 1000.0, "adv_s": 0.1, "faster": "A"}]
    )

    fig = track_map_figure(aligned(), sectors=sectors)

    sector_traces = [t for t in fig.data if t.line.width == 5]
    assert len(sector_traces) == 1
    assert sector_traces[0].customdata[0][2] == "A faster"


def test_stint_figure_uses_compound_colors_and_marks_new_stints():
    from components import theme
    from components.stint_plots import stint_evolution_figure

    laps = pd.DataFrame(
        {
            "Driver": ["A"] * 6,
            "Stint": [1, 1, 1, 2, 2, 2],
            "Compound": ["SOFT"] * 3 + ["MEDIUM"] * 3,
            "TyreLife": [1, 2, 3, 1, 2, 3],
            "LapTime_s": [90.0, 90.2, 90.4, 90.1, 90.3, 90.5],
        }
    )
    stats = pd.DataFrame(
        [
            {"driver": "A", "stint": 1, "base_s": 90.0, "deg_slope_s_per_lap": 0.2, "r2": 0.99},
            {"driver": "A", "stint": 2, "base_s": 90.0, "deg_slope_s_per_lap": 0.2, "r2": 0.97},
        ]
    )

    fig = stint_evolution_figure(laps, stats, {"A": "#1f77b4"})

    points = [t for t in fig.data if t.mode == "lines+markers"]
    assert points[0].marker.color == theme.dark_safe(theme.compound_color("SOFT"))
    assert points[1].marker.color == theme.dark_safe(theme.compound_color("MEDIUM"))
    assert points[0].marker.symbol[0] == "circle"
    assert points[1].marker.symbol[0] == "circle-open"

    fits = [t for t in fig.data if t.mode == "lines"]
    assert np.isclose(fits[0].x[0], 1.0) and np.isclose(fits[0].x[-1], 3.0)
    assert fits[0].line.color == theme.dark_safe(theme.compound_color("SOFT"))
