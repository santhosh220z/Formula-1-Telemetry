import importlib.util
from pathlib import Path

import pytest
from dash import dcc, html
from dash.development.base_component import Component
from flask import session as flask_session

from components import login
from core import f1_auth

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def app_module():
    spec = importlib.util.spec_from_file_location("app_login_flow", str(APP))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _walk(component):
    if isinstance(component, (list, tuple)):
        for child in component:
            yield from _walk(child)
        return
    if not isinstance(component, Component):
        return
    yield component
    yield from _walk(getattr(component, "children", None))


def _text(component):
    if isinstance(component, str):
        return component
    if isinstance(component, (list, tuple)):
        return " ".join(_text(c) for c in component)
    if isinstance(component, Component):
        return _text(getattr(component, "children", None))
    return ""


def _usable_status():
    return {"has_token": True, "valid": True}


def test_dashboard_redirects_unauthenticated_to_login_with_next(app_module):
    client = app_module.app.server.test_client()
    resp = client.get("/dash")
    assert resp.status_code == 302
    assert resp.headers["Location"].startswith("/login?next=")
    assert "%2Fdash" in resp.headers["Location"]


def test_public_routes_are_reachable(app_module):
    client = app_module.app.server.test_client()
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/assets/style.css").status_code == 200


def test_login_success_sets_session_and_redirects(app_module, monkeypatch):
    calls = []

    def fake_sign_in(username, password):
        calls.append((username, password))
        return _usable_status()

    monkeypatch.setattr(f1_auth, "sign_in", fake_sign_in)
    monkeypatch.setattr(f1_auth, "status", _usable_status)
    client = app_module.app.server.test_client()

    resp = client.post(
        "/auth/login",
        data={"username": "fan@example.com", "password": "s3cret", "next": "/dash"},
    )

    assert resp.status_code == 302
    assert resp.headers["Location"] == "/dash"
    assert calls == [("fan@example.com", "s3cret")]
    with client.session_transaction() as sess:
        assert sess["authenticated"] is True


def test_login_honors_local_next(app_module, monkeypatch):
    monkeypatch.setattr(f1_auth, "sign_in", lambda u, p: _usable_status())
    monkeypatch.setattr(f1_auth, "status", _usable_status)
    client = app_module.app.server.test_client()
    resp = client.post(
        "/auth/login",
        data={"username": "a@b.c", "password": "pw", "next": "/dash?tab=stints"},
    )
    assert resp.headers["Location"] == "/dash?tab=stints"


@pytest.mark.parametrize(
    "bad_next",
    [
        "https://evil.example",
        "//evil.example",
        "/\\evil.example",
        "/login",
        "/auth/logout",
        "/auth/logout?x=1",
        "/dash\n",
        "/",
    ],
)
def test_login_blocks_open_redirects(app_module, monkeypatch, bad_next):
    monkeypatch.setattr(f1_auth, "sign_in", lambda u, p: _usable_status())
    monkeypatch.setattr(f1_auth, "status", _usable_status)
    client = app_module.app.server.test_client()
    resp = client.post(
        "/auth/login",
        data={"username": "a@b.c", "password": "pw", "next": bad_next},
    )
    assert resp.headers["Location"] == "/dash"


def test_login_failure_shows_f1_error_and_keeps_session_anonymous(app_module, monkeypatch):
    def bad_sign_in(username, password):
        raise f1_auth.F1AuthError("Invalid username or password.")

    monkeypatch.setattr(f1_auth, "sign_in", bad_sign_in)
    client = app_module.app.server.test_client()

    resp = client.post(
        "/auth/login", data={"username": "fan@example.com", "password": "wrong"}
    )

    assert resp.headers["Location"] == "/login"
    with client.session_transaction() as sess:
        assert not sess.get("authenticated")
        assert "Direct email/password login may not be supported" in sess["login_error"]
        assert "fastf1 auth f1tv --authenticate" in sess["login_error"]


def test_login_missing_fields_never_calls_fastf1(app_module, monkeypatch):
    def _must_not_run(username, password):
        raise AssertionError("sign_in must not be called")

    monkeypatch.setattr(f1_auth, "sign_in", _must_not_run)
    client = app_module.app.server.test_client()

    resp = client.post("/auth/login", data={"username": "  ", "password": ""})

    assert resp.headers["Location"] == "/login"
    with client.session_transaction() as sess:
        assert sess["login_error"] == "Enter your F1 TV email and password."


def test_login_unexpected_error_is_generic(app_module, monkeypatch):
    def boom(username, password):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(f1_auth, "sign_in", boom)
    client = app_module.app.server.test_client()

    resp = client.post("/auth/login", data={"username": "a@b.c", "password": "pw"})

    assert resp.headers["Location"] == "/login"
    with client.session_transaction() as sess:
        assert "secret internal detail" not in sess["login_error"]
        assert sess["login_error"] == "Sign-in failed unexpectedly. Try again."


def test_expired_token_logs_session_out(app_module, monkeypatch):
    monkeypatch.setattr(
        f1_auth, "status", lambda: {"has_token": True, "valid": False}
    )
    client = app_module.app.server.test_client()
    with client.session_transaction() as sess:
        sess["authenticated"] = True

    resp = client.get("/dash")

    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login?error=expired"
    with client.session_transaction() as sess:
        assert not sess.get("authenticated")


def test_missing_token_logs_session_out(app_module, monkeypatch):
    monkeypatch.setattr(
        f1_auth, "status", lambda: {"has_token": False, "valid": False}
    )
    client = app_module.app.server.test_client()
    with client.session_transaction() as sess:
        sess["authenticated"] = True

    resp = client.get("/dash")

    assert resp.headers["Location"] == "/login?error=missing"
    with client.session_transaction() as sess:
        assert not sess.get("authenticated")


def test_inactive_claim_token_still_grants_dashboard(app_module, monkeypatch):
    monkeypatch.setattr(
        f1_auth,
        "status",
        lambda: {"has_token": True, "valid": True, "subscription": "inactive"},
    )
    client = app_module.app.server.test_client()
    with client.session_transaction() as sess:
        sess["authenticated"] = True

    resp = client.get("/dash")

    assert resp.status_code == 200
    with client.session_transaction() as sess:
        assert sess.get("authenticated") is True


def test_authenticated_dashboard_serves_index(app_module, monkeypatch):
    monkeypatch.setattr(f1_auth, "status", _usable_status)
    client = app_module.app.server.test_client()
    with client.session_transaction() as sess:
        sess["authenticated"] = True

    resp = client.get("/dash")

    assert resp.status_code == 200


def test_logout_clears_session_and_stored_token(app_module, monkeypatch):
    cleared = []
    monkeypatch.setattr(f1_auth, "sign_out", lambda: cleared.append(True))
    client = app_module.app.server.test_client()
    with client.session_transaction() as sess:
        sess["authenticated"] = True

    resp = client.get("/auth/logout")

    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    assert cleared == [True]
    with client.session_transaction() as sess:
        assert not sess.get("authenticated")


def test_continue_with_stored_token_skips_sign_in(app_module, monkeypatch):
    def _must_not_run(username, password):
        raise AssertionError("sign_in must not be called")

    monkeypatch.setattr(f1_auth, "status", _usable_status)
    monkeypatch.setattr(f1_auth, "sign_in", _must_not_run)
    client = app_module.app.server.test_client()

    resp = client.post("/auth/login", data={"use_stored": "1", "next": "/dash"})

    assert resp.status_code == 302
    assert resp.headers["Location"] == "/dash"
    with client.session_transaction() as sess:
        assert sess["authenticated"] is True


def test_continue_with_stored_token_requires_usable_token(app_module, monkeypatch):
    monkeypatch.setattr(
        f1_auth, "status", lambda: {"has_token": True, "valid": False}
    )
    client = app_module.app.server.test_client()

    resp = client.post("/auth/login", data={"use_stored": "1", "next": "/dash"})

    assert resp.headers["Location"] == "/login"
    with client.session_transaction() as sess:
        assert not sess.get("authenticated")
        assert sess["login_error"] == "Your F1 TV session expired. Sign in again."


def test_login_layout_omits_stored_button_until_token_usable():
    layout = login.login_layout(token_ready=True, next_url="/dash")
    comps = list(_walk(layout))
    stored_forms = [
        c for c in comps if isinstance(c, html.Form) and "pw-login-stored" in c.className
    ]
    assert len(stored_forms) == 1
    hidden = {
        c.name: c.value
        for c in _walk(stored_forms[0])
        if isinstance(c, dcc.Input) and getattr(c, "name", None)
    }
    assert hidden == {"next": "/dash", "use_stored": "1"}

    no_token = list(_walk(login.login_layout(token_ready=False)))
    assert not [
        c for c in no_token if isinstance(c, html.Form) and "pw-login-stored" in c.className
    ]


def test_route_expired_token_shows_login_with_error(app_module, monkeypatch):
    monkeypatch.setattr(
        f1_auth, "status", lambda: {"has_token": True, "valid": False}
    )
    with app_module.app.server.test_request_context("/dash"):
        flask_session["authenticated"] = True
        layout = app_module._route("/dash", "")
        assert "Your F1 TV session expired. Sign in again." in _text(layout)
        assert not flask_session.get("authenticated")


def test_route_landing_always_public(app_module, monkeypatch):
    monkeypatch.setattr(
        f1_auth, "status", lambda: {"has_token": False, "valid": False}
    )
    with app_module.app.server.test_request_context("/"):
        layout = app_module._route("/", "")
        assert "Telemetry that wins corners." in _text(layout)


def test_route_shows_flash_error_once(app_module, monkeypatch):
    monkeypatch.setattr(f1_auth, "status", lambda: {"valid": False})
    with app_module.app.server.test_request_context("/login"):
        flask_session["login_error"] = "Invalid username or password."
        layout = app_module._route("/login", "")
        assert "Invalid username or password." in _text(layout)
        assert "login_error" not in flask_session


def test_route_passes_error_and_next_to_login_form(app_module, monkeypatch):
    monkeypatch.setattr(f1_auth, "status", lambda: {"valid": False})
    with app_module.app.server.test_request_context("/login"):
        layout = app_module._route("/login", "?next=%2Frace%3Ftab%3Dstints&error=expired")
        assert "Your F1 TV session expired. Sign in again." in _text(layout)
        inputs = {
            c.name: c
            for c in _walk(layout)
            if isinstance(c, dcc.Input) and getattr(c, "name", None)
        }
        assert inputs["next"].value == "/race?tab=stints"


def test_anonymous_data_callback_is_blocked(app_module, monkeypatch):
    def _must_not_run(*args, **kwargs):
        raise AssertionError("data callback must not run without auth")

    monkeypatch.setattr(app_module, "_analysis_bundle", _must_not_run)
    client = app_module.app.server.test_client()
    resp = client.post(
        "/_dash-update-component",
        json={
            "output": "telemetry-chart.figure",
            "outputs": {"id": "telemetry-chart", "property": "figure"},
            "inputs": [],
            "state": [],
            "changedPropIds": [],
        },
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login?next=%2Fdash"


def test_anonymous_route_callback_renders_login(app_module):
    client = app_module.app.server.test_client()
    resp = client.post(
        "/_dash-update-component",
        json={
            "output": "page-container.children",
            "outputs": {"id": "page-container", "property": "children"},
            "inputs": [
                {"id": "url", "property": "pathname", "value": "/login"},
                {"id": "url", "property": "search", "value": "?next=%2Fdash"},
            ],
            "state": [],
            "changedPropIds": ["url.pathname"],
        },
    )
    assert resp.status_code == 200
    assert "Sign in to F1 TV" in resp.get_data(as_text=True)


def test_login_layout_form_submits_named_fields():
    layout = login.login_layout(error="Invalid username or password.", next_url="/dash")
    comps = list(_walk(layout))
    forms = [c for c in comps if isinstance(c, html.Form)]
    assert len(forms) == 1
    assert forms[0].action == "/auth/login"
    assert forms[0].method.lower() == "post"

    inputs = {
        c.name: c
        for c in comps
        if isinstance(c, dcc.Input) and getattr(c, "name", None)
    }
    assert {"username", "password", "next"} <= set(inputs)
    assert inputs["username"].type == "email"
    assert inputs["password"].type == "password"
    assert inputs["next"].value == "/dash"
    assert "Invalid username or password." in _text(layout)

    errors = [c for c in comps if getattr(c, "className", None) == "pw-login-error"]
    assert errors and errors[0].role == "alert"
    assert not any(
        isinstance(c, dcc.Location) for c in comps
    ), "login page must not add a second dcc.Location id"
