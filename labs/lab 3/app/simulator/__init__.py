"""Backend-side EV charger simulator.

One shared process toggles one charger per tick, in round-robin order, through the API:
Available <-> Charging. Faulted chargers are skipped until someone returns them to service.
"""

import json
import logging
import threading
import time
import urllib.error
import urllib.request

from chargers_api.chargers import AVAILABLE, CHARGERS, CHARGING

log = logging.getLogger("simulator")

TOGGLE = {AVAILABLE: CHARGING, CHARGING: AVAILABLE}
CHARGER_ORDER = list(CHARGERS)  # library, engineering, residence-hall


class ApiError(Exception):
    pass


class HttpApi:
    def __init__(self, base_url, timeout=5):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request(self, method, path, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base_url + path, data=data, method=method)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.status, json.loads(resp.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, None
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            raise ApiError(f"{method} {path} failed: {e}") from e

    def is_paused(self):
        status, body = self._request("GET", "/api/simulator")
        if status == 404:
            return None  # backend has no pause/resume state
        if status != 200:
            raise ApiError(f"GET /api/simulator returned {status}")
        return bool(body["paused"])

    def charger_states(self):
        status, body = self._request("GET", "/api/chargers")
        if status != 200:
            raise ApiError(f"GET /api/chargers returned {status}")
        return {c["id"]: c["status"] for c in body}

    def set_status(self, charger_id, new_status, expected_status):
        status, _ = self._request(
            "POST",
            f"/api/chargers/{charger_id}/status",
            body={"status": new_status},
            headers={"X-Expected-Status": expected_status},
        )
        return status


class Simulator:
    def __init__(self, api, interval=10.0, order=CHARGER_ORDER):
        self.api = api
        self.interval = interval
        self.order = list(order)
        self.next_index = 0
        self._warned_no_pause = False
        self._stop = threading.Event()

    def tick(self):
        """Run one tick. Returns (charger_id, old, new) if a charger changed, else None."""
        try:
            paused = self.api.is_paused()
            if paused is None and not self._warned_no_pause:
                log.warning("Backend exposes no GET /api/simulator; running without pause support")
                self._warned_no_pause = True
            if paused:
                log.info("Paused by backend; no change this tick")
                return None

            states = self.api.charger_states()
            for offset in range(len(self.order)):
                index = (self.next_index + offset) % len(self.order)
                charger_id = self.order[index]
                current = states.get(charger_id)
                if current not in TOGGLE:
                    continue  # Faulted (or missing): leave it alone
                new = TOGGLE[current]
                result = self.api.set_status(charger_id, new, expected_status=current)
                if result == 200:
                    self.next_index = (index + 1) % len(self.order)
                    log.info("%s: %s -> %s", charger_id, current, new)
                    return charger_id, current, new
                if result == 409:
                    # Someone changed it (e.g. faulted it) after our read: their change wins.
                    self.next_index = (index + 1) % len(self.order)
                    log.info("%s changed since it was read; skipped this tick", charger_id)
                else:
                    log.error("POST status for %s returned %s; retrying next tick", charger_id, result)
                return None
            log.info("No Available/Charging chargers to toggle")
            return None
        except (ApiError, KeyError, TypeError, ValueError) as e:
            log.error("API unavailable (%s); retrying next tick", e)
            return None

    def run(self):
        log.info("Simulating %s every %ss against %s", ", ".join(self.order), self.interval,
                 getattr(self.api, "base_url", "API"))
        next_tick = time.monotonic()
        while not self._stop.is_set():
            self.tick()
            next_tick += self.interval
            self._stop.wait(max(0.0, next_tick - time.monotonic()))

    def stop(self):
        self._stop.set()
