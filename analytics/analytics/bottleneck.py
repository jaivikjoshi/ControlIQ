"""Mission leg timing analysis — identify bottleneck transitions."""
from __future__ import annotations

import logging
import statistics
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

# State transition graph for normal mission flow
MISSION_TRANSITIONS = [
    ("IDLE", "TAKEOFF"),
    ("TAKEOFF", "CRUISE"),
    ("CRUISE", "HOVER"),
    ("HOVER", "CRUISE"),
    ("CRUISE", "RTL"),
    ("RTL", "LANDED"),
]

# p95 thresholds (seconds) — legs exceeding these are flagged as bottlenecks
P95_THRESHOLDS: dict[str, float] = {
    "IDLE→TAKEOFF":   60.0,
    "TAKEOFF→CRUISE": 30.0,
    "CRUISE→HOVER":  120.0,
    "HOVER→CRUISE":   60.0,
    "CRUISE→RTL":    180.0,
    "RTL→LANDED":     90.0,
}


def compute_leg_timings(
    state_transitions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Given an ordered list of state-change events for a single mission,
    compute duration for each transition leg.

    Each item in state_transitions: {"state": str, "time": datetime}
    """
    legs = []
    for i in range(len(state_transitions) - 1):
        curr = state_transitions[i]
        nxt = state_transitions[i + 1]
        leg_name = f"{curr['state']}→{nxt['state']}"

        if isinstance(curr["time"], datetime) and isinstance(nxt["time"], datetime):
            duration_s = (nxt["time"] - curr["time"]).total_seconds()
        else:
            duration_s = None

        threshold = P95_THRESHOLDS.get(leg_name)
        is_bottleneck = (
            threshold is not None
            and duration_s is not None
            and duration_s > threshold
        )

        legs.append({
            "leg_name": leg_name,
            "started_at": curr["time"],
            "ended_at": nxt["time"],
            "duration_s": duration_s,
            "is_bottleneck": is_bottleneck,
            "p95_threshold_s": threshold,
        })

    return legs


def fleet_bottleneck_summary(
    all_leg_timings: list[dict[str, Any]],
) -> dict[str, dict]:
    """
    Aggregate leg durations across all missions to find systemic bottlenecks.
    Returns per-leg stats dict.
    """
    by_leg: dict[str, list[float]] = {}
    for leg in all_leg_timings:
        name = leg["leg_name"]
        dur = leg.get("duration_s")
        if dur is not None and dur > 0:
            by_leg.setdefault(name, []).append(dur)

    summary = {}
    for leg_name, durations in by_leg.items():
        if not durations:
            continue
        sorted_d = sorted(durations)
        n = len(sorted_d)
        summary[leg_name] = {
            "count": n,
            "mean_s": statistics.mean(durations),
            "median_s": statistics.median(durations),
            "p95_s": sorted_d[int(n * 0.95)],
            "max_s": max(durations),
            "threshold_s": P95_THRESHOLDS.get(leg_name),
            "bottleneck_rate": sum(
                1 for d in durations
                if P95_THRESHOLDS.get(leg_name) and d > P95_THRESHOLDS[leg_name]
            ) / n,
        }

    return summary
