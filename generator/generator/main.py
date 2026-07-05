"""Main entry point for the drone telemetry generator."""
from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import time
import uuid
from datetime import datetime, timezone

from .publisher import MQTTPublisher
from .simulator import DroneSimulator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("generator")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ControlIQ Drone Telemetry Generator")
    parser.add_argument("--drones", type=int, default=int(os.getenv("GENERATOR_DRONES", "50")))
    parser.add_argument("--rate-hz", type=float, default=float(os.getenv("GENERATOR_RATE_HZ", "10")))
    parser.add_argument("--duration-s", type=int, default=int(os.getenv("GENERATOR_DURATION_S", "3600")))
    parser.add_argument("--mqtt-host", default=os.getenv("MQTT_HOST", "localhost"))
    parser.add_argument("--mqtt-port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    return parser.parse_args()


def main():
    args = parse_args()

    logger.info(
        "Starting generator: %d drones @ %.1f Hz for %ds → ~%.0fM events",
        args.drones,
        args.rate_hz,
        args.duration_s,
        args.drones * args.rate_hz * args.duration_s / 1_000_000,
    )

    publisher = MQTTPublisher(host=args.mqtt_host, port=args.mqtt_port)
    publisher.connect()

    drones = [
        DroneSimulator(drone_id=f"drone-{i:03d}")
        for i in range(args.drones)
    ]

    dt_s = 1.0 / args.rate_hz
    interval_s = dt_s
    total_events = 0
    start_wall = time.monotonic()
    deadline = start_wall + args.duration_s

    running = True

    def _stop(sig, frame):
        nonlocal running
        running = False
        logger.info("Shutdown signal received.")

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    last_report = time.monotonic()

    while running and time.monotonic() < deadline:
        tick_start = time.monotonic()

        for drone in drones:
            event = drone.tick(dt_s)
            event["event_id"] = str(uuid.uuid4())
            event["time"] = datetime.now(timezone.utc).isoformat()
            publisher.publish(event)
            total_events += 1

        # Progress report every 10 seconds
        now = time.monotonic()
        if now - last_report >= 10.0:
            elapsed = now - start_wall
            rate = total_events / elapsed if elapsed > 0 else 0
            pct = 100 * elapsed / args.duration_s
            logger.info(
                "[%.1f%%] %d events published  (%.0f ev/s)  battery avg=%.1f%%",
                pct,
                total_events,
                rate,
                sum(d.battery_pct for d in drones) / len(drones),
            )
            last_report = now

        # Pace to target rate
        elapsed_tick = time.monotonic() - tick_start
        sleep_s = max(0.0, interval_s - elapsed_tick)
        if sleep_s > 0:
            time.sleep(sleep_s)

    publisher.disconnect()
    logger.info(
        "Generator finished. Total events: %d  (%.1f min runtime)",
        total_events,
        (time.monotonic() - start_wall) / 60,
    )


if __name__ == "__main__":
    main()
