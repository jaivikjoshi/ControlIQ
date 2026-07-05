"""Anomaly detection over telemetry signals using Z-score and IQR methods."""
from __future__ import annotations

import logging
import statistics
import uuid
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


# ─── Thresholds ───────────────────────────────────────────────────────────────

ZSCORE_THRESHOLD = 3.0
IQR_MULTIPLIER = 2.5

SIGNAL_CONFIG: dict[str, dict] = {
    "battery_drain_rate": {
        "method": "zscore",
        "severity_map": {3.0: "MEDIUM", 4.0: "HIGH", 5.0: "CRITICAL"},
        "description": "Abnormal battery drain rate",
    },
    "ingestion_latency_ms": {
        "method": "iqr",
        "severity_map": {2.0: "LOW", 3.0: "MEDIUM", 5.0: "HIGH"},
        "description": "High ingestion latency spike",
    },
    "cpu_pct": {
        "method": "zscore",
        "severity_map": {2.5: "LOW", 3.5: "MEDIUM", 4.5: "HIGH"},
        "description": "CPU overload detected",
    },
    "temp_c": {
        "method": "zscore",
        "severity_map": {2.5: "LOW", 3.5: "HIGH", 4.5: "CRITICAL"},
        "description": "Temperature anomaly",
    },
    "mission_stall": {
        "method": "threshold",
        "threshold_s": 90,
        "severity": "HIGH",
        "description": "Mission state stuck > 90s",
    },
}


def _zscore(values: list[float]) -> list[float]:
    if len(values) < 3:
        return [0.0] * len(values)
    mean = statistics.mean(values)
    stdev = statistics.stdev(values) or 1e-9
    return [(v - mean) / stdev for v in values]


def _iqr_scores(values: list[float]) -> list[float]:
    if len(values) < 4:
        return [0.0] * len(values)
    sorted_v = sorted(values)
    n = len(sorted_v)
    q1 = sorted_v[n // 4]
    q3 = sorted_v[3 * n // 4]
    iqr = q3 - q1 or 1e-9
    lower = q1 - IQR_MULTIPLIER * iqr
    upper = q3 + IQR_MULTIPLIER * iqr
    scores = []
    for v in values:
        if v > upper:
            scores.append((v - upper) / iqr)
        elif v < lower:
            scores.append((lower - v) / iqr)
        else:
            scores.append(0.0)
    return scores


def _severity(score: float, severity_map: dict[float, str]) -> str:
    result = "LOW"
    for threshold in sorted(severity_map.keys()):
        if score >= threshold:
            result = severity_map[threshold]
    return result


def detect_anomalies(
    drone_id: str,
    signal: str,
    values: list[float],
    timestamps: list[datetime],
    mission_id: str | None = None,
) -> list[dict[str, Any]]:
    """
    Detect anomalies in a time-series of signal values for a single drone.
    Returns list of anomaly dicts ready for DB insertion.
    """
    cfg = SIGNAL_CONFIG.get(signal)
    if not cfg or len(values) < 3:
        return []

    method = cfg["method"]
    anomalies = []

    if method == "zscore":
        scores = _zscore(values)
    elif method == "iqr":
        scores = _iqr_scores(values)
    else:
        return []

    severity_map = cfg.get("severity_map", {3.0: "MEDIUM"})

    for i, (score, value, ts) in enumerate(zip(scores, values, timestamps)):
        if abs(score) >= ZSCORE_THRESHOLD:
            sev = _severity(abs(score), severity_map)
            anomalies.append({
                "anomaly_id": str(uuid.uuid4()),
                "detected_at": datetime.now(timezone.utc),
                "drone_id": drone_id,
                "mission_id": mission_id,
                "signal": signal,
                "severity": sev,
                "score": round(score, 4),
                "value": round(value, 4),
                "threshold": ZSCORE_THRESHOLD,
                "context": {
                    "window_index": i,
                    "description": cfg.get("description", ""),
                },
            })

    return anomalies


def detect_mission_stall(
    drone_id: str,
    mission_id: str | None,
    state: str,
    state_elapsed_s: float,
) -> dict[str, Any] | None:
    """Detect if a drone is stuck in a non-terminal state."""
    if state in ("IDLE", "LANDED", "ABORTED", "FAULT"):
        return None
    threshold = SIGNAL_CONFIG["mission_stall"]["threshold_s"]
    if state_elapsed_s > threshold:
        return {
            "anomaly_id": str(uuid.uuid4()),
            "detected_at": datetime.now(timezone.utc),
            "drone_id": drone_id,
            "mission_id": mission_id,
            "signal": "mission_stall",
            "severity": "HIGH",
            "score": state_elapsed_s / threshold,
            "value": state_elapsed_s,
            "threshold": float(threshold),
            "context": {
                "state": state,
                "description": f"Drone stuck in {state} for {state_elapsed_s:.0f}s",
            },
        }
    return None
