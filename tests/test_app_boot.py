from pathlib import Path

from dash import Dash

from core import session_manager

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_dash_app_constructs(monkeypatch):
    monkeypatch.setattr(
        session_manager, "available_events", lambda year: ["Test Grand Prix"]
    )
    monkeypatch.setattr(
        session_manager, "available_sessions", lambda year, event: ["FP1", "FP2", "FP3", "Q", "R"]
    )
    monkeypatch.setattr(
        session_manager,
        "event_summary",
        lambda year, event: {"round": 1, "country": "Testland", "location": "Test City", "date": "2026-03-01"},
    )

    # Importing app.py must not start the server (guarded by __main__).
    import importlib.util

    spec = importlib.util.spec_from_file_location("app_dash", str(APP))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    app: Dash = module.app
    assert app is not None
    assert app.layout is not None

    # Expected callback outputs are registered.
    def _outputs(entry):
        output = entry["output"]
        return output if isinstance(output, list) else [output]

    output_ids = {str(o) for cbs in app.callback_map.values() for o in _outputs(cbs)}
    expected = {
        "season-year.options", "season-year.value",
        "gp-select.options", "gp-select.value",
        "session-select.options", "session-select.value",
        "driver-a.options", "driver-a.value", "driver-b.options", "driver-b.value",
        "driver-cards.children",
        "lap-a.options", "lap-a.value", "lap-b.options", "lap-b.value",
        "telemetry-chart.figure", "track-map.figure", "stats-strip.children",
        "pos-readout.children", "follow-slider.min", "follow-slider.max",
        "follow-slider.value", "follow-slider.marks",
        "corner-table.children", "download-corner-csv.data",
        "stint-chart.figure", "stint-table.children",
        "download-stint-csv.data", "compound-offset-caption.children",
    }
    missing = expected - output_ids
    assert not missing, f"Missing callback outputs: {missing}"
