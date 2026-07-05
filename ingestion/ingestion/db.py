"""Async PostgreSQL connection pool with idempotent batch upsert."""
from __future__ import annotations

import logging
import os
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None


def _dsn() -> str:
    return (
        f"postgresql://{os.getenv('POSTGRES_USER', 'controliq')}"
        f":{os.getenv('POSTGRES_PASSWORD', 'controliq_secret')}"
        f"@{os.getenv('POSTGRES_HOST', 'localhost')}"
        f":{os.getenv('POSTGRES_PORT', '5432')}"
        f"/{os.getenv('POSTGRES_DB', 'controliq')}"
    )


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            dsn=_dsn(),
            min_size=5,
            max_size=20,
            command_timeout=30,
        )
        logger.info("DB pool created.")
    return _pool


async def close_pool():
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


UPSERT_SQL = """
INSERT INTO telemetry_events (
    event_id, time, drone_id, mission_id,
    lat, lon, alt_m,
    battery_pct, velocity_ms, heading_deg, mission_state,
    cpu_pct, temp_c, signal_rssi_db,
    ingestion_latency_ms, payload
) VALUES (
    $1, $2, $3, $4,
    $5, $6, $7,
    $8, $9, $10, $11::mission_state,
    $12, $13, $14,
    $15, $16
)
ON CONFLICT (event_id, time) DO NOTHING
"""

UPSERT_DRONE_SQL = """
INSERT INTO drones (drone_id, last_seen)
VALUES ($1, NOW())
ON CONFLICT (drone_id) DO UPDATE SET last_seen = EXCLUDED.last_seen
"""


async def batch_upsert(pool: asyncpg.Pool, records: list[dict[str, Any]]) -> int:
    """Insert batch of telemetry records. Returns number of rows inserted."""
    if not records:
        return 0

    rows = [
        (
            r["event_id"],
            r["time"],
            r["drone_id"],
            r.get("mission_id"),
            r.get("lat"),
            r.get("lon"),
            r.get("alt_m"),
            r.get("battery_pct"),
            r.get("velocity_ms"),
            r.get("heading_deg"),
            r.get("mission_state", "IDLE"),
            r.get("cpu_pct"),
            r.get("temp_c"),
            r.get("signal_rssi_db"),
            r.get("ingestion_latency_ms"),
            r.get("payload", {}),
        )
        for r in records
    ]

    drone_ids = list({r["drone_id"] for r in records})

    async with pool.acquire() as conn:
        async with conn.transaction():
            result = await conn.executemany(UPSERT_SQL, rows)
            await conn.executemany(
                UPSERT_DRONE_SQL, [(did,) for did in drone_ids]
            )

    # executemany returns "INSERT 0 N" style — parse count
    try:
        return int(str(result).split()[-1]) if result else len(rows)
    except Exception:
        return len(rows)


async def write_dead_letter(pool: asyncpg.Pool, raw: str, error: str):
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO dead_letter_events (raw_payload, error_message) VALUES ($1::jsonb, $2)",
            raw,
            error,
        )
