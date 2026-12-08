import re

import pytest

from chargers_api import create_app
from chargers_api.store import MemoryStore

# UTC with milliseconds, e.g. 2026-12-08T11:17:12.071Z
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def client(store):
    return create_app(store).test_client()


def states(client):
    return {c["id"]: c["status"] for c in client.get("/api/chargers").get_json()}


def by_id(client, charger_id):
    return next(c for c in client.get("/api/chargers").get_json() if c["id"] == charger_id)


def test_three_chargers_with_default_states(client):
    assert states(client) == {
        "library": "Available",
        "engineering": "Charging",
        "residence-hall": "Available",
    }


def test_card_fields_match_frontend_contract(client):
    chargers = client.get("/api/chargers").get_json()
    assert [(c["id"], c["location"]) for c in chargers] == [
        ("library", "Library"),
        ("engineering", "Engineering"),
        ("residence-hall", "Residence Hall"),
    ]
    for c in chargers:
        assert set(c) == {"id", "location", "status", "last_update", "history"}
        assert TIMESTAMP.match(c["last_update"])
        for event in c["history"]:
            assert set(event) == {"previous_status", "new_status", "timestamp"}
            assert TIMESTAMP.match(event["timestamp"])


def test_saved_state_survives_restart(store):
    first = create_app(store).test_client()
    first.post("/api/chargers/engineering/status", json={"status": "Faulted"})
    # A new app on the same storage must not reset engineering to its default.
    second = create_app(store).test_client()
    assert states(second)["engineering"] == "Faulted"
    assert len(by_id(second, "engineering")["history"]) == 2  # one seed + one change, no second seed


def test_demo_fault_and_return_to_service(client):
    """The milestone: fault Engineering, then return it to service; both show in history."""
    resp = client.post("/api/chargers/engineering/status", json={"status": "Faulted"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "Faulted"
    assert body["last_update"] == body["history"][0]["timestamp"]
    assert (body["history"][0]["previous_status"], body["history"][0]["new_status"]) == ("Charging", "Faulted")

    client.post("/api/chargers/engineering/status", json={"status": "Available"})
    history = by_id(client, "engineering")["history"]
    assert [(h["previous_status"], h["new_status"]) for h in history] == [
        ("Faulted", "Available"),
        ("Charging", "Faulted"),
        (None, "Charging"),
    ]


def test_second_client_sees_same_state(store):
    """Two laptops: a change made through one client is visible to a fresh one."""
    laptop_a = create_app(store).test_client()
    laptop_a.post("/api/chargers/engineering/status", json={"status": "Faulted"})
    laptop_b = create_app(store).test_client()
    assert states(laptop_b)["engineering"] == "Faulted"


@pytest.mark.parametrize(
    "body",
    [None, {}, {"status": "faulted"}, {"status": "Broken"}, {"state": "Faulted"}, ["Faulted"]],
)
def test_invalid_bodies_rejected(client, body):
    resp = client.post("/api/chargers/library/status", json=body)
    assert resp.status_code == 400
    assert states(client)["library"] == "Available"


def test_unknown_charger_404(client):
    resp = client.post("/api/chargers/charger-01/status", json={"status": "Faulted"})
    assert resp.status_code == 404


def test_same_status_adds_no_history(client):
    client.post("/api/chargers/library/status", json={"status": "Available"})
    assert len(by_id(client, "library")["history"]) == 1


def test_expected_status_header_prevents_overwriting(client):
    client.post("/api/chargers/engineering/status", json={"status": "Faulted"})
    resp = client.post(
        "/api/chargers/engineering/status",
        json={"status": "Available"},
        headers={"X-Expected-Status": "Charging"},
    )
    assert resp.status_code == 409
    assert states(client)["engineering"] == "Faulted"


def test_pause_resume(client):
    assert client.get("/api/simulator").get_json() == {"paused": False}
    assert client.post("/api/simulator", json={"paused": True}).get_json() == {"paused": True}
    assert client.get("/api/simulator").get_json() == {"paused": True}
    assert client.post("/api/simulator", json={"paused": "yes"}).status_code == 400


def test_health_for_deploy_smoke_test(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"
    assert resp.get_json()["auth"] == "memory"


def test_dashboard_page_and_assets_served(client):
    page = client.get("/")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "Campus EV Charger Dashboard" in html
    assert 'id="card-template"' in html
    for asset in ("/static/dashboard.js", "/static/dashboard.css"):
        assert asset in html
        assert client.get(asset).status_code == 200
