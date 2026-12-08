"""Simulator tests against the real API over real HTTP (a local server on a free port)."""

import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from chargers_api import create_app
from chargers_api.store import MemoryStore
from simulator import CHARGER_ORDER, HttpApi, Simulator

APP_DIR = Path(__file__).resolve().parent.parent / "app"


@pytest.fixture
def server():
    srv = make_server("127.0.0.1", 0, create_app(MemoryStore()))
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def fault(api, charger_id, status="Faulted"):
    api._request("POST", f"/api/chargers/{charger_id}/status", body={"status": status})


def test_ids():
    assert CHARGER_ORDER == ["library", "engineering", "residence-hall"]


def test_one_change_per_tick_round_robin(server):
    api = HttpApi(server)
    sim = Simulator(api, interval=0)
    changed = []
    for _ in range(6):
        before = api.charger_states()
        result = sim.tick()
        after = api.charger_states()
        diff = [cid for cid in before if before[cid] != after[cid]]
        assert len(diff) == 1, f"expected exactly one change, got {diff}"
        assert result[0] == diff[0]
        changed.append(diff[0])
    assert changed == CHARGER_ORDER * 2


def test_faulted_charger_stays_faulted(server):
    api = HttpApi(server)
    fault(api, "engineering")
    sim = Simulator(api, interval=0)
    changed = [sim.tick()[0] for _ in range(4)]
    assert changed == ["library", "residence-hall"] * 2
    assert api.charger_states()["engineering"] == "Faulted"


def test_returned_to_service_rejoins_rotation(server):
    api = HttpApi(server)
    fault(api, "engineering")
    sim = Simulator(api, interval=0)
    assert sim.tick()[0] == "library"
    assert sim.tick()[0] == "residence-hall"  # engineering skipped while Faulted
    fault(api, "engineering", "Available")
    assert sim.tick()[0] == "library"
    assert sim.tick() == ("engineering", "Available", "Charging")  # back in rotation


def test_paused_makes_no_changes(server):
    api = HttpApi(server)
    api._request("POST", "/api/simulator", body={"paused": True})
    before = api.charger_states()
    sim = Simulator(api, interval=0)
    assert sim.tick() is None
    assert api.charger_states() == before
    api._request("POST", "/api/simulator", body={"paused": False})
    assert sim.tick() is not None


def test_restart_keeps_states(server):
    api = HttpApi(server)
    Simulator(api, interval=0).tick()  # library -> Charging
    states = api.charger_states()
    Simulator(api, interval=0)  # a fresh simulator reads saved states, never resets them
    assert api.charger_states() == states
    assert states["library"] == "Charging"


def test_api_down_logs_and_retries(caplog):
    sim = Simulator(HttpApi("http://127.0.0.1:9", timeout=1), interval=0)
    assert sim.tick() is None
    assert sim.next_index == 0  # same charger is tried again next tick
    assert "retrying next tick" in caplog.text


def run_main(env_value, server_url):
    env = {k: v for k, v in os.environ.items() if k != "SIMULATOR_ENABLED"}
    if env_value is not None:
        env["SIMULATOR_ENABLED"] = env_value
    return subprocess.run(
        [sys.executable, "-m", "simulator", "--api-base-url", server_url, "--interval", "0.2"],
        cwd=APP_DIR, env=env, capture_output=True, text=True, timeout=1.5,
    )


@pytest.mark.parametrize("value", [None, "", "false", "0"])
def test_off_by_default(server, value):
    api = HttpApi(server)
    before = api.charger_states()
    result = run_main(value, server)  # exits on its own; a running simulator would time out
    assert result.returncode == 0
    assert "Simulator disabled" in result.stderr
    assert api.charger_states() == before


def test_runs_when_enabled(server):
    api = HttpApi(server)
    with pytest.raises(subprocess.TimeoutExpired):
        run_main("true", server)  # keeps running until killed
    assert api.charger_states()["library"] == "Charging"  # at least the first tick happened
