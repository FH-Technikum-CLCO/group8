"""Charger IDs, locations, default states and allowed status values shared by the API and simulator."""

AVAILABLE = "Available"
CHARGING = "Charging"
FAULTED = "Faulted"

STATUSES = (AVAILABLE, CHARGING, FAULTED)

# id -> display location and starting status. The starting status is used only for
# chargers that have no saved history yet.
CHARGERS = {
    "library": {"location": "Library", "status": AVAILABLE},
    "engineering": {"location": "Engineering", "status": CHARGING},
    "residence-hall": {"location": "Residence Hall", "status": AVAILABLE},
}
