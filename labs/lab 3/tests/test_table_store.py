"""TableStore logic against a fake that behaves like Azure Table Storage:
entities sorted by (PartitionKey, RowKey) and duplicate keys rejected.
This checks our key design (newest first, seed written once), not the Azure SDK itself."""

from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError

from chargers_api import create_app
from chargers_api.store import TableStore


class FakeTable:
    def __init__(self):
        self.rows = {}

    def create_entity(self, entity):
        key = (entity["PartitionKey"], entity["RowKey"])
        if key in self.rows:
            raise ResourceExistsError("exists")
        self.rows[key] = dict(entity)

    def upsert_entity(self, entity):
        self.rows[(entity["PartitionKey"], entity["RowKey"])] = dict(entity)

    def get_entity(self, pk, rk):
        try:
            return self.rows[(pk, rk)]
        except KeyError:
            raise ResourceNotFoundError("missing")

    def query_entities(self, query, parameters, results_per_page=None):
        assert query == "PartitionKey eq @pk"
        return [self.rows[k] for k in sorted(self.rows) if k[0] == parameters["pk"]]


class FakeService:
    def __init__(self):
        self.tables = {}

    def create_table_if_not_exists(self, name):
        return self.tables.setdefault(name, FakeTable())


def make_client(service):
    return create_app(TableStore(service)).test_client()


def test_seed_newest_first_and_restart():
    service = FakeService()
    client = make_client(service)
    for status in ("Faulted", "Available", "Charging"):
        assert client.post("/api/chargers/engineering/status", json={"status": status}).status_code == 200

    charger = client.get("/api/chargers").get_json()[1]
    assert charger["status"] == "Charging"
    assert [(h["previous_status"], h["new_status"]) for h in charger["history"]] == [
        ("Available", "Charging"),
        ("Faulted", "Available"),
        ("Charging", "Faulted"),
        (None, "Charging"),  # seed event sorts last (oldest)
    ]

    # Restart on the same tables: no second seed, state kept.
    restarted = make_client(service)
    charger = restarted.get("/api/chargers").get_json()[1]
    assert charger["status"] == "Charging"
    assert len(charger["history"]) == 4
    assert len(service.tables["chargerevents"].rows) == 4 + 2  # 4 for engineering, 1 seed each for the other 2


def test_pause_setting_persists():
    service = FakeService()
    make_client(service).post("/api/simulator", json={"paused": True})
    assert make_client(service).get("/api/simulator").get_json() == {"paused": True}


def test_settings_share_the_one_table():
    service = FakeService()
    make_client(service).post("/api/simulator", json={"paused": True})
    assert list(service.tables) == ["chargerevents"]  # Terraform's TABLE_NAME, no extra tables
    assert ("_settings", "simulator_paused") in service.tables["chargerevents"].rows


def test_app_entry_point_for_gunicorn(monkeypatch):
    for var in ("TABLE_ENDPOINT", "AZURE_STORAGE_CONNECTION_STRING"):
        monkeypatch.delenv(var, raising=False)
    import importlib

    entry = importlib.import_module("app")  # what `gunicorn app:app` imports
    assert entry.app.test_client().get("/health").status_code == 200
