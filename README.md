# Pit Wall Telemetry

F1 telemetry analytics dashboard: select a season (2020–present), Grand Prix, and session (Q, R, Sprint, Sprint Qualifying/Shootout, FP1–FP3), then compare two drivers (or two laps of one driver) point-by-point.

## Run

```powershell
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python app.py
```

Dash dev server on http://localhost:8050.

## F1 account authentication (required)

F1 has gated all timing and telemetry data behind an authenticated F1 TV account (effective mid-October 2026; results data only stayed free). Start the app and sign in at http://localhost:8050/login with your F1 TV email and password.

An active F1 TV Access, Pro or Premium subscription is required. The app stores the FastF1 token server-side and never keeps your password; the token lives about four days, then sign in again. Anonymous visits to the console redirect to `/login`. If the website's password sign-in hits bot mitigation, authenticate from a terminal with the headless fallback (same stored token), then reload `/login` and click "Continue with saved F1 TV token":

```powershell
venv\Scripts\python -m fastf1 auth f1tv --authenticate
```

Check token state with `venv\Scripts\python -m fastf1 auth f1tv --status`.

## Features

1. Synced 5-trace telemetry comparison (Speed, Delta Time, Throttle, Brake, Gear) with corner guides, sign-shaded delta, and a follow-along lap-position crosshair.
2. Track map with corner apex markers, racing-line direction arrow, corner-aligned advantage sectors, and a lap-position marker with heading arrow that tracks the telemetry crosshair.
3. Corner-by-corner analysis (V_min, braking onset, throttle pick-up, corner delta) as a table with CSV export.
4. Stint-level tire degradation: per-stint linear fits with R², compound colors, and compound-normalized offsets.

Data via [FastF1](https://docs.fastf1.dev). The landing page and login page are public; everything else requires a signed-in session. If the stored token expires, the app returns to `/login` with an explanation, and telemetry panels also show an error pointing to `/login`. First load of a session downloads from the F1 API (needs internet); after that it's served from `.fastf1_cache/`.

## Tests

```powershell
venv\Scripts\python -m pytest -q
```
