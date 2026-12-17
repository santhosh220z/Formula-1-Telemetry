# AGENTS.md — Pit Wall Telemetry

## Project state (read first)

- **Greenfield rebuild from a written spec.** The working tree starts intentionally empty. The previous implementation was deleted and is recoverable only via `git show 4a944d9` (old stack: PyTorch LSTM tire predictor, `train*.py`, `utils/`, `dashboard/`).
- Do **NOT** restore old files — the ML-training design is superseded. This rebuild is a pure telemetry analytics dashboard with no training pipeline. Old code is reference-only for FastF1 usage patterns; where it conflicts with the spec below, the spec wins.
- Since the tree is empty, this file's "Product contract" section is the specification of record until code exists.

## Product contract

"Pit Wall Telemetry": F1 dashboard where the user selects season (2020–present), GP, session (Q, R, Sprint, Sprint Qualifying/Shootout, FP1–FP3) and two drivers (same driver twice compares two laps), then gets:

1. **Synced 5-trace telemetry comparison** — Speed, Delta Time, Throttle, Brake, Gear. Plotly `make_subplots`, shared x-axis (distance), linked zoom/pan, unified crosshair.
2. **Track map** — 2D circuit outline from GPS data with corner apex markers (T1, T2 …) and a mini-sector advantage heat map (each segment colored by the faster driver).
3. **Corner-by-corner analysis** — per corner: minimum corner speed (V_min), braking onset point, throttle pick-up distance, corner delta between the two drivers.
4. **Stint-level tire degradation** — lap-time evolution modeling per stint, with compound normalization.

## Stack

- Python 3.10+ · Dash · FastF1 · NumPy/Pandas/SciPy (SciPy for `interp1d` distance-grid resampling and numerical gradients) · Plotly **graph objects only** for all charts (no matplotlib).
- Persistence: FastF1 disk cache in `.fastf1_cache/` + module-level dict caches in `app.py`: `_SESSION_CACHE` for loaded fastf1 Session objects (not picklable — never put them in `dcc.Store`), `_ANALYSIS_CACHE` keyed on (year, event, session, drivers, laps) so follow-slider moves re-render figures without rebuilding telemetry, `_STINT_CACHE` for tire data.

## Target structure

```
core/                     # pure Python: fastf1 + numpy/pandas/scipy; NO dash/streamlit imports
  session_manager.py      # session loading, caching, event/session metadata
  telemetry_resampler.py  # distance-based resampling; aligns both drivers on a common grid; delta-time math
  corner_analyzer.py      # corner metrics, corner-aligned advantage sectors
  tire_model.py           # stint degradation (slope, R2) & compound normalization
  summary.py              # per-lap verdict metrics (lap times, top speed, delta)
components/               # Plotly figure builders + theme: take core outputs, return display objects
  theme.py                # single source of chart/UI color tokens, contrast helpers, compound colors
  telemetry_plots.py      # synced 5-row chart, corner guides, delta shading
  track_map.py            # circuit outline, advantage sectors, corner focus zoom
  stint_plots.py          # stint lap-time evolution + fits
  tables.py               # corner breakdown & stint frames for st.dataframe
tests/                    # pytest: core modules, components, theme, AppTest boot
app.py                    # Dash wiring only (layout, callbacks, dcc/html, module caches)
assets/style.css          # Dash auto-serves and auto-links /assets/*; single CSS source
drivers images/<year>/<DRIVER FULL NAME>.png  # portraits; resolved by core.session_manager.driver_image_path
```

- Data flow: `app.py` → `core.session_manager` → `core.telemetry_resampler` (both drivers) → `core.corner_analyzer` / `core.tire_model` → `components.*` → figures rendered in `app.py`.
- Imports are plain top-level (`from core.telemetry_resampler import ...`) — `python app.py` runs from repo root, so no `sys.path` hacks (the old dashboard needed them; this layout does not).
- Keep all math/analysis in `core/`, all plotting in `components/`; never call `fastf1` from `app.py` or `components/` directly.

## Commands (dev box: Windows / PowerShell)

```powershell
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python app.py
venv\Scripts\python -m pytest -q
```

- Dash dev server on http://localhost:8050 (`debug=True` auto-reloads on file changes).
- Tests live in `tests/` (pytest, no config file). They cover `core/`, `components/`, theme contrast helpers, and a Dash app-construction test of `app.py` with the schedule APIs monkeypatched (no network).
- `py_compile` misses import-time errors. The app-construction test in `tests/test_app_boot.py` exists for this; keep it green after touching imports.
- If FastF1 acts oddly after code changes, clear the cache (`Remove-Item -Recurse -Force .fastf1_cache`) before assuming a code bug.
- `.gitignore` covers `.fastf1_cache/`, `venv/`, `__pycache__/`, `graphify-out/`.

## FastF1 gotchas

- Every new (year, GP, session) triple downloads from the F1 API on first load: slow (tens of seconds) and requires internet. Subsequent loads come from disk cache.
- **F1 gates the livetiming archive behind an authenticated F1 TV account** (since ~15 Oct 2026, Fast-F1 issue #978). We pin `fastf1==3.9.2`; its stable auth flow replaced the pre-release login that broke with 400s on the F1 identity provider. Users sign in at `/login`; the form posts to `/auth/login` and `core/f1_auth.py` wraps FastF1's `f1account` API (`login` + `token_manager`) to store the token server-side and set the Flask session (needs an F1 TV Access/Pro/Premium subscription; token lives ~4 days). Headless fallback: `venv\Scripts\python -m fastf1 auth f1tv --authenticate` (or `--method browser` with the FastF1 Companion addon from `f1login.fastf1.dev` if the password flow hits bot mitigation); `--status` lists token state. Do **not** gate sign-in on the subscription token's `SubscriptionStatus` claim: it can read `inactive` for tokens FastF1 and the data archive accept (FastF1 only checks expiry and raises `F1AuthError` itself when the access token carries no subscription token), so gate on token validity only. Without a token, loads finish but `laps`/`get_car_data()` raise `DataNotLoadedError`; results-only data is still free (Jolpica/Ergast). `app.py` surfaces this with `_auth_hint`, `_auth_chip`, and the `_auth_guard` before_request redirect; `core/f1_auth.py` holds all `fastf1` auth access, and tests mock it (never hit the network or store real credentials in `dcc.Store`).
- Call `fastf1.Cache.enable_cache(...)` (pointing at `.fastf1_cache`) before any `session.load()`.
- **Never hardcode a GP-name map** (the old code shipped one and it was brittle/stale). Build dropdowns from `fastf1.get_event_schedule(year)` and resolve with `fastf1.get_session(year, event, code)`.
- Session codes: `'Q'`, `'R'`, `'S'` (Sprint), `'SQ'` (Sprint Qualifying), `'SS'` (Sprint Shootout), `'FP1'`…`'FP3'`. The sidebar list comes from the event schedule (`session_manager.available_sessions`), so sprint sessions only appear on sprint weekends.
- In fastf1 3.9.0a0, `Session.laps` has `Team` but not `FullName`/`TeamName`; use `Session.results` (keyed by `Abbreviation`) for driver names and teams.
- Apex markers: `session.get_circuit_info().corners` — X/Y are in the telemetry coordinate frame, so the map outline and markers align directly; `circuit_info.rotation` is only for cosmetic map orientation.
- Pin dependencies with `==` in `requirements.txt` — fastf1's API changes between minor versions (e.g. plotting/color helpers changed in 3.4+).

## Dash gotchas

- `app.py` is a single Dash app; static CSS lives in `assets/` (Dash auto-serves and auto-links `/assets/style.css` — do not also link it by hand in `index_string`).
- Callbacks only get the inputs they need. Follow-slider moves must hit `_ANALYSIS_CACHE` and only rebuild Plotly figures; never load a FastF1 session in a hot callback without `_cached_session`.
- fastf1 Session objects are not JSON-serializable: keep them in module-level dicts, never in `dcc.Store`/`State`.
- `dcc.Download` payloads must be JSON-safe — pass `content=frame.to_csv(...)` (string), not raw bytes.
- Dynamically created components (`driver-a`, `lap-a`, …) rely on `suppress_callback_exceptions=True`; callbacks targeting them only fire once they exist in the layout.

## Conventions

- This file is the onboarding source of truth. Update it when structure, commands, or cache behavior change; keep it compact.

## Skills (installed agent skills — load via the `skill` tool)

Code (any task):
- `antislop` + `ponytail` — before writing or reviewing any code.
- `test-driven-development` — before implementing any `core/` module.
- `systematic-debugging` — before fixing any bug or odd telemetry result.
- `verification-before-completion` — before claiming a feature works/done.
- `writing-plans` — before a multi-step build sprint off the spec above.

UI/UX (`app.py`, `components/`):
- `hallmark` — lead the one-time greenfield design pass for the pit-wall look; `antislop-ui` is the ongoing filter afterward.
- `ui-ux-pro-max` — searchable reference (palettes, type, chart guidance) when styling.
- `antislop-human` — contrast/accessibility pass on the dark theme.
- `web-design-guidelines` — final UI review pass.
