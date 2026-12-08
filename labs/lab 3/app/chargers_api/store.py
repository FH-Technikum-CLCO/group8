"""Storage for charger status events and simulator settings.

Two implementations with the same methods:
- TableStore: Azure Table Storage (used on App Service).
- MemoryStore: in-process dict, for local development and tests. State is lost when the
  backend process restarts.

Every status change is one event row. The newest event is the charger's current status.
"""

import logging
import os
import threading
import uuid
from datetime import datetime, timezone

log = logging.getLogger(__name__)

# RowKeys sort ascending in Table Storage. Inverting the timestamp makes the newest event
# come first. The seed event uses a fixed key that sorts after every real event (oldest),
# so creating it twice is a no-op instead of a duplicate.
_MAX_MICROS = 10**17
SEED_ROW_KEY = "~initial"


def utc_now():
    return datetime.now(timezone.utc)


def format_ts(dt):
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _row_key(dt):
    micros = int(dt.timestamp() * 1_000_000)
    return f"{_MAX_MICROS - micros:017d}_{uuid.uuid4().hex[:8]}"


class MemoryStore:
    def __init__(self):
        self._events = {}  # charger_id -> list of events, oldest first
        self._settings = {}
        self._lock = threading.Lock()

    def latest_events(self, charger_id, limit):
        with self._lock:
            return list(reversed(self._events.get(charger_id, [])))[:limit]

    def add_event(self, charger_id, previous_status, new_status, when, seed=False):
        event = {
            "charger_id": charger_id,
            "previous_status": previous_status,
            "new_status": new_status,
            "timestamp": format_ts(when),
        }
        with self._lock:
            events = self._events.setdefault(charger_id, [])
            if seed:
                if events:
                    return False
                events.append(event)
            else:
                events.append(event)
        return True

    def get_setting(self, name, default=None):
        with self._lock:
            return self._settings.get(name, default)

    def set_setting(self, name, value):
        with self._lock:
            self._settings[name] = value


class TableStore:
    """Azure Table Storage: one table (TABLE_NAME, set by Terraform).

    Charger events use the charger ID as PartitionKey; settings such as the simulator's
    pause flag live in the SETTINGS_PARTITION, which no charger ID can collide with.

    Auth: TABLE_ENDPOINT (https://<account>.table.core.windows.net/) with the app's managed
    identity, or AZURE_STORAGE_CONNECTION_STRING (Terraform's fallback, or Azurite locally).
    """

    SETTINGS_PARTITION = "_settings"

    def __init__(self, service, table_name="chargerevents"):
        from azure.core.exceptions import ResourceExistsError

        self._exists_error = ResourceExistsError
        self._events = service.create_table_if_not_exists(table_name)
        self._settings = self._events

    def latest_events(self, charger_id, limit):
        entities = self._events.query_entities(
            "PartitionKey eq @pk", parameters={"pk": charger_id}, results_per_page=limit
        )
        events = []
        for entity in entities:
            events.append(
                {
                    "charger_id": charger_id,
                    "previous_status": entity.get("PreviousStatus") or None,
                    "new_status": entity["NewStatus"],
                    "timestamp": entity["EventTime"],
                }
            )
            if len(events) >= limit:
                break
        return events

    def add_event(self, charger_id, previous_status, new_status, when, seed=False):
        entity = {
            "PartitionKey": charger_id,
            "RowKey": SEED_ROW_KEY if seed else _row_key(when),
            "PreviousStatus": previous_status or "",
            "NewStatus": new_status,
            "EventTime": format_ts(when),
        }
        try:
            self._events.create_entity(entity)
        except self._exists_error:
            return False  # seed event already written (e.g. by another worker)
        return True

    def get_setting(self, name, default=None):
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return self._settings.get_entity(self.SETTINGS_PARTITION, name)["Value"]
        except ResourceNotFoundError:
            return default

    def set_setting(self, name, value):
        self._settings.upsert_entity(
            {"PartitionKey": self.SETTINGS_PARTITION, "RowKey": name, "Value": value}
        )


def storage_mode():
    """Which storage the app uses, for /health: 'connection-string', 'managed-identity' or 'memory'."""
    if os.environ.get("AZURE_STORAGE_CONNECTION_STRING"):
        return "connection-string"
    if os.environ.get("TABLE_ENDPOINT"):
        return "managed-identity"
    return "memory"


def store_from_env():
    mode = storage_mode()
    if mode == "memory":
        log.warning("No TABLE_ENDPOINT or connection string: using in-memory storage (lost on restart)")
        return MemoryStore()

    from azure.data.tables import TableServiceClient

    table_name = os.environ.get("TABLE_NAME", "chargerevents")
    if mode == "connection-string":
        service = TableServiceClient.from_connection_string(os.environ["AZURE_STORAGE_CONNECTION_STRING"])
    else:
        from azure.identity import DefaultAzureCredential

        service = TableServiceClient(endpoint=os.environ["TABLE_ENDPOINT"], credential=DefaultAzureCredential())
    log.info("Using Azure Table '%s' (%s)", table_name, mode)
    return TableStore(service, table_name)
