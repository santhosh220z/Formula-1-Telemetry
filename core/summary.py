import numpy as np
import pandas as pd

SUMMARY_COLUMNS = ("driver", "lap_time_s", "top_speed_kmh", "avg_speed_kmh")


def _driver_metrics(frame: pd.DataFrame) -> tuple[float, float]:
    speed = frame["Speed"].to_numpy(dtype=float)
    distance = frame["Distance"].to_numpy(dtype=float)
    time = frame["Time"].to_numpy(dtype=float)
    top_speed = float(np.nanmax(speed)) if np.isfinite(speed).any() else float("nan")
    span_s = float(time[-1] - time[0])
    span_m = float(distance[-1] - distance[0])
    avg_speed = span_m / span_s * 3.6 if span_s > 0 else float("nan")
    return top_speed, avg_speed


def lap_summary(aligned: dict, lap_time_a: float, lap_time_b: float) -> pd.DataFrame:
    """Per-driver lap time, top speed and average speed for the verdict strip."""
    rows = []
    for key, driver, lap_time in (
        ("a", aligned["driver_a"], lap_time_a),
        ("b", aligned["driver_b"], lap_time_b),
    ):
        top_speed, avg_speed = _driver_metrics(aligned[key])
        rows.append(
            {
                "driver": driver,
                "lap_time_s": float(lap_time),
                "top_speed_kmh": top_speed,
                "avg_speed_kmh": avg_speed,
            }
        )
    summary = pd.DataFrame(rows, columns=list(SUMMARY_COLUMNS))
    summary.attrs["delta_s"] = float(lap_time_b) - float(lap_time_a)
    return summary
