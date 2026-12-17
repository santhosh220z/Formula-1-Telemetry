"""F1 TV authentication through FastF1's f1account API.

Signs in with the credentials submitted on the login page, stores the
resulting token where FastF1's data requests expect it, and reports the
stored token's usability without touching the network. Credentials are
handed to FastF1 only; this module never stores or logs the password.

FastF1 treats any non-expired stored subscription token as usable and lets
the F1 API decide entitlement. The token's ``SubscriptionStatus`` claim is
informational only: it can read ``inactive`` for tokens FastF1 accepts, so
it must never gate sign-in.
"""

from __future__ import annotations

from fastf1.exceptions import F1AuthError
from fastf1.internals.f1account import (
    get_auth_method,
    token_manager,
)
from fastf1.internals.f1account.login import login as _login
from fastf1.internals.f1account.browser import login_browser as _login_browser

__all__ = ["F1AuthError", "sign_in", "sign_out", "status", "login_browser"]


def status() -> dict:
    """Return the stored F1 TV token's usability without network access."""
    method = get_auth_method()
    token = token_manager.get_stored()
    if token is None:
        return {
            "has_token": False,
            "valid": False,
            "expires_at": None,
            "subscription": "",
            "product": "",
            "method": method,
        }
    try:
        valid = bool(token.is_valid())
    except Exception:
        valid = False
    try:
        claims = token.claims or {}
        subscription = str(claims.get("SubscriptionStatus") or "").strip()
        product = str(claims.get("SubscribedProduct") or "").strip()
    except Exception:
        subscription, product = "", ""
    return {
        "has_token": True,
        "valid": valid,
        "expires_at": getattr(token, "expires_at", None),
        "subscription": subscription,
        "product": product,
        "method": method,
    }


def sign_in(username: str, password: str) -> dict:
    """Sign in to F1 TV and persist the token. Raises F1AuthError on failure."""
    token = _login(username, password)
    token_manager.get(force_renew=True, auth_func=lambda: token)
    return status()


def sign_out() -> None:
    """Forget the stored F1 TV token."""
    token_manager.clear()


def login_browser() -> dict:
    """Sign in through the browser (OAuth) and persist the token.

    Opens a local server and prints a URL to open in your browser.
    Intended for CLI use: ``venv\\Scripts\\python -m fastf1 auth f1tv --authenticate``.
    Raises F1AuthError on failure.
    """
    token = _login_browser()
    token_manager.get(force_renew=True, auth_func=lambda: token)
    return status()
