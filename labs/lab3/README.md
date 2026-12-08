# Lab 3 – Campus EV Charger backend + simulator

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
| `GET /healthz` | – | `ok` |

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

Each status change is one row in the `ChargerEvents` table (PartitionKey = charger ID,
RowKey = inverted timestamp so the newest row comes first). The newest event is the current
status. The pause flag lives in the `SimulatorSettings` table.

| Setting | Used for |
|---|---|
| `AZURE_TABLES_ENDPOINT` | `https://<account>.table.core.windows.net`, auth with the App Service managed identity |
| `AZURE_STORAGE_CONNECTION_STRING` | alternative for local testing (e.g. Azurite) |
| neither | in-memory storage – fine for local work, lost when the backend restarts |

## Run locally

From `labs/lab3/`:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt

# terminal 1: backend
.venv/bin/flask --app app run --port 8000

# terminal 2 (optional): simulator, run exactly ONE
SIMULATOR_ENABLED=true .venv/bin/python -m simulator
```

Without `SIMULATOR_ENABLED=true` the simulator logs "Simulator disabled" and exits.

Simulator options: `--api-base-url` (env `SIMULATOR_API_BASE_URL`, default
`http://localhost:8000`) and `--interval` (env `SIMULATOR_INTERVAL_SECONDS`, default `10`).

Pause / resume during a demo:

```bash
curl -X POST localhost:8000/api/simulator -H 'Content-Type: application/json' -d '{"paused":true}'
curl -X POST localhost:8000/api/simulator -H 'Content-Type: application/json' -d '{"paused":false}'
```

Tests: `.venv/bin/python -m pytest -q`

## Simulator behaviour

- Every tick it reads `GET /api/simulator` (skips the tick if paused) and `GET /api/chargers`.
- It picks the next charger in round-robin order (`library` → `engineering` → `residence-hall` → …)
  and toggles it Available ↔ Charging with `POST /api/chargers/{id}/status`.
- Faulted chargers are skipped; the tick moves on to the next charger, so exactly one charger
  changes per tick. A charger returned to service rejoins the rotation.
- If the API is unreachable, it logs the error and retries the same charger on the next tick.
- It keeps no state of its own: restarting it keeps all saved charger states.

## Deployment notes (for the infrastructure teammate)

- **Startup command** (App Service, Python, one container runs both):
  `python -m simulator & gunicorn --bind=0.0.0.0:8000 "app:create_app()"`.
  The simulator exits right away unless the app setting `SIMULATOR_ENABLED=true` is set,
  so leave that setting out for the demo.
- **Exactly one simulator:** keep the App Service plan at **1 instance** (no autoscale).
  Every extra instance would start another simulator.
- **Always On** must be enabled, or the app (and simulator) sleeps when idle. Free (F1) has
  no Always On; **B1** does.
- **Managed identity:** give the App Service's system-assigned identity
  **Storage Table Data Contributor** on the storage account, and set `AZURE_TABLES_ENDPOINT`.
