import numpy as np
import pandas as pd
import pytest


def aligned():
    distance = np.array([0.0, 500.0, 1000.0])
    return {
        "driver_a": "VER",
        "driver_b": "HAM",
        "a": pd.DataFrame(
            {
                "Distance": distance,
                "Time": np.array([0.0, 25.0, 50.0]),
                "Speed": np.array([300.0, 320.0, 310.0]),
            }
        ),
        "b": pd.DataFrame(
            {
                "Distance": distance,
                "Time": np.array([0.0, 26.0, 52.0]),
                "Speed": np.array([290.0, np.nan, 305.0]),
            }
        ),
    }


def test_lap_summary_top_speed_and_average():
    from core.summary import lap_summary

    summary = lap_summary(
        aligned(), lap_time_a=83.456, lap_time_b=84.001
    ).set_index("driver")

    assert summary.loc["VER", "lap_time_s"] == pytest.approx(83.456)
    assert summary.loc["VER", "top_speed_kmh"] == pytest.approx(320.0)
    assert summary.loc["VER", "avg_speed_kmh"] == pytest.approx(72.0)
    assert summary.loc["HAM", "top_speed_kmh"] == pytest.approx(305.0)
    assert summary.loc["HAM", "lap_time_s"] == pytest.approx(84.001)


def test_lap_summary_delta_positive_means_a_faster():
    from core.summary import lap_summary

    summary = lap_summary(aligned(), lap_time_a=83.456, lap_time_b=84.001)

    assert summary.attrs["delta_s"] == pytest.approx(0.545, abs=1e-3)


def test_lap_summary_zero_time_span_yields_nan_average():
    from core.summary import lap_summary

    data = aligned()
    data["a"] = data["a"].assign(Time=[5.0, 5.0, 5.0])

    summary = lap_summary(data, lap_time_a=83.0, lap_time_b=84.0).set_index("driver")

    assert np.isnan(summary.loc["VER", "avg_speed_kmh"])
