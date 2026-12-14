import pandas as pd

CORNER_COLUMNS = [
    "Corner",
    "Winner",
    "Delta (s)",
    "V_min A (km/h)",
    "V_min B (km/h)",
    "Brake A (m)",
    "Brake B (m)",
    "Throttle A (m)",
    "Throttle B (m)",
]

STINT_COLUMNS = [
    "Driver",
    "Stint",
    "Compound",
    "Laps",
    "Base (s)",
    "Deg (s/lap)",
    "Deg total (s)",
    "R2",
]


def corner_frame(breakdown) -> pd.DataFrame:
    if breakdown is None or breakdown.empty:
        return pd.DataFrame(columns=CORNER_COLUMNS)
    labels = (
        breakdown["corner"].astype(str) + breakdown["letter"].fillna("").astype(str)
    )
    return pd.DataFrame(
        {
            "Corner": labels.tolist(),
            "Winner": breakdown["faster"].astype(str).tolist(),
            "Delta (s)": breakdown["corner_delta_s"].round(2).tolist(),
            "V_min A (km/h)": (breakdown["a_v_min_ms"] * 3.6).round(0).astype(int).tolist(),
            "V_min B (km/h)": (breakdown["b_v_min_ms"] * 3.6).round(0).astype(int).tolist(),
            "Brake A (m)": breakdown["a_brake_onset_dist"].round(0).tolist(),
            "Brake B (m)": breakdown["b_brake_onset_dist"].round(0).tolist(),
            "Throttle A (m)": breakdown["a_throttle_pickup_dist"].round(0).tolist(),
            "Throttle B (m)": breakdown["b_throttle_pickup_dist"].round(0).tolist(),
        }
    )


def winner_cells(
    frame: pd.DataFrame,
    breakdown,
    driver_a: str | None = None,
    driver_b: str | None = None,
) -> pd.DataFrame:
    """Mask of the winning driver's V_min cell per row (empty string elsewhere).

    `faster` holds driver codes in production (e.g. "VER"). When the driver
    codes are supplied they are matched directly; otherwise the legacy
    "A"/"B" shorthand is used.
    """
    styles = pd.DataFrame("", index=frame.index, columns=frame.columns)
    if breakdown is None or breakdown.empty or frame.empty:
        return styles

    a_col = styles.columns.get_loc("V_min A (km/h)")
    b_col = styles.columns.get_loc("V_min B (km/h)")
    for position, faster in enumerate(breakdown["faster"]):
        if faster in (None, "Tie") or (isinstance(faster, float) and pd.isna(faster)):
            continue
        if driver_a is not None and driver_b is not None:
            if faster == driver_a:
                styles.iloc[position, a_col] = "winner"
            elif faster == driver_b:
                styles.iloc[position, b_col] = "winner"
            continue
        if faster == "A":
            styles.iloc[position, a_col] = "winner"
        elif faster == "B":
            styles.iloc[position, b_col] = "winner"
    return styles


def stint_frame(stats) -> pd.DataFrame:
    if stats is None or stats.empty:
        return pd.DataFrame(columns=STINT_COLUMNS)
    r2 = stats["r2"] if "r2" in stats.columns else pd.Series(float("nan"), index=stats.index)
    return pd.DataFrame(
        {
            "Driver": stats["driver"].astype(str).tolist(),
            "Stint": stats["stint"].astype(int).astype(str).tolist(),
            "Compound": stats["compound"].astype(str).tolist(),
            "Laps": stats["laps"].astype(int).astype(str).tolist(),
            "Base (s)": stats["base_s"].round(2).tolist(),
            "Deg (s/lap)": stats["deg_slope_s_per_lap"].round(3).tolist(),
            "Deg total (s)": stats["deg_total_s"].round(2).tolist(),
            "R2": r2.round(3).tolist(),
        }
    )
