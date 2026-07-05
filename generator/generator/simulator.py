"""DroneSimulator: state-machine driven drone simulation."""
from __future__ import annotations

import math
import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from .distributions import (
    add_gps_noise,
    battery_drain,
    cpu_usage,
    generate_circular_route,
    rssi_from_distance,
    should_inject_fault,
    temperature,
)


# State transition thresholds
MIN_BATTERY_TAKEOFF = 30.0     # won't take off below this
RTL_BATTERY_THRESHOLD = 20.0   # auto-RTL when battery hits this
LANDED_BATTERY_RECHARGE = 0.0  # no recharge sim — once landed, stays landed

# Dwell time ranges per state (seconds)
STATE_DWELL: dict[str, tuple[float, float]] = {
    "IDLE":    (5.0,  30.0),
    "TAKEOFF": (5.0,  20.0),
    "CRUISE":  (30.0, 180.0),
    "HOVER":   (10.0, 60.0),
    "RTL":     (20.0, 60.0),
    "LANDED":  (10.0, 40.0),
    "FAULT":   (2.0,  10.0),
    "ABORTED": (5.0,  15.0),
}


@dataclass
class DroneSimulator:
    drone_id: str
    home_lat: float = field(default_factory=lambda: random.uniform(37.7, 37.8))
    home_lon: float = field(default_factory=lambda: random.uniform(-122.5, -122.4))

    battery_pct: float = field(default_factory=lambda: random.uniform(80, 100))
    mission_state: str = "IDLE"
    mission_id: Optional[str] = None

    lat: float = 0.0
    lon: float = 0.0
    alt_m: float = 0.0
    heading_deg: float = 0.0
    velocity_ms: float = 0.0

    _waypoints: list[dict] = field(default_factory=list)
    _wp_idx: int = 0
    _state_elapsed: float = 0.0
    _state_dwell: float = 0.0

    def __post_init__(self):
        self.lat = self.home_lat
        self.lon = self.home_lon
        self._state_dwell = random.uniform(*STATE_DWELL["IDLE"])

    # ─── State machine ────────────────────────────────────────────────────────

    def _transition(self, new_state: str):
        self.mission_state = new_state
        self._state_elapsed = 0.0
        self._state_dwell = random.uniform(*STATE_DWELL[new_state])

        if new_state == "TAKEOFF":
            self.mission_id = str(uuid.uuid4())
            self._waypoints = generate_circular_route(self.home_lat, self.home_lon)
            self._wp_idx = 0
        elif new_state in ("LANDED", "ABORTED"):
            self.lat = self.home_lat
            self.lon = self.home_lon
            self.alt_m = 0.0
            self.velocity_ms = 0.0

    def _next_state(self):
        s = self.mission_state
        if s == "IDLE":
            if self.battery_pct >= MIN_BATTERY_TAKEOFF:
                self._transition("TAKEOFF")
        elif s == "TAKEOFF":
            self._transition("CRUISE")
        elif s == "CRUISE":
            next_s = random.choices(
                ["HOVER", "RTL", "CRUISE"],
                weights=[0.3, 0.1, 0.6],
            )[0]
            self._transition(next_s)
        elif s == "HOVER":
            self._transition("CRUISE" if random.random() < 0.7 else "RTL")
        elif s == "RTL":
            self._transition("LANDED")
        elif s == "LANDED":
            self.mission_id = None
            self._transition("IDLE")
        elif s == "FAULT":
            self._transition("ABORTED")
        elif s == "ABORTED":
            self._transition("LANDED")

    # ─── Physics update ───────────────────────────────────────────────────────

    def _move_toward_waypoint(self, dt_s: float):
        if not self._waypoints:
            return
        wp = self._waypoints[self._wp_idx % len(self._waypoints)]
        dlat = wp["lat"] - self.lat
        dlon = wp["lon"] - self.lon
        dist = math.sqrt(dlat ** 2 + dlon ** 2)
        speed_deg_s = 0.0001  # ~11 m/s in degrees
        if dist < speed_deg_s * dt_s:
            self._wp_idx += 1
        else:
            frac = speed_deg_s * dt_s / dist
            self.lat += dlat * frac
            self.lon += dlon * frac

        target_alt = wp.get("alt_m", 50.0)
        self.alt_m += (target_alt - self.alt_m) * 0.1
        self.velocity_ms = speed_deg_s * 111320 * random.uniform(0.8, 1.2)
        self.heading_deg = (math.degrees(math.atan2(dlon, dlat)) + 360) % 360

    # ─── Main tick ────────────────────────────────────────────────────────────

    def tick(self, dt_s: float) -> dict:
        """Advance simulation by dt_s seconds; return event dict."""
        # Auto-RTL on low battery
        if self.battery_pct <= RTL_BATTERY_THRESHOLD and self.mission_state in (
            "CRUISE", "HOVER", "TAKEOFF"
        ):
            self._transition("RTL")

        # Fault injection
        if should_inject_fault(self.battery_pct) and self.mission_state not in (
            "FAULT", "ABORTED", "LANDED", "IDLE"
        ):
            self._transition("FAULT")

        # Update physics
        self.battery_pct = battery_drain(self.mission_state, dt_s, self.battery_pct)
        if self.mission_state in ("CRUISE", "HOVER", "RTL"):
            self._move_toward_waypoint(dt_s)
        elif self.mission_state == "TAKEOFF":
            self.alt_m = min(50.0, self.alt_m + 5.0 * dt_s)

        # State dwell expiry
        self._state_elapsed += dt_s
        if self._state_elapsed >= self._state_dwell:
            self._next_state()

        # Sensor readings
        dist_from_home = math.sqrt(
            (self.lat - self.home_lat) ** 2 + (self.lon - self.home_lon) ** 2
        ) * 111.0  # approx km
        cpu = cpu_usage(self.mission_state)
        noisy_lat, noisy_lon = add_gps_noise(self.lat, self.lon)

        return {
            "drone_id": self.drone_id,
            "mission_id": self.mission_id,
            "lat": noisy_lat,
            "lon": noisy_lon,
            "alt_m": round(self.alt_m, 2),
            "battery_pct": round(self.battery_pct, 2),
            "velocity_ms": round(self.velocity_ms, 2),
            "heading_deg": round(self.heading_deg, 2),
            "mission_state": self.mission_state,
            "cpu_pct": round(cpu, 2),
            "temp_c": round(temperature(cpu), 2),
            "signal_rssi_db": round(rssi_from_distance(dist_from_home), 2),
        }
