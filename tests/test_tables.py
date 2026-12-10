import numpy as np
import pandas as pd


def breakdown():
    return pd.DataFrame(
        [
            {
                "corner": 1,
                "letter": "",
                "corner_distance": 150.0,
                "a_v_min_ms": 20.0,
                "b_v_min_ms": 17.0,
                "a_brake_onset_dist": 120.0,
                "b_brake_onset_dist": 118.0,
                "a_throttle_pickup_dist": 210.0,
                "b_throttle_pickup_dist": 215.0,
                "corner_delta_s": 0.42,
                "faster": "A",
            },
            {
                "corner": 2,
                "letter": "A",
                "corner_distance": 400.0,
                "a_v_min_ms": 30.0,
                "b_v_min_ms": 33.0,
                "a_brake_onset_dist": 360.0,
                "b_brake_onset_dist": 359.0,
                "a_throttle_pickup_dist": 430.0,
                "b_throttle_pickup_dist": 428.0,
                "corner_delta_s": -0.11,
                "faster": "B",
            },
            {
                "corner": 3,
                "letter": "",
                "corner_distance": 600.0,
                "a_v_min_ms": 25.0,
                "b_v_min_ms": 25.0,
                "a_brake_onset_dist": 560.0,
                "b_brake_onset_dist": 560.0,
                "a_throttle_pickup_dist": 640.0,
                "b_throttle_pickup_dist": 640.0,
                "corner_delta_s": 0.0,
                "faster": "Tie",
            },
        ]
    )


def stats():
    return pd.DataFrame(
        [
            {
                "driver": "VER",
                "stint": 1,
                "compound": "SOFT",
                "laps": 10,
                "base_s": 90.123,
                "deg_slope_s_per_lap": 0.3012,
                "deg_total_s": 3.012,
                "r2": 0.987,
            },
            {
                "driver": "HAM",
                "stint": 1,
                "compound": "MEDIUM",
                "laps": 8,
                "base_s": 91.456,
                "deg_slope_s_per_lap": 0.1501,
                "deg_total_s": 1.2,
                "r2": 0.91,
            },
        ]
    )


def test_corner_frame_labels_and_rounding():
    from components.tables import corner_frame

    frame = corner_frame(breakdown())

    assert frame["Corner"].tolist() == ["1", "2A", "3"]
    assert frame["Winner"].tolist() == ["A", "B", "Tie"]
    assert frame["Delta (s)"].tolist() == [0.42, -0.11, 0.0]
    assert frame["V_min A (km/h)"].tolist() == [72, 108, 90]
    assert frame["Brake B (m)"].tolist() == [118, 359, 560]


def test_corner_frame_empty_keeps_columns():
    from components.tables import CORNER_COLUMNS, corner_frame

    frame = corner_frame(pd.DataFrame())

    assert list(frame.columns) == CORNER_COLUMNS
    assert frame.empty


def test_stint_frame_columns_and_rounding():
    from components.tables import STINT_COLUMNS, stint_frame

    frame = stint_frame(stats())

    assert list(frame.columns) == STINT_COLUMNS
    assert frame["Base (s)"].tolist() == [90.12, 91.46]
    assert frame["Deg (s/lap)"].tolist() == [0.301, 0.15]
    assert frame["R2"].tolist() == [0.987, 0.91]


def test_stint_frame_without_r2_column_tolerates_missing():
    from components.tables import stint_frame

    frame = stint_frame(stats().drop(columns=["r2"]))

    assert frame["R2"].isna().all()


def test_corner_frame_ties_mark_both_speeds():
    from components.tables import corner_frame, winner_cells

    frame = corner_frame(breakdown())
    styles = winner_cells(frame, breakdown())

    assert styles.shape == frame.shape
    assert styles.loc[0, "V_min A (km/h)"] != ""
    assert styles.loc[0, "V_min B (km/h)"] == ""
    assert styles.loc[1, "V_min B (km/h)"] != ""
    assert styles.loc[2, "V_min A (km/h)"] == ""
    assert styles.loc[2, "V_min B (km/h)"] == ""
