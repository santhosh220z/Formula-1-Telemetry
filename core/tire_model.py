import numpy as np
import pandas as pd

_MIN_STINT_LAPS = 3

_STATS_COLUMNS = (
    "driver",
    "stint",
    "compound",
    "laps",
    "base_s",
    "deg_slope_s_per_lap",
    "deg_total_s",
    "r2",
)


def valid_laps(session) -> pd.DataFrame:
    laps = session.laps
    keep = [
        "Driver",
        "Stint",
        "Compound",
        "TyreLife",
        "LapTime",
        "PitInTime",
        "PitOutTime",
    ]
    clean = laps[[c for c in keep if c in laps.columns]].copy()
    keep_mask = (
        clean["LapTime"].notna()
        & clean["PitInTime"].isna()
        & clean["PitOutTime"].isna()
        & clean["Stint"].notna()
        & clean["Compound"].notna()
        & clean["TyreLife"].notna()
    )
    clean = clean[keep_mask].copy()
    clean = clean[~clean["Compound"].astype(str).str.contains("UNKNOWN", case=False)].copy()
    clean["LapTime_s"] = clean["LapTime"].dt.total_seconds()
    return clean


def stint_stats(session) -> pd.DataFrame:
    laps = valid_laps(session)
    rows = []
    for (driver, stint, compound), group in laps.groupby(["Driver", "Stint", "Compound"], observed=True):
        n = len(group)
        if n < _MIN_STINT_LAPS:
            continue
        slope, intercept = np.polyfit(group["TyreLife"], group["LapTime_s"], 1)
        predicted = slope * group["TyreLife"].to_numpy(dtype=float) + intercept
        actual = group["LapTime_s"].to_numpy(dtype=float)
        ss_res = float(np.sum((actual - predicted) ** 2))
        ss_tot = float(np.sum((actual - actual.mean()) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
        rows.append(
            {
                "driver": driver,
                "stint": int(stint),
                "compound": compound,
                "laps": n,
                "base_s": float(intercept),
                "deg_slope_s_per_lap": float(slope),
                "deg_total_s": float(slope * n),
                "r2": float(r2),
            }
        )
    return pd.DataFrame(rows, columns=_STATS_COLUMNS)


def compound_offsets(session) -> pd.DataFrame:
    laps = valid_laps(session)
    if laps.empty:
        return pd.DataFrame({"Compound": [], "median_s": [], "offset_s": []})
    med = laps.groupby("Compound", observed=True)["LapTime_s"].median()
    base = float(med.min())
    return pd.DataFrame(
        {"Compound": med.index, "median_s": med.to_numpy(), "offset_s": med.to_numpy() - base}
    )


def stint_degradation(session) -> tuple[pd.DataFrame, pd.DataFrame]:
    return stint_stats(session), compound_offsets(session)
