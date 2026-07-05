"""Battery decay, GPS noise, and failure-mode probability distributions."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field


# ─── Battery ──────────────────────────────────────────────────────────────────

DRAIN_RATE: dict[str, float] = {
    "IDLE":    0.02,   # %/s
    "TAKEOFF": 0.50,
    "CRUISE":  0.30,
    "HOVER":   0.12,
    "RTL":     0.25,
    "LANDED":  0.00,
    "FAULT":   0.40,
    "ABORTED": 0.05,
}


def battery_drain(state: str, dt_s: float, battery_pct: float) -> float:
    rate = DRAIN_RATE.get(state, 0.10)
    noise = random.gauss(0, 0.02)
    return max(0.0, battery_pct - (rate + noise) * dt_s)


# ─── GPS noise ────────────────────────────────────────────────────────────────

GPS_NOISE_SIGMA = 0.00005   # degrees — ~5 m at equator

def add_gps_noise(lat: float, lon: float) -> tuple[float, float]:
    return (
        lat + random.gauss(0, GPS_NOISE_SIGMA),
        lon + random.gauss(0, GPS_NOISE_SIGMA),
    )


# ─── Route generation ─────────────────────────────────────────────────────────

def generate_circular_route(
    center_lat: float,
    center_lon: float,
    radius_deg: float = 0.02,
    waypoints: int = 8,
) -> list[dict]:
    pts = []
    for i in range(waypoints):
        angle = 2 * math.pi * i / waypoints
        pts.append({
            "lat": center_lat + radius_deg * math.sin(angle),
            "lon": center_lon + radius_deg * math.cos(angle),
            "alt_m": 50 + random.uniform(-10, 10),
        })
    return pts


# ─── Fault injection ──────────────────────────────────────────────────────────

FAULT_PROBABILITY = 0.001   # per event ≈ 1-in-1000


def should_inject_fault(battery_pct: float) -> bool:
    extra = max(0.0, (20 - battery_pct) / 20 * 0.005)   # higher fault rate at low battery
    return random.random() < (FAULT_PROBABILITY + extra)


# ─── Signal quality ───────────────────────────────────────────────────────────

def rssi_from_distance(dist_km: float) -> float:
    """Approximate RSSI (dBm) from distance — free-space path loss model."""
    if dist_km <= 0:
        return -30.0
    path_loss = 20 * math.log10(dist_km * 1000) + 20 * math.log10(2.4e9) - 147.55
    return max(-110.0, -30.0 - path_loss / 10 + random.gauss(0, 3))


# ─── CPU & temperature ────────────────────────────────────────────────────────

CPU_BASE: dict[str, float] = {
    "IDLE":    10.0,
    "TAKEOFF": 65.0,
    "CRUISE":  45.0,
    "HOVER":   35.0,
    "RTL":     40.0,
    "LANDED":   8.0,
    "FAULT":   90.0,
    "ABORTED": 20.0,
}

def cpu_usage(state: str) -> float:
    base = CPU_BASE.get(state, 30.0)
    return max(0.0, min(100.0, base + random.gauss(0, 5)))

def temperature(cpu_pct: float, ambient_c: float = 25.0) -> float:
    return ambient_c + cpu_pct * 0.4 + random.gauss(0, 1.5)
