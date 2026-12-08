# Lab 3 – Campus EV Charger backend + simulator

Code: `app/` (deployed to App Service as-is). Tests: `tests/`. Infrastructure: `infra/`.

Flask API that stores charger status events in Azure Table Storage, and an optional
backend-side simulator that toggles one charger every 10 seconds. The simulator is **off by
default** so the demo only changes when someone clicks a button.

## Chargers

| ID | Location | Starting state (only if it has no saved history) |
|---|---|---|
| `library` | Library | Available |
| `engineering` | Engineering | Charging |
| `residence-hall` | Residence Hall | Available |

Status values are exactly `Available`, `Charging`, `Faulted`.

## API

| Method & path | Body | Response |
|---|---|---|
| `GET /api/chargers` | – | list of chargers, see example below |
| `POST /api/chargers/{id}/status` | `{"status": "Faulted"}` | the updated charger (same shape as one list item); `400` bad body, `404` unknown id |
| `GET /api/simulator` | – | `{"paused": false}` |
| `POST /api/simulator` | `{"paused": true}` | `{"paused": true}` – pause / resume the simulator |
| `GET /health` | – | `{"status": "ok", "table_endpoint", "table_name", "auth"}` – the deploy workflow's smoke test |

Example `GET /api/chargers` item (history newest first, last 10 events; the seed event has
`previous_status: null`):

```json
{
  "id": "engineering",
  "location": "Engineering",
  "status": "Faulted",
  "last_update": "2026-12-08T11:17:12.071Z",
  "history": [
    {"previous_status": "Charging", "new_status": "Faulted", "timestamp": "2026-12-08T11:17:12.071Z"},
    {"previous_status": null, "new_status": "Charging", "timestamp": "2026-12-08T11:10:03.512Z"}
  ]
}
```

- Timestamps are server-generated UTC with milliseconds, e.g. `2026-12-08T11:17:12.071Z`.
- Setting a charger to the status it already has adds no history event.
- Optional header `X-Expected-Status: Charging` on the POST makes the change conditional
  (`409` if the charger is no longer in that status). The simulator uses it so it never
  overwrites a fault someone set between its read and its write.

## Storage

One Azure table, named by Terraform's `TABLE_NAME` (default `chargerevents`). Each status change
is one row (PartitionKey = charger ID, RowKey = inverted timestamp so the newest row comes
first); the newest event is the current status. The simulator's pause flag is a row in the
`_settings` partition of the same table. The app creates the table at startup if it is missing.

| Setting (set by Terraform) | Used for |
|---|---|
| `TABLE_ENDPOINT` | `https://<account>.table.core.windows.net/`, auth with the App Service managed identity (needs **Storage Table Data Contributor**) |
| `TABLE_NAME` | table name, default `chargerevents` |
| `AZURE_STORAGE_CONNECTION_STRING` | Terraform's fallback when `use_managed_identity = false`; also works with Azurite locally |
| none of these | in-memory storage – fine for local work, lost when the backend restarts |

`GET /health` shows which one is in use (`auth`: `managed-identity`, `connection-string` or `memory`).

## Layout

```
labs/lab 3/
├── app/                  deployed package (Terraform startup: gunicorn ... app:app)
│   ├── app.py            entry point: app = create_app()
│   ├── chargers_api/     Flask API + storage
│   ├── simulator/        optional simulator
│   └── requirements.txt
├── tests/                pytest (not deployed)
├── pytest.ini
├── requirements-dev.txt
└── infra/                Terraform (infrastructure teammate)
```

## Run locally

From `labs/lab 3/`:

```bash
python3 -m venv .venv
.venv/bin/pip install -r app/requirements.txt -r requirements-dev.txt

# terminal 1: backend, started the same way as on App Service
cd app && ../.venv/bin/gunicorn --bind=0.0.0.0:8000 app:app

# terminal 2 (optional): simulator, run exactly ONE, from labs/lab 3/app
SIMULATOR_ENABLED=true ../.venv/bin/python -m simulator
```

Without `SIMULATOR_ENABLED=true` the simulator logs "Simulator disabled" and exits.

Simulator options: `--api-base-url` (env `SIMULATOR_API_BASE_URL`, default
`http://localhost:8000`) and `--interval` (env `SIMULATOR_INTERVAL_SECONDS`, default `10`).

Pause / resume:

```bash
curl -X POST localhost:8000/api/simulator -H 'Content-Type: application/json' -d '{"paused":true}'
curl -X POST localhost:8000/api/simulator -H 'Content-Type: application/json' -d '{"paused":false}'
```

Tests, from `labs/lab 3/`: `.venv/bin/python -m pytest -q`

## Simulator behaviour

- Every tick it reads `GET /api/simulator` (skips the tick if paused) and `GET /api/chargers`.
- It picks the next charger in round-robin order (`library` → `engineering` → `residence-hall` → …)
  and toggles it Available ↔ Charging with `POST /api/chargers/{id}/status`.
- Faulted chargers are skipped; the tick moves on to the next charger, so exactly one charger
  changes per tick. A charger returned to service rejoins the rotation.
- If the API is unreachable, it logs the error and retries the same charger on the next tick.
- It keeps no state of its own: restarting it keeps all saved charger states.

## Deployment notes

- Terraform's startup command (`gunicorn --bind=0.0.0.0 --timeout 600 app:app`) runs the API
  only. That is what the demo wants: the simulator stays off.
- To run the simulator on App Service later, the startup command becomes
  `python -m simulator & gunicorn --bind=0.0.0.0 --timeout 600 app:app` plus the app setting
  `SIMULATOR_ENABLED=true`. Keep the plan at **1 instance**, or each instance starts its own
  simulator, and use **B1** so Always On keeps it running.
