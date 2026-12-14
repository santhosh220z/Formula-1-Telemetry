import os
import re
import threading
import unicodedata

import fastf1
import fastf1.plotting
import pandas as pd
import requests
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(_REPO_ROOT, ".fastf1_cache")
DRIVER_HEADSHOTS_DIR = os.path.join(CACHE_DIR, "driver_headshots")

SESSION_CODES = ["Q", "R", "S", "SQ", "SS", "FP1", "FP2", "FP3"]

_SESSION_NAME_TO_CODE = {
    "Practice 1": "FP1",
    "Practice 2": "FP2",
    "Practice 3": "FP3",
    "Qualifying": "Q",
    "Race": "R",
    "Sprint": "S",
    "Sprint Qualifying": "SQ",
    "Sprint Shootout": "SS",
}

_SCHEDULE_TIMEOUT_S = 10.0

_FALLBACK_COLORS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]

_headshot_cache = {} # In-memory cache keyed by (year, event, driver_code)

_cache_enabled = False


def enable_cache() -> None:
    global _cache_enabled
    if _cache_enabled:
        return
    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(DRIVER_HEADSHOTS_DIR, exist_ok=True)
    fastf1.Cache.configure(cache_dir=CACHE_DIR)
    _cache_enabled = True


def validate_session_code(code: str) -> str:
    session_code = str(code).upper()
    if session_code not in SESSION_CODES:
        raise ValueError(f"Unsupported session code {code!r}; choose from {SESSION_CODES}")
    return session_code


def filter_event_schedule(schedule: pd.DataFrame) -> list[str]:
    names = schedule["EventName"].dropna()
    is_testing = names.str.lower().str.contains("test")
    return list(names[~is_testing])


def sessions_from_schedule(schedule: pd.DataFrame, event: str) -> list[str]:
    match = schedule[schedule["EventName"] == event]
    if match.empty:
        raise ValueError(f"Event {event!r} is not on this season's schedule")
    row = match.iloc[0]
    codes = []
    for index in range(1, 6):
        name = row.get(f"Session{index}")
        if pd.isna(name):
            continue
        code = _SESSION_NAME_TO_CODE.get(str(name))
        if code is not None:
            codes.append(code)
    if not codes:
        raise ValueError(f"No known sessions in the schedule for {event!r}")
    return codes


def _load_schedule(year: int, timeout: float) -> pd.DataFrame:
    outcome: dict = {}

    def _fetch():
        try:
            outcome["schedule"] = fastf1.get_event_schedule(year)
        except BaseException as exc:  # re-raised in the caller thread below
            outcome["error"] = exc

    reader = threading.Thread(target=_fetch, daemon=True)
    reader.start()
    reader.join(timeout)
    if reader.is_alive():
        raise TimeoutError(
            f"F1 schedule fetch for {year} timed out after {timeout:g}s; "
            "check your connection and retry."
        )
    if "error" in outcome:
        raise outcome["error"]
    return outcome["schedule"]


def available_events(year: int, timeout: float = _SCHEDULE_TIMEOUT_S) -> list[str]:
    return filter_event_schedule(_load_schedule(year, timeout))


def available_sessions(
    year: int, event: str, timeout: float = _SCHEDULE_TIMEOUT_S
) -> list[str]:
    return sessions_from_schedule(_load_schedule(year, timeout), event)


def _clean_text(value) -> str:
    return "" if pd.isna(value) else str(value)


def event_summary(year: int, event: str, timeout: float = _SCHEDULE_TIMEOUT_S) -> dict:
    schedule = _load_schedule(year, timeout)
    match = schedule[schedule["EventName"] == event]
    if match.empty:
        raise ValueError(f"Event {event!r} is not on this season's schedule")
    row = match.iloc[0]
    date = row.get("EventDate")
    return {
        "round": int(row["RoundNumber"]),
        "country": _clean_text(row.get("Country")),
        "location": _clean_text(row.get("Location")),
        "date": "" if pd.isna(date) else pd.to_datetime(date).date().isoformat(),
    }


def parse_lap_label(label: str):
    parts = label.split()
    if parts and parts[0] == "Fastest":
        return None
    if len(parts) >= 2 and parts[0] == "Lap":
        try:
            return int(parts[1])
        except ValueError:
            pass
    raise ValueError(f"Unrecognized lap label {label!r}")


_SESSION_LOAD_TIMEOUT_S = 30.0

def _load_session_with_timeout(year: int, event: str, code: str, timeout: float):
    outcome: dict = {}
    def _fetch():
        try:
            enable_cache()
            session = fastf1.get_session(year, event, validate_session_code(code))
            session.load()
            outcome["session"] = session
        except BaseException as exc:
            outcome["error"] = exc
    t = threading.Thread(target=_fetch, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise TimeoutError(
            f"Session load for {year} {event} {code} timed out after {timeout:g}s; "
            "check your connection and retry."
        )
    if "error" in outcome:
        raise outcome["error"]
    return outcome["session"]

def load_session(year: int, event: str, code: str, timeout: float = _SESSION_LOAD_TIMEOUT_S):
    return _load_session_with_timeout(year, event, code, timeout)


def _driver_value(row, column: str, fallback):
    if row is None:
        return fallback
    value = row.get(column, fallback)
    if pd.isna(value):
        return fallback
    return value


def driver_candidates(session) -> pd.DataFrame:
    laps = session.laps
    results = getattr(session, "results", None)
    by_code = pd.DataFrame()
    if (
        isinstance(results, pd.DataFrame)
        and not results.empty
        and "Abbreviation" in results.columns
    ):
        by_code = results.drop_duplicates("Abbreviation").set_index("Abbreviation")
    rows = []
    for code, group in laps.groupby("Driver"):
        first = group.iloc[0]
        meta = by_code.loc[code] if code in by_code.index else None
        name = _driver_value(meta, "FullName", None)
        if name is None:
            name = _driver_value(first, "FullName", code)
        team = _driver_value(meta, "TeamName", None)
        if team is None:
            team = _driver_value(first, "TeamName", _driver_value(first, "Team", ""))
        rows.append({"code": code, "name": name, "team": team})
    candidates = pd.DataFrame(rows).set_index("code").sort_index()
    colors = []
    for i, code in enumerate(candidates.index):
        try:
            colors.append(fastf1.plotting.get_driver_color(code, session))
        except Exception:
            colors.append(_FALLBACK_COLORS[i % len(_FALLBACK_COLORS)])
    candidates["color"] = colors
    return candidates[["name", "team", "color"]]


# Image key logic removed as we use HeadshotUrl directly from FastF1 results

def get_driver_headshot_url(session, driver_code: str, year: int) -> str | None:
    code_lower = driver_code.lower()
    code_upper = driver_code.upper()
    year_patterns = [
        f"https://www.formula1.com/content/dam/fom-website/drivers/{year}/{code_lower}/{code_lower}.png",
        f"https://media.formula1.com/content/dam/fom-website/drivers/{year}/{code_lower}/{code_lower}.png",
        f"https://www.formula1.com/content/dam/fom-website/drivers/{year}/{code_upper}/{code_upper}.png",
    ]

    # Try year-specific URLs first
    try:
        for url in year_patterns:
            response = requests.head(url, timeout=5)
            if response.status_code == 200:
                content_type = response.headers.get('Content-Type', '')
                if content_type.startswith('image/'):
                    return url
    except Exception:
        pass

    # Fall back to session.results HeadshotUrl (current image, not year-specific)
    if hasattr(session, "results") and isinstance(session.results, pd.DataFrame):
        row = session.results[session.results["Abbreviation"] == driver_code]
        if not row.empty and "HeadshotUrl" in row.columns:
            url = str(row["HeadshotUrl"].iloc[0])
            if url and url.lower() not in ("nan", "none", ""):
                return url

    return None


def download_driver_headshot(session, driver_code: str, year: int, event: str) -> bytes | None:
    key = (year, event, driver_code)
    if key in _headshot_cache:
        return _headshot_cache[key]

    url = get_driver_headshot_url(session, driver_code, year)
    if not url:
        print(f"[headshot] No HeadshotUrl for {driver_code} in session results")
        return None

    try:
        response = requests.get(url, timeout=10)

        content_type = response.headers.get('Content-Type', '')
        if not content_type.startswith('image/'):
            print(f"[headshot] Invalid content-type for {driver_code} ({year}): {content_type}")
            return None

        image_bytes = response.content
        _headshot_cache[key] = image_bytes
        print(f"[headshot] Downloaded {len(image_bytes)} bytes for {driver_code} ({year})")
        return image_bytes
    except Exception as exc:
        print(f"[headshot] Failed to download {driver_code} ({year}): {exc}")
        return None


def get_circuit_info(session):
    circuit_info = session.get_circuit_info()
    return circuit_info.corners, circuit_info.rotation


def has_timing_data(session) -> bool:
    laps = session.laps
    if "LapTime" not in laps.columns or laps.empty:
        return False
    return bool(laps["LapTime"].notna().any())


def best_lap(session, driver: str):
    driver_laps = session.laps.pick_drivers(driver)
    lap = driver_laps.pick_fastest()
    if lap is None or pd.isna(getattr(lap, "LapTime", None)):
        raise ValueError(f"No laps with a valid LapTime for driver {driver!r}")
    return lap


def laps_of(session, driver: str) -> pd.DataFrame:
    driver_laps = session.laps.pick_drivers(driver)
    timed = driver_laps[driver_laps["LapTime"].notna()]
    return timed.sort_values("LapNumber")
