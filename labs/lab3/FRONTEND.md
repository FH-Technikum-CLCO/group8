# Lab 3 – Campus EV Charger Dashboard: frontend + demo

One HTML page, one JavaScript file, one CSS file. Flask serves all three; the browser
talks only to our own API (`/api/...`), so there is no extra frontend server, no build
step and no JavaScript framework.

| File | What it does |
|---|---|
| `app/templates/index.html` | The page: header with Refresh button, error banner, empty card grid, and a `<template>` for one charger card |
| `app/static/dashboard.js` | Loads the chargers from the API, draws the cards, handles the status buttons |
| `app/static/dashboard.css` | Layout and status colours (green Available, blue Charging, red Faulted) |
| `dev/demo_test.py` | Playwright test that runs the demo script with two browser sessions |
| `dev/requirements.txt` | Playwright, only for that test (never installed on App Service) |

## API contract (agreed with backend)

`GET /api/chargers` → plain JSON array, one item per charger:

```json
{
  "id": "engineering",
  "location": "Engineering",
  "status": "Faulted",
  "last_update": "2026-12-08T11:23:07.040Z",
  "history": [
    {"previous_status": "Charging", "new_status": "Faulted", "timestamp": "2026-12-08T11:23:07.040Z"},
    {"previous_status": null, "new_status": "Charging", "timestamp": "2026-12-08T11:10:03.512Z"}
  ]
}
```

- IDs: `library`, `engineering`, `residence-hall`. Status values exactly `Available`, `Charging`, `Faulted`.
- `history` is newest first, at most 10; the initial event has `previous_status: null`.
- Timestamps are server-generated UTC with milliseconds.

`POST /api/chargers/{id}/status` with body `{"status": "Faulted"}` → the updated charger.
Errors: `400` bad body/status, `404` unknown id, always as `{"error": "message"}`.

## How the page works

1. On load, and when Refresh is pressed, `dashboard.js` calls `GET /api/chargers` and
   redraws every card from the answer.
2. Each card shows location, a status badge, "Last update", the buttons allowed for that
   status, and the 5 newest history entries (`Charging → Faulted` + local time;
   the initial event reads "Started as Charging").
3. A button sends `POST /api/chargers/{id}/status`. After it succeeds, the page reloads
   **all** cards from the API instead of changing the card itself.

| Status | Buttons |
|---|---|
| Available | Start charging, Simulate fault |
| Charging | End charging, Simulate fault |
| Faulted | Return to service |

### Design decisions (and why)

- **The server is the only source of truth.** The page never edits a card locally after a
  click; it reloads from the API. So what Laptop A shows is exactly what is stored in Table
  Storage, and Laptop B sees the same after Refresh.
- **`cache: "no-store"`** on the GET, so a browser or proxy never shows an old status.
- **Only one reload at a time.** If a reload is requested while one is running (e.g.
  Refresh pressed and then a button), exactly one more reload runs afterwards, because the
  running one may have read the data before the change.
- **Buttons are disabled while their request runs**, so a double click sends one change.
  If something fails, they are enabled again and the red banner says what went wrong
  (server unreachable, or the API's `{"error": ...}` text).
- **Security: API data is written with `textContent`, never `innerHTML`.** A location or
  status containing HTML would be shown as text, not executed (no XSS). The page loads
  no third-party scripts, fonts or CDNs, and contains no keys or secrets: the browser only
  calls our own API, and only the backend (via managed identity) can reach Table Storage.
- **UTC handling.** The API sends UTC (`...Z`); the browser converts it to the viewer's
  local time. A timestamp without a zone is treated as UTC, not local time.
- **No automatic polling.** The demo shows that Laptop B gets the change *by refreshing*;
  the simulator is off, so nothing changes unless someone clicks.

## Run locally with the real backend

From `labs/lab3/` (with the backend from `lab3-backend-simulator` merged or checked out):

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\flask --app "app:create_app()" run --port 8000
```

Open http://127.0.0.1:8000 in two browser windows. Without Azure settings the backend uses
in-memory storage, so restarting it resets the chargers to their starting states.

> **Needs the `/` route in the backend** (`app/__init__.py`, owned by the backend):
> ```python
> from flask import Flask, jsonify, render_template, request
>
> @app.get("/")
> def index():
>     return render_template("index.html")
> ```
> Until that is merged, `/api/chargers` works but `/` returns 404.

## Demo test (two laptops, automated)

```powershell
.\.venv\Scripts\pip install -r dev\requirements.txt
.\.venv\Scripts\python -m playwright install chromium
.\.venv\Scripts\python dev\demo_test.py              # local app on port 8000
.\.venv\Scripts\python dev\demo_test.py --headed     # watch both browser windows
.\.venv\Scripts\python dev\demo_test.py --url https://<app>.azurewebsites.net
```

It first sets the starting states through the API (a no-op on a fresh backend; use
`--no-reset` to skip it), then checks every step below and prints `All demo checks passed.`

## Demo script (max 5 minutes)

Simulator stays **off**. Two laptops open the public dashboard URL.

1. Both laptops: Library = Available, Engineering = Charging, Residence Hall = Available.
2. Laptop A clicks **Simulate fault** on Engineering → card turns red, Faulted;
   history shows `Charging → Faulted` with a timestamp.
3. Laptop B still shows Charging → clicks **Refresh** → sees the same fault.
   *Say:* the state is not in the browser, it is stored as an event in Azure Table Storage.
4. Laptop A clicks **Return to service** → Engineering = Available; history shows
   `Faulted → Available` and `Charging → Faulted`.

How the services connect (one sentence each):
- The browser loads the page and calls `/api/chargers` on **Azure App Service** (Flask).
- Flask writes each status change as one event row in **Azure Table Storage**, using the
  App Service's **managed identity** (role Storage Table Data Contributor), so there is no
  storage key anywhere in the code.
- **Terraform** (remote state in Azure Blob Storage) creates all of it, and **GitHub
  Actions** deploys it.

**Before the live demo:** the demo (and the test) ends with Engineering = Available, but
the demo must start with Charging. Set it back once:

```powershell
Invoke-RestMethod -Method Post -Uri https://<app>.azurewebsites.net/api/chargers/engineering/status `
  -ContentType application/json -Body '{"status": "Charging"}'
```

The history then also contains the rehearsal's events; that is expected (every change is
stored), and the newest entries are the ones from the live demo.
