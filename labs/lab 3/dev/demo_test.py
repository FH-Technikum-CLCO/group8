"""Two-laptop demo test for the Campus EV Charger Dashboard.

Runs the 5-minute demo script with two separate browser sessions ("Laptop A" and
"Laptop B", like two real laptops: no shared cookies or cache) against a running app:

  1. Both open the dashboard: Library = Available, Engineering = Charging,
     Residence Hall = Available.
  2. A clicks "Simulate fault" on Engineering -> Faulted, history "Charging → Faulted".
  3. B still shows Charging until it presses Refresh -> then Faulted.
  4. A clicks "Return to service" -> Available, history shows both changes.

Usage (from labs/lab 3, app already running):
  python dev/demo_test.py                                   # http://127.0.0.1:8000
  python dev/demo_test.py --url https://<app>.azurewebsites.net
  python dev/demo_test.py --headed                          # watch both windows

Before step 1 it puts the three chargers into the demo's starting states through the API.
Setting a status a charger already has adds no event, so on a fresh backend this changes
nothing. If a charger is in another state, the reset adds an event to its history.
Use --no-reset to skip it (the test then fails if the starting states are wrong).

Exit code 0 = every check passed.
"""

import argparse
import sys

from playwright.sync_api import expect, sync_playwright

START_STATES = {
    "library": "Available",
    "engineering": "Charging",
    "residence-hall": "Available",
}
TIMEOUT_MS = 10_000


def card(page, charger_id):
    return page.locator(f'.card[data-id="{charger_id}"]')


def expect_status(page, charger_id, status):
    expect(card(page, charger_id).locator(".badge")).to_have_text(status, timeout=TIMEOUT_MS)


def expect_history(page, charger_id, newest_first):
    """The newest history rows read exactly like newest_first, each with a shown time."""
    rows = card(page, charger_id).locator(".history li")
    for i, change in enumerate(newest_first):
        row = rows.nth(i)
        expect(row.locator("span")).to_have_text(change, timeout=TIMEOUT_MS)
        expect(row.locator("time")).not_to_be_empty()
        expect(row.locator("time")).not_to_have_text("unknown time")


def reset_start_states(api, base_url):
    for charger_id, status in START_STATES.items():
        response = api.post(f"{base_url}/api/chargers/{charger_id}/status", data={"status": status})
        if not response.ok:
            raise SystemExit(f"Reset failed for {charger_id}: {response.status} {response.text()}")


def step(text):
    print(f"[ok] {text}")


def run(base_url, headed, reset):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        try:
            if reset:
                api = p.request.new_context()
                reset_start_states(api, base_url)
                api.dispose()

            laptop_a = browser.new_context().new_page()
            laptop_b = browser.new_context().new_page()

            # 1. Both laptops open the dashboard and see the starting states.
            for page in (laptop_a, laptop_b):
                page.goto(base_url + "/")
                for charger_id, status in START_STATES.items():
                    expect_status(page, charger_id, status)
            step("1. both laptops: Library Available, Engineering Charging, Residence Hall Available")

            # 2. Laptop A simulates a fault on Engineering.
            card(laptop_a, "engineering").get_by_role("button", name="Simulate fault").click()
            expect_status(laptop_a, "engineering", "Faulted")
            expect_history(laptop_a, "engineering", ["Charging → Faulted"])
            step("2. laptop A: Engineering Faulted, history 'Charging → Faulted' with a time")

            # 3. Laptop B has not reloaded yet, so it still shows the old state ...
            expect_status(laptop_b, "engineering", "Charging")
            # ... and sees the fault after Refresh, because the state lives on the server.
            laptop_b.locator("#refresh").click()
            expect_status(laptop_b, "engineering", "Faulted")
            expect_history(laptop_b, "engineering", ["Charging → Faulted"])
            step("3. laptop B: after Refresh it sees the same fault")

            # 4. Laptop A returns Engineering to service.
            card(laptop_a, "engineering").get_by_role("button", name="Return to service").click()
            expect_status(laptop_a, "engineering", "Available")
            expect_history(laptop_a, "engineering", ["Faulted → Available", "Charging → Faulted"])
            step("4. laptop A: Engineering Available, history shows both changes")

            # The other chargers were not touched, and no error banner appeared.
            for page in (laptop_a, laptop_b):
                expect_status(page, "library", "Available")
                expect_status(page, "residence-hall", "Available")
                expect(page.locator("#message")).to_be_hidden()
            step("other chargers unchanged, no error messages")
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="base URL of the running app")
    parser.add_argument("--headed", action="store_true", help="show the browser windows")
    parser.add_argument("--no-reset", dest="reset", action="store_false",
                        help="don't set the starting states through the API first")
    args = parser.parse_args()
    try:
        run(args.url.rstrip("/"), args.headed, args.reset)
    except AssertionError as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 1
    print("All demo checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
