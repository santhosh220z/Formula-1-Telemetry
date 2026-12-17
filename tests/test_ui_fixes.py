import importlib.util
from pathlib import Path

import pytest
from dash import dcc, html

from components import landing, minitabs

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def app_module():
    spec = importlib.util.spec_from_file_location("app_ui_fixes", str(APP))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _walk(component):
    if isinstance(component, (list, tuple)):
        for child in component:
            yield from _walk(child)
        return
    if hasattr(component, "to_plotly_json"):
        yield component
        yield from _walk(getattr(component, "children", None))


def _hrefs(layout):
    return [c.href for c in _walk(layout) if isinstance(c, html.A)]


def test_root_layout_has_single_location(app_module):
    locations = [c for c in _walk(app_module.app.layout) if isinstance(c, dcc.Location)]
    assert len(locations) == 1
    assert not [
        c for c in _walk(app_module.dashboard_layout()) if isinstance(c, dcc.Location)
    ]
    assert not [
        c for c in _walk(landing.landing_layout()) if isinstance(c, dcc.Location)
    ]


def test_corner_table_returns_single_component(app_module):
    result = app_module._corner_table(None, None, None, None, None, None, None)
    assert not isinstance(result, tuple)
    assert result is not None


def test_stints_returns_three_outputs(app_module):
    result = app_module._stints(None, None, None, None, None)
    assert isinstance(result, tuple)
    assert len(result) == 3


def _output_strings(app):
    outputs = set()
    for entry in app.callback_map.values():
        out = entry["output"]
        for item in out if isinstance(out, list) else [out]:
            outputs.add(str(item))
    return outputs


def test_minitab_callback_switches_styles_and_classes(app_module):
    outputs = _output_strings(app_module.app)
    for key in ("telemetry", "track", "corners", "stints"):
        assert f"minitab-section-{key}.style" in outputs
        assert f"minitab-{key}.className" in outputs


def test_minitab_nav_uses_buttons(app_module):
    nav = minitabs.minitab_nav()
    buttons = [c for c in _walk(nav) if isinstance(c, html.Button)]
    assert [b.id for b in buttons] == [
        "minitab-telemetry",
        "minitab-track",
        "minitab-corners",
        "minitab-stints",
    ]
    assert buttons[0].className == "pw-minitab is-active"
    assert all(b.type == "button" for b in buttons)


def test_replay_button_is_wired(app_module):
    assert "replay-store.data" in app_module.app.callback_map
    buttons = [
        c for c in _walk(app_module.dashboard_layout()) if isinstance(c, html.Button)
    ]
    assert any(b.id == "btn-replay" for b in buttons)


def test_auth_chip_links_reflect_state(app_module):
    app_module._AUTH_STATE["mode"] = "ok"
    assert _hrefs(app_module._auth_chip()) == ["/auth/logout"]
    app_module._AUTH_STATE["mode"] = "required"
    assert _hrefs(app_module._auth_chip()) == ["/login"]
    app_module._AUTH_STATE["mode"] = "unknown"
    assert _hrefs(app_module._auth_chip()) == []


def test_dashboard_layout_has_no_dead_ids(app_module):
    ids = {getattr(c, "id", None) for c in _walk(app_module.dashboard_layout())}
    assert "minitab-content" not in ids
    assert "landing-url" not in ids
    assert "landing-redirect" not in ids
    assert "auth-status" in ids
