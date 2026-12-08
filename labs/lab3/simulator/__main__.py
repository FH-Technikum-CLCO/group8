"""Run the simulator: SIMULATOR_ENABLED=true python -m simulator [--api-base-url URL] [--interval SECONDS]

Off by default: without SIMULATOR_ENABLED=true it logs that it is disabled and exits, so the
demo's charger states only change when someone clicks a button.
"""

import argparse
import logging
import os
import sys

from . import HttpApi, Simulator

log = logging.getLogger("simulator")


def enabled():
    return os.environ.get("SIMULATOR_ENABLED", "").strip().lower() in ("1", "true", "yes", "on")


def main():
    parser = argparse.ArgumentParser(
        description="EV charger simulator (run exactly one instance; needs SIMULATOR_ENABLED=true)"
    )
    parser.add_argument(
        "--api-base-url",
        default=os.environ.get("SIMULATOR_API_BASE_URL", "http://localhost:8000"),
        help="Base URL of the charger API (env SIMULATOR_API_BASE_URL, default http://localhost:8000)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=float(os.environ.get("SIMULATOR_INTERVAL_SECONDS", "10")),
        help="Seconds between ticks (env SIMULATOR_INTERVAL_SECONDS, default 10)",
    )
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("--interval must be greater than 0")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not enabled():
        log.info("Simulator disabled (set SIMULATOR_ENABLED=true to run it); exiting")
        return 0

    sim = Simulator(HttpApi(args.api_base_url), interval=args.interval)
    try:
        sim.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
