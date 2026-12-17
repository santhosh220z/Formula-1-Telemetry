import pytest
from fastf1.exceptions import F1AuthError

from core import f1_auth


class FakeToken:
    def __init__(self, valid=True, claims=None):
        self._valid = valid
        self.claims = (
            claims
            if claims is not None
            else {"SubscriptionStatus": "active", "SubscribedProduct": "F1 TV Pro"}
        )
        self.expires_at = 1234567890.0

    def is_valid(self):
        return self._valid


class FakeManager:
    def __init__(self, stored=None):
        self.stored = stored
        self.get_calls = []
        self.cleared = False

    def get_stored(self):
        return self.stored

    def get(self, force_renew=False, auth_func=None):
        self.get_calls.append((force_renew, auth_func))
        if auth_func is not None:
            self.stored = auth_func()
        return self.stored

    def clear(self):
        self.cleared = True
        self.stored = None


@pytest.fixture(autouse=True)
def _fixed_method(monkeypatch):
    monkeypatch.setattr(f1_auth, "get_auth_method", lambda: "password")


def _use_manager(monkeypatch, manager):
    monkeypatch.setattr(f1_auth, "token_manager", manager)


def test_status_without_token(monkeypatch):
    _use_manager(monkeypatch, FakeManager(None))
    s = f1_auth.status()
    assert s["has_token"] is False
    assert s["valid"] is False
    assert s["expires_at"] is None


def test_status_expired_token_is_not_usable(monkeypatch):
    _use_manager(monkeypatch, FakeManager(FakeToken(valid=False)))
    s = f1_auth.status()
    assert s["has_token"] is True
    assert s["valid"] is False


def test_status_valid_active_subscription(monkeypatch):
    _use_manager(monkeypatch, FakeManager(FakeToken(valid=True)))
    s = f1_auth.status()
    assert s["valid"] is True
    assert s["subscription"] == "active"
    assert s["product"] == "F1 TV Pro"
    assert s["method"] == "password"


def test_status_inactive_claim_does_not_gate_validity(monkeypatch):
    token = FakeToken(
        valid=True,
        claims={"SubscriptionStatus": "inactive", "SubscribedProduct": ""},
    )
    _use_manager(monkeypatch, FakeManager(token))
    s = f1_auth.status()
    assert s["valid"] is True
    assert s["subscription"] == "inactive"


def test_status_missing_subscription_claim_stays_usable(monkeypatch):
    token = FakeToken(valid=True, claims={})
    _use_manager(monkeypatch, FakeManager(token))
    s = f1_auth.status()
    assert s["valid"] is True
    assert s["subscription"] == ""


def test_sign_in_stores_token_on_success(monkeypatch):
    manager = FakeManager(None)
    _use_manager(monkeypatch, manager)
    token = FakeToken(valid=True)
    monkeypatch.setattr(f1_auth, "_login", lambda user, pw: token)

    result = f1_auth.sign_in("fan@example.com", "secret")

    assert manager.stored is token
    assert manager.get_calls and manager.get_calls[0][0] is True
    assert result["valid"] is True


def test_sign_in_stores_token_even_when_status_claim_inactive(monkeypatch):
    manager = FakeManager(None)
    _use_manager(monkeypatch, manager)
    token = FakeToken(
        valid=True,
        claims={"SubscriptionStatus": "inactive", "SubscribedProduct": ""},
    )
    monkeypatch.setattr(f1_auth, "_login", lambda user, pw: token)

    result = f1_auth.sign_in("fan@example.com", "secret")

    assert manager.stored is token
    assert result["valid"] is True
    assert result["subscription"] == "inactive"


def test_sign_in_propagates_login_failure(monkeypatch):
    manager = FakeManager(None)
    _use_manager(monkeypatch, manager)

    def _fail(user, pw):
        raise F1AuthError("Invalid username or password.")

    monkeypatch.setattr(f1_auth, "_login", _fail)

    with pytest.raises(F1AuthError, match="Invalid username"):
        f1_auth.sign_in("fan@example.com", "wrong")
    assert manager.stored is None


def test_sign_out_clears_token(monkeypatch):
    manager = FakeManager(FakeToken())
    _use_manager(monkeypatch, manager)
    f1_auth.sign_out()
    assert manager.cleared is True
    assert manager.stored is None
