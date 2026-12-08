"""Campus EV Charger API (Flask).

Routes (the agreed contract):
  GET  /                                -> the dashboard page (templates/index.html)
  GET  /api/chargers                    -> list of chargers with status and recent history
  POST /api/chargers/<id>/status        -> {"status": "Available" | "Charging" | "Faulted"}
  GET  /api/simulator                   -> {"paused": bool}
  POST /api/simulator                   -> {"paused": bool}   (pause / resume the simulator)
  GET  /health                          -> {"status": "ok", ...}   (deploy smoke test)
"""

import logging
import os
import threading

from flask import Flask, jsonify, render_template, request

from .chargers import CHARGERS, STATUSES
from .store import storage_mode, store_from_env, utc_now

HISTORY_LIMIT = int(os.environ.get("HISTORY_LIMIT", "10"))
PAUSED_SETTING = "simulator_paused"

# Optional header for a conditional update: the change is applied only if the charger is
# still in this status (409 otherwise). The simulator uses it so it can never overwrite a
# fault that someone set between its read and its write. The body stays as agreed.
EXPECTED_STATUS_HEADER = "X-Expected-Status"

# The dashboard lives beside this package in the deployed folder (labs/lab 3/app/):
# app/templates/index.html and app/static/dashboard.{js,css}.
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def create_app(store=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = Flask(
        __name__,
        template_folder=os.path.join(APP_DIR, "templates"),
        static_folder=os.path.join(APP_DIR, "static"),
    )
    store = store or store_from_env()
    write_lock = threading.Lock()

    # Initial events only for chargers with no history, so restarts keep saved states.
    for charger_id, info in CHARGERS.items():
        if not store.latest_events(charger_id, 1):
            store.add_event(charger_id, None, info["status"], utc_now(), seed=True)

    def charger_view(charger_id):
        events = store.latest_events(charger_id, HISTORY_LIMIT)
        latest = events[0] if events else None
        return {
            "id": charger_id,
            "location": CHARGERS[charger_id]["location"],
            "status": latest["new_status"] if latest else None,
            "last_update": latest["timestamp"] if latest else None,
            "history": [
                {
                    "previous_status": e["previous_status"],
                    "new_status": e["new_status"],
                    "timestamp": e["timestamp"],
                }
                for e in events
            ],
        }

    def error(message, code):
        return jsonify({"error": message}), code

    @app.get("/api/chargers")
    def list_chargers():
        return jsonify([charger_view(cid) for cid in CHARGERS])

    @app.post("/api/chargers/<charger_id>/status")
    def set_status(charger_id):
        if charger_id not in CHARGERS:
            return error(f"Unknown charger '{charger_id}'", 404)
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or "status" not in body:
            return error('Body must be JSON like {"status": "Available"}', 400)
        new_status = body["status"]
        if new_status not in STATUSES:
            return error(f"status must be one of {', '.join(STATUSES)}", 400)

        expected = request.headers.get(EXPECTED_STATUS_HEADER)
        with write_lock:
            latest = store.latest_events(charger_id, 1)
            current = latest[0]["new_status"] if latest else None
            if expected is not None and expected != current:
                return error(f"{charger_id} is {current}, not {expected}", 409)
            if new_status != current:
                store.add_event(charger_id, current, new_status, utc_now())
                app.logger.info("%s: %s -> %s", charger_id, current, new_status)
        return jsonify(charger_view(charger_id))

    @app.get("/api/simulator")
    def get_simulator():
        return jsonify({"paused": bool(store.get_setting(PAUSED_SETTING, False))})

    @app.post("/api/simulator")
    def set_simulator():
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or not isinstance(body.get("paused"), bool):
            return error('Body must be JSON like {"paused": true}', 400)
        store.set_setting(PAUSED_SETTING, body["paused"])
        app.logger.info("Simulator %s", "paused" if body["paused"] else "resumed")
        return jsonify({"paused": body["paused"]})

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/health")
    def health():
        # Used by the deploy workflow's smoke test. Shows which storage settings arrived
        # from Terraform (no secrets).
        return jsonify(
            status="ok",
            table_endpoint=os.environ.get("TABLE_ENDPOINT"),
            table_name=os.environ.get("TABLE_NAME"),
            auth=storage_mode(),
        )

    return app
