import pandas as pd
import pytest


class FakeSession:
    def __init__(self, laps, results=None):
        self.laps = laps
        self.results = results if results is not None else pd.DataFrame()


def test_session_codes_allowlist():
    from core.session_manager import SESSION_CODES

    assert SESSION_CODES == ["Q", "R", "S", "SQ", "SS", "FP1", "FP2", "FP3"]


def test_validate_session_code_returns_uppercase_code():
    from core.session_manager import validate_session_code

    assert validate_session_code("q") == "Q"
    assert validate_session_code("fp2") == "FP2"


def test_validate_session_code_accepts_sprint_codes():
    from core.session_manager import validate_session_code

    assert validate_session_code("s") == "S"
    assert validate_session_code("sq") == "SQ"
    assert validate_session_code("ss") == "SS"


def test_validate_session_code_rejects_unknown():
    from core.session_manager import validate_session_code

    with pytest.raises(ValueError):
        validate_session_code("X")


def test_filter_event_schedule_drops_testing_keeps_chronology():
    from core.session_manager import filter_event_schedule

    schedule = pd.DataFrame(
        {
            "EventName": [
                "Pre-Season Testing 2024",
                "Bahrain Grand Prix",
                "Saudi Arabian Grand Prix",
                "TESTING something",
            ],
            "EventDate": pd.to_datetime(
                ["2024-02-21", "2024-03-02", "2024-03-09", "2024-05-01"]
            ),
        }
    )

    events = filter_event_schedule(schedule)

    assert events == ["Bahrain Grand Prix", "Saudi Arabian Grand Prix"]


def schedule_frame(rows) -> pd.DataFrame:
    columns = ["EventName"] + [f"Session{i}" for i in range(1, 6)]
    return pd.DataFrame([dict(zip(columns, row)) for row in rows], columns=columns)


def test_sessions_from_schedule_maps_conventional_weekend():
    from core.session_manager import sessions_from_schedule

    schedule = schedule_frame(
        [("Bahrain Grand Prix", "Practice 1", "Practice 2", "Practice 3", "Qualifying", "Race")]
    )

    codes = sessions_from_schedule(schedule, "Bahrain Grand Prix")

    assert codes == ["FP1", "FP2", "FP3", "Q", "R"]


def test_sessions_from_schedule_maps_modern_sprint_weekend():
    from core.session_manager import sessions_from_schedule

    schedule = schedule_frame(
        [
            ("Austrian Grand Prix", "Practice 1", "Sprint Qualifying", "Sprint", "Qualifying", "Race"),
            ("Old Sprint", "Practice 1", "Qualifying", "Sprint Shootout", "Sprint", "Race"),
        ]
    )

    assert sessions_from_schedule(schedule, "Austrian Grand Prix") == ["FP1", "SQ", "S", "Q", "R"]
    assert sessions_from_schedule(schedule, "Old Sprint") == ["FP1", "Q", "SS", "S", "R"]


def test_sessions_from_schedule_unknown_event_raises():
    from core.session_manager import sessions_from_schedule

    schedule = schedule_frame(
        [("Bahrain Grand Prix", "Practice 1", "Practice 2", "Practice 3", "Qualifying", "Race")]
    )

    with pytest.raises(ValueError):
        sessions_from_schedule(schedule, "Missing Grand Prix")


def test_available_sessions_uses_schedule(monkeypatch):
    from core import session_manager

    schedule = schedule_frame(
        [
            ("Bahrain Grand Prix", "Practice 1", "Practice 2", "Practice 3", "Qualifying", "Race"),
            ("Austrian Grand Prix", "Practice 1", "Sprint Qualifying", "Sprint", "Qualifying", "Race"),
        ]
    )
    monkeypatch.setattr(
        session_manager.fastf1, "get_event_schedule", lambda year: schedule
    )

    assert session_manager.available_sessions(2024, "Austrian Grand Prix", timeout=5) == [
        "FP1", "SQ", "S", "Q", "R",
    ]


def test_event_summary_reports_round_location_and_date(monkeypatch):
    from core import session_manager

    schedule = pd.DataFrame(
        {
            "RoundNumber": [1, 2],
            "EventName": ["Bahrain Grand Prix", "Saudi Arabian Grand Prix"],
            "Country": ["Bahrain", "Saudi Arabia"],
            "Location": ["Sakhir", "Jeddah"],
            "EventDate": pd.to_datetime(["2024-03-02", "2024-03-09"]),
        }
    )
    monkeypatch.setattr(
        session_manager.fastf1, "get_event_schedule", lambda year: schedule
    )

    meta = session_manager.event_summary(2024, "Saudi Arabian Grand Prix", timeout=5)

    assert meta == {
        "round": 2,
        "country": "Saudi Arabia",
        "location": "Jeddah",
        "date": "2024-03-09",
    }


def test_event_summary_unknown_event_raises(monkeypatch):
    from core import session_manager

    monkeypatch.setattr(
        session_manager.fastf1,
        "get_event_schedule",
        lambda year: schedule_frame([("Bahrain Grand Prix", "Practice 1", "Practice 2", "Practice 3", "Qualifying", "Race")])
    )

    with pytest.raises(ValueError):
        session_manager.event_summary(2024, "Missing Grand Prix", timeout=5)


def test_has_timing_data_true_when_any_lap_timed():
    from core.session_manager import has_timing_data

    laps = pd.DataFrame({"LapTime": pd.to_timedelta([None, "00:01:31.5"])})
    assert has_timing_data(FakeSession(laps)) is True


def test_has_timing_data_false_when_all_laptimes_nat():
    from core.session_manager import has_timing_data

    laps = pd.DataFrame({"LapTime": pd.to_timedelta([None, None])})
    assert has_timing_data(FakeSession(laps)) is False


def test_has_timing_data_false_when_no_laps():
    from core.session_manager import has_timing_data

    laps = pd.DataFrame({"LapTime": pd.to_timedelta([])})
    assert has_timing_data(FakeSession(laps)) is False


def test_parse_lap_label_fastest_returns_none():
    from core.session_manager import parse_lap_label

    assert parse_lap_label("Fastest (default)") is None


def test_parse_lap_label_extracts_number():
    from core.session_manager import parse_lap_label

    assert parse_lap_label("Lap 5 · 1:20.3") == 5
    assert parse_lap_label("Lap 12") == 12


def test_parse_lap_label_rejects_garbage():
    from core.session_manager import parse_lap_label

    with pytest.raises(ValueError):
        parse_lap_label("nonsense")


def test_available_events_returns_filtered_schedule(monkeypatch):
    from core import session_manager

    schedule = pd.DataFrame(
        {
            "EventName": ["Pre-Season Testing 2024", "Bahrain Grand Prix"],
            "EventDate": pd.to_datetime(["2024-02-21", "2024-03-02"]),
        }
    )
    monkeypatch.setattr(
        session_manager.fastf1, "get_event_schedule", lambda year: schedule
    )

    assert session_manager.available_events(2024, timeout=5) == ["Bahrain Grand Prix"]


def test_available_events_times_out_on_stalled_fetch(monkeypatch):
    import time as _time

    from core import session_manager

    def stall(year):
        _time.sleep(5)

    monkeypatch.setattr(session_manager.fastf1, "get_event_schedule", stall)

    with pytest.raises(TimeoutError):
        session_manager.available_events(2024, timeout=0.2)


def test_available_events_reraises_fetch_failure(monkeypatch):
    from core import session_manager

    def boom(year):
        raise RuntimeError("api down")

    monkeypatch.setattr(session_manager.fastf1, "get_event_schedule", boom)

    with pytest.raises(RuntimeError, match="api down"):
        session_manager.available_events(2024, timeout=2)


def test_driver_candidates_lists_codes_with_color_fallback(monkeypatch):
    from core import session_manager

    def boom(*args, **kwargs):
        raise RuntimeError("plotting API changed")

    monkeypatch.setattr(session_manager.fastf1.plotting, "get_driver_color", boom)

    laps = pd.DataFrame(
        {
            "Driver": ["VER", "ALB", "VER"],
            "FullName": ["Max Verstappen", "Alexander Albon", "Max Verstappen"],
            "TeamName": ["Red Bull", "Williams", "Red Bull"],
        }
    )

    candidates = session_manager.driver_candidates(FakeSession(laps))

    assert list(candidates.index) == ["ALB", "VER"]
    assert candidates.loc["VER", "name"] == "Max Verstappen"
    assert candidates.loc["VER", "team"] == "Red Bull"
    assert candidates["color"].notna().all()
    assert candidates["color"].nunique() == 2


def test_driver_candidates_prefers_results_metadata(monkeypatch):
    from core import session_manager

    monkeypatch.setattr(
        session_manager.fastf1.plotting, "get_driver_color", lambda *args, **kwargs: "#123456"
    )

    laps = pd.DataFrame({"Driver": ["VER"], "Team": ["Old Team"]})
    results = pd.DataFrame(
        {
            "Abbreviation": ["VER"],
            "FullName": ["Max Verstappen"],
            "TeamName": ["Red Bull Racing"],
        }
    )

    candidates = session_manager.driver_candidates(FakeSession(laps, results))

    assert candidates.loc["VER", "name"] == "Max Verstappen"
    assert candidates.loc["VER", "team"] == "Red Bull Racing"


def test_driver_candidates_falls_back_to_laps_team(monkeypatch):
    from core import session_manager

    monkeypatch.setattr(
        session_manager.fastf1.plotting, "get_driver_color", lambda *args, **kwargs: "#123456"
    )

    laps = pd.DataFrame({"Driver": ["VER"], "Team": ["Red Bull Racing"]})

    candidates = session_manager.driver_candidates(FakeSession(laps))

    assert candidates.loc["VER", "name"] == "VER"
    assert candidates.loc["VER", "team"] == "Red Bull Racing"


def test_get_driver_headshot_url_extracts_from_results(monkeypatch):
    from core import session_manager
    import pandas as pd

    # Mock requests.head to fail (no year-specific URLs available in test)
    def mock_head(url, timeout):
        class MockResp:
            status_code = 404
        return MockResp()
    monkeypatch.setattr(session_manager.requests, "head", staticmethod(mock_head))

    # Mock session with results containing HeadshotUrl
    class MockSession:
        def __init__(self):
            self.results = pd.DataFrame({
                "Abbreviation": ["VER", "HAM"],
                "HeadshotUrl": ["https://example.com/ver.png", "https://example.com/ham.png"]
            })

    session = MockSession()
    url = session_manager.get_driver_headshot_url(session, "VER", 2024)
    assert url == "https://example.com/ver.png"

    url = session_manager.get_driver_headshot_url(session, "HAM", 2024)
    assert url == "https://example.com/ham.png"

    # Missing driver returns None (no HeadshotUrl, HEAD requests fail)
    url = session_manager.get_driver_headshot_url(session, "NOR", 2024)
    assert url is None


def test_get_driver_headshot_url_handles_missing_results(monkeypatch):
    from core import session_manager

    def mock_head(url, timeout):
        class MockResp:
            status_code = 404
        return MockResp()
    monkeypatch.setattr(session_manager.requests, "head", staticmethod(mock_head))

    class MockSession:
        def __init__(self):
            self.results = None

    session = MockSession()
    url = session_manager.get_driver_headshot_url(session, "VER", 2024)
    assert url is None


def test_get_driver_headshot_url_handles_missing_headshot_column(monkeypatch):
    from core import session_manager
    import pandas as pd

    def mock_head(url, timeout):
        class MockResp:
            status_code = 404
        return MockResp()
    monkeypatch.setattr(session_manager.requests, "head", staticmethod(mock_head))

    class MockSession:
        def __init__(self):
            self.results = pd.DataFrame({
                "Abbreviation": ["VER"],
                "SomeOtherColumn": ["value"]
            })

    session = MockSession()
    url = session_manager.get_driver_headshot_url(session, "VER", 2024)
    assert url is None


def test_download_driver_headshot_caches_result(monkeypatch):
    from core import session_manager

    # Clear cache before test
    session_manager._headshot_cache.clear()

    class MockSession:
        def __init__(self):
            self.results = None  # Will use get_driver_headshot_url mock

    class MockResponse:
        def __init__(self, content, content_type):
            self.content = content
            self.headers = {"Content-Type": content_type}

    call_count = {"count": 0}

    def mock_req_get(url, timeout):
        call_count["count"] += 1
        return MockResponse(b"fake-image-data", "image/png")

    # Mock get_driver_headshot_url to return a test URL
    def mock_get_url(session, driver_code, year):
        return "https://example.com/ver.png"

    monkeypatch.setattr(session_manager, "get_driver_headshot_url", mock_get_url)
    monkeypatch.setattr(session_manager.requests, "get", staticmethod(mock_req_get))

    session = MockSession()

    # First call - should fetch
    result1 = session_manager.download_driver_headshot(session, "VER", 2024, "Austrian Grand Prix")
    assert result1 == b"fake-image-data"
    assert call_count["count"] == 1

    # Second call - should use cache
    result2 = session_manager.download_driver_headshot(session, "VER", 2024, "Austrian Grand Prix")
    assert result2 == b"fake-image-data"
    assert call_count["count"] == 1  # No additional network call


def test_download_driver_headshot_returns_none_on_invalid_content_type(monkeypatch):
    from core import session_manager

    session_manager._headshot_cache.clear()

    class MockSession:
        def __init__(self):
            pass

    class MockResponse:
        def __init__(self):
            self.content = b"not-an-image"
            self.headers = {"Content-Type": "text/html"}

    def mock_req_get(url, timeout):
        return MockResponse()

    def mock_get_url(session, driver_code, year):
        return "https://example.com/ver.png"

    monkeypatch.setattr(session_manager, "get_driver_headshot_url", mock_get_url)
    monkeypatch.setattr(session_manager.requests, "get", staticmethod(mock_req_get))

    session = MockSession()
    result = session_manager.download_driver_headshot(session, "VER", 2024, "Austrian Grand Prix")
    assert result is None


def test_download_driver_headshot_returns_none_on_network_error(monkeypatch):
    from core import session_manager

    session_manager._headshot_cache.clear()

    class MockSession:
        def __init__(self):
            pass

    def mock_req_get(url, timeout):
        raise Exception("Network error")

    def mock_get_url(session, driver_code, year):
        return "https://example.com/ver.png"

    monkeypatch.setattr(session_manager, "get_driver_headshot_url", mock_get_url)
    monkeypatch.setattr(session_manager.requests, "get", staticmethod(mock_req_get))

    session = MockSession()
    result = session_manager.download_driver_headshot(session, "VER", 2024, "Austrian Grand Prix")
    assert result is None


def test_download_driver_headshot_returns_none_when_no_url(monkeypatch):
    from core import session_manager

    session_manager._headshot_cache.clear()

    class MockSession:
        def __init__(self):
            pass

    def mock_get_url(session, driver_code, year):
        return None

    monkeypatch.setattr(session_manager, "get_driver_headshot_url", mock_get_url)

    session = MockSession()
    result = session_manager.download_driver_headshot(session, "VER", 2024, "Austrian Grand Prix")
    assert result is None
