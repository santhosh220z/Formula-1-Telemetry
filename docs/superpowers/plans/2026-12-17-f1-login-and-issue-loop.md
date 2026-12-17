# F1 Login Fix + 3-Pass Issue Loop — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: use the executing-plans workflow. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make the `/login` page actually authenticate the user's F1 TV account (and persist the token FastF1 uses), then run three review/fix passes over the app for bugs and UI mistakes.

**Architecture:** A new `core/f1_auth.py` wraps FastF1 3.9.2's `fastf1.internals.f1account` API (`login`, `token_manager`, `clear_token`). The Flask `/auth/login` POST validates the submitted email/password through that module, stores the token, sets the Flask session, and redirects. The login page becomes a real form (named inputs, error display, next-target). No credentials are stored by the app.

**Tech Stack:** Python 3.13 venv · Dash 2.17.1 · FastF1 3.9.2 · Flask · pytest.

**Spec:** `AGENTS.md` (auth gotchas) + user report "login page is not working".

## Root cause (evidence)

1. `components/login.py:104-127` — email/password `dcc.Input`s have no `name`, so the browser never submits them.
2. `app.py:102-110` — `/auth/login` ignores the submitted credentials entirely; it only runs `fastf1 auth f1tv --status`.
3. `app.py:71-89` — status parser is inverted: a valid token prints `Token Status: Expires …` (no `"valid"`/`"authenticated"`), while **no token** prints `Not authenticated` (contains `"authenticated"` → accepted). So it rejects signed-in users and accepts signed-out ones.
4. `app.py:108` — after a "successful" check it redirects to the hidden `next` value, which `_route` sets to `/login`, not the requested page.
5. `app.py:329` + `app.py:746` — duplicate `dcc.Location(id="url")` (root layout + dashboard layout).
6. `app.py:1367-1381` — `_stints` returns 4 values for 3 outputs (runtime Dash error).
7. `app.py:1286-1302` — `_corner_table` (1 output) returns 2-tuples; `no_update` leaks into `children`.
8. `app.py:813-828` — minitab callback never updates the active tab class; tab highlight stays on "Telemetry".
9. `app.py:486` — "Replay" button has no callback (dead control).
10. Dead code: `landing-url`, `login-url`, `landing-redirect`, `minitab_content`, `tab_label_for`, `attach_slider_steps`, `_MINITAB_*` lists.

## Global constraints

- `app.py` never imports `fastf1` directly — auth lives in `core/f1_auth.py`.
- Never log, store, or echo the F1 password. Token storage is FastF1's own `platformdirs` file.
- Keep `suppress_callback_exceptions=True`; tests must not hit the network.
- Keep `fastf1==3.9.2` pinned.
- Update `AGENTS.md` + `README.md` auth instructions.

## Review Focus

- Wrong F1 credentials → user sees F1's message on the login page, no crash.
- No/inactive F1 TV subscription → clear message, no session granted.
- Expired stored token while a session cookie exists → redirected back to login, not a broken dashboard.
- `next` parameter → open-redirect attempts fall back to `/dash`.
- Password autofill/paste + keyboard submit → works; error is announced (`role="alert"`).

---

### Task 1: `core/f1_auth.py` — FastF1 auth wrapper

**Files:** Create `core/f1_auth.py`, `tests/test_f1_auth.py`.

**Interfaces:**
- `status() -> dict` keys: `has_token, valid, subscribed, expires_at, subscription, product, method`.
- `sign_in(username: str, password: str) -> dict` — raises `F1AuthError` on bad credentials / inactive subscription / network failure; stores token only on success.
- `sign_out() -> None`.
- Re-export `F1AuthError`.

- [x] Write failing tests: no token, expired token, valid+active, valid+inactive, sign-in success stores, sign-in inactive raises, sign-out clears (monkeypatched `token_manager`/`_login`).
- [x] Implement module with `token_manager.get(force_renew=True, auth_func=lambda: token)` after validation.
- [x] Run `pytest tests/test_f1_auth.py -q` → pass.

### Task 2: `app.py` — real auth routes + guard

**Files:** Modify `app.py` (auth section, `_route`, `dashboard_layout`).

**Interfaces:** `core.f1_auth` consumed by `/auth/login`, `/auth/logout`, `_auth_guard`, `_route`, `_auth_hint`, `_auth_chip`.

- [x] `/auth/login` POST: read `username`, `password`, `next`; validate; `f1_auth.sign_in`; set `session["authenticated"]`; redirect `_safe_next(next)`; on `F1AuthError` store `session["login_error"]` and redirect `/login`.
- [x] `_safe_next`: only local paths; block `//`, `/\`, `/login`, `/auth/*`; default `/dash`.
- [x] `before_request`: unauthenticated → `/login?next=<path>`; authenticated but token invalid/inactive → clear session → `/login?error=expired|subscription`.
- [x] `_route`: parse `next`/`error`; show session `login_error` once (pop); pass real `next_url`; if session authenticated and token usable → dashboard.
- [x] Remove `_validate_f1tv_auth` + `subprocess` import; add `SESSION_COOKIE_HTTPONLY`, `SESSION_COOKIE_SAMESITE="Lax"`.
- [x] Tests (`tests/test_login_flow.py`): guard redirect, assets allowed, login success/failure, open redirect, expired-token redirect, logout clears + calls `sign_out`, flash message rendered, layout input names.
- [x] Run pytest → pass.

### Task 3: Login page UI

**Files:** `components/login.py`, `assets/style.css`.

- [x] Add `name="username"` / `name="password"`, `autoComplete`, autofocus; keep hidden `next`.
- [x] Title → `html.H1`; error container `role="alert"` + `aria-hidden` icon; replace CLI-only hint with token-lifetime/privacy note + terminal fallback; remove unused `theme` import and `dcc.Location`.
- [x] CSS: `-webkit-autofill` dark fix, `:focus-visible`, error contrast check.

### Task 4: Callback + UI correctness fixes

**Files:** `app.py`, `components/minitabs.py`, `components/landing.py`, `components/animated_figures.py`.

- [x] Remove duplicate `dcc.Location(id="url")` from `dashboard_layout`.
- [x] `_stints`: return 3 values in every branch; `_corner_table`: single output only.
- [x] Minitab tabs → `html.Button`; callback also outputs `minitab-*.className` (`pw-minitab is-active`).
- [x] Wire Replay via clientside callback + `dcc.Store("replay-store")` (Plotly.animate).
- [x] Remove dead code: `landing-url`, `login-url`, `landing-redirect`, `minitab_content`, `tab_label_for`, `attach_slider_steps`, `_MINITAB_SECTION_IDS`, `_MINITAB_BUTTON_IDS`; top-level `base64` import in landing.
- [x] Tests: minitab active class output; boot test stays green.

### Task 5: Auth chip + docs

- [x] `_auth_chip`: modes `ok|inactive|required|unknown`; sign-in link to `/login`, sign-out link to `/auth/logout`; `.pw-chip-link` CSS.
- [x] Render initial chip in dashboard layout; `_auth_login` sets `_AUTH_STATE["mode"]="ok"`; logout resets.
- [x] `_auth_hint` and sidebar note point to `/login` (CLI fallback retained).
- [x] Update `README.md`, `AGENTS.md`.

### Task 6: Review pass 1 (auth + callbacks)

- [x] Run full pytest + import boot.
- [x] Exercise Flask test client flows end-to-end with mocked F1 auth; fix findings.

### Task 7: Review pass 2 (UI/a11y/responsive)

- [x] Inspect every dashboard section, tab, table, download, chart config; check duplicate ids, arity, focus states, contrast, responsive CSS; fix findings.
- [x] Re-run pytest.

### Task 8: Review pass 3 (final verification)

- [x] Full pytest; `py_compile`; app import/boot; grep for leftover dead ids; verify docs match behavior.
- [x] Report: what was broken, what changed, evidence (test counts + commands), residual risks.
