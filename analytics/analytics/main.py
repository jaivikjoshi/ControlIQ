"""Analytics worker — polls DB, runs anomaly detection, bottleneck analysis, and optimizer."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import asyncpg
from opentelemetry import metrics, trace

from .anomaly import SIGNAL_CONFIG, detect_anomalies, detect_mission_stall
from .bottleneck import compute_leg_timings
from .optimizer import DroneState, PendingMission, greedy_schedule

logger = logging.getLogger(__name__)

ANOMALY_WINDOW_MINUTES = 5
WORKER_INTERVAL_S = 30
OPTIMIZER_INTERVAL_S = 120


def _dsn() -> str:
    return (
        f"postgresql://{os.getenv('POSTGRES_USER', 'controliq')}"
        f":{os.getenv('POSTGRES_PASSWORD', 'controliq_secret')}"
        f"@{os.getenv('POSTGRES_HOST', 'localhost')}"
        f":{os.getenv('POSTGRES_PORT', '5432')}"
        f"/{os.getenv('POSTGRES_DB', 'controliq')}"
    )


async def _fetch_recent_signals(
    pool: asyncpg.Pool,
    signal: str,
    window_minutes: int,
) -> list[dict]:
    """Fetch per-drone signal values from the last N minutes."""
    col_map = {
        "battery_drain_rate": "battery_pct",
        "ingestion_latency_ms": "ingestion_latency_ms",
        "cpu_pct": "cpu_pct",
        "temp_c": "temp_c",
    }
    col = col_map.get(signal, signal)
    sql = f"""
        SELECT drone_id, time, mission_id, {col} AS value
        FROM telemetry_events
        WHERE time > NOW() - INTERVAL '{window_minutes} minutes'
          AND {col} IS NOT NULL
        ORDER BY drone_id, time
    """
    rows = await pool.fetch(sql)
    return [dict(r) for r in rows]


async def _fetch_drone_states(pool: asyncpg.Pool) -> list[dict]:
    sql = """
        SELECT DISTINCT ON (drone_id)
            drone_id, mission_state, battery_pct,
            time AS last_seen
        FROM telemetry_events
        ORDER BY drone_id, time DESC
    """
    return [dict(r) for r in await pool.fetch(sql)]


async def _fetch_pending_missions(pool: asyncpg.Pool) -> list[dict]:
    sql = """
        SELECT mission_id::text, drone_id, scheduled_at, estimated_duration_s
        FROM missions
        WHERE status = 'SCHEDULED'
        ORDER BY scheduled_at
        LIMIT 200
    """
    return [dict(r) for r in await pool.fetch(sql)]


async def _save_anomalies(pool: asyncpg.Pool, anomalies: list[dict]):
    if not anomalies:
        return
    sql = """
        INSERT INTO anomalies
            (anomaly_id, detected_at, drone_id, mission_id, signal, severity, score, value, threshold, context)
        VALUES ($1, $2, $3, $4, $5, $6::anomaly_severity, $7, $8, $9, $10)
        ON CONFLICT (anomaly_id) DO NOTHING
    """
    rows = [
        (
            a["anomaly_id"], a["detected_at"], a["drone_id"], a.get("mission_id"),
            a["signal"], a["severity"], a.get("score"), a.get("value"),
            a.get("threshold"), json.dumps(a.get("context", {})),
        )
        for a in anomalies
    ]
    await pool.executemany(sql, rows)


async def _save_optimizer_run(pool: asyncpg.Pool, result: dict):
    sql = """
        INSERT INTO optimizer_runs
            (run_id, ran_at, missions_scheduled, late_dispatches_before,
             late_dispatches_after, efficiency_gain_pct, schedule)
        VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb)
    """
    await pool.execute(sql,
        result["run_id"],
        datetime.fromisoformat(result["ran_at"]),
        result["missions_scheduled"],
        result["late_dispatches_before"],
        result["late_dispatches_after"],
        result["efficiency_gain_pct"],
        json.dumps(result["schedule"]),
    )


async def anomaly_worker(pool: asyncpg.Pool):
    """Periodically scan recent signals and write detected anomalies."""
    while True:
        t0 = time.monotonic()
        total_anomalies = 0

        for signal in ("battery_drain_rate", "ingestion_latency_ms", "cpu_pct", "temp_c"):
            rows = await _fetch_recent_signals(pool, signal, ANOMALY_WINDOW_MINUTES)
            if not rows:
                continue

            # Group by drone
            by_drone: dict[str, list] = {}
            for r in rows:
                by_drone.setdefault(r["drone_id"], []).append(r)

            anomalies = []
            for drone_id, drone_rows in by_drone.items():
                values = [r["value"] for r in drone_rows]
                timestamps = [r["time"] for r in drone_rows]
                mission_id = drone_rows[-1].get("mission_id")
                anomalies.extend(
                    detect_anomalies(drone_id, signal, values, timestamps, mission_id)
                )

            await _save_anomalies(pool, anomalies)
            total_anomalies += len(anomalies)

        if total_anomalies:
            logger.info("Anomaly scan: %d anomalies detected", total_anomalies)

        elapsed = time.monotonic() - t0
        await asyncio.sleep(max(0.0, WORKER_INTERVAL_S - elapsed))


async def optimizer_worker(pool: asyncpg.Pool):
    """Periodically run greedy dispatch optimizer."""
    while True:
        await asyncio.sleep(OPTIMIZER_INTERVAL_S)

        drone_rows = await _fetch_drone_states(pool)
        mission_rows = await _fetch_pending_missions(pool)

        if not drone_rows or not mission_rows:
            continue

        drones = [
            DroneState(
                drone_id=r["drone_id"],
                battery_pct=r.get("battery_pct") or 0.0,
                last_mission_completed_at=None,
                current_state=r.get("mission_state", "IDLE"),
            )
            for r in drone_rows
        ]

        missions = [
            PendingMission(
                mission_id=str(r["mission_id"]),
                scheduled_at=r["scheduled_at"],
                estimated_duration_s=r.get("estimated_duration_s") or 300,
            )
            for r in mission_rows
        ]

        result = greedy_schedule(drones, missions)
        await _save_optimizer_run(pool, result)

        logger.info(
            "Optimizer: %d missions, late before=%d after=%d, efficiency gain=%.1f%%",
            result["missions_scheduled"],
            result["late_dispatches_before"],
            result["late_dispatches_after"],
            result["efficiency_gain_pct"],
        )


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    pool = await asyncpg.create_pool(dsn=_dsn(), min_size=3, max_size=10)
    logger.info("Analytics worker started.")

    await asyncio.gather(
        anomaly_worker(pool),
        optimizer_worker(pool),
    )


if __name__ == "__main__":
    asyncio.run(main())
