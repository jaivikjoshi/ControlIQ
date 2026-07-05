"""Telemetry time-series endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Query

from ..cache import cache_get, cache_set
from ..db import get_pool

router = APIRouter(prefix="/telemetry", tags=["telemetry"])


@router.get("/{drone_id}")
async def drone_telemetry(
    drone_id: str,
    window: str = Query("5m", description="Time window: 1m, 5m, 15m, 1h, 6h"),
    bucket: str = Query("10s", description="Time bucket for downsampling"),
):
    """Downsampled telemetry time-series for a drone."""
    interval_map = {
        "1m": "1 minute", "5m": "5 minutes", "15m": "15 minutes",
        "1h": "1 hour", "6h": "6 hours", "24h": "24 hours",
    }
    interval = interval_map.get(window, "5 minutes")
    cache_key = f"telemetry:{drone_id}:{window}:{bucket}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    pool = await get_pool()
    sql = f"""
        SELECT
            time_bucket($1, time) AS bucket,
            AVG(battery_pct)      AS battery_pct,
            AVG(velocity_ms)      AS velocity_ms,
            AVG(cpu_pct)          AS cpu_pct,
            AVG(temp_c)           AS temp_c,
            AVG(alt_m)            AS alt_m,
            AVG(signal_rssi_db)   AS signal_rssi_db,
            AVG(ingestion_latency_ms) AS avg_latency_ms,
            COUNT(*)              AS event_count
        FROM telemetry_events
        WHERE drone_id = $2
          AND time > NOW() - INTERVAL '{interval}'
        GROUP BY bucket
        ORDER BY bucket
    """
    rows = await pool.fetch(sql, bucket, drone_id)
    result = [dict(r) for r in rows]
    await cache_set(cache_key, result, ttl=10)
    return result


@router.get("/{drone_id}/track")
async def drone_gps_track(
    drone_id: str,
    window: str = Query("5m"),
    limit: int = Query(500, le=2000),
):
    """Raw GPS track points for map rendering."""
    interval_map = {
        "1m": "1 minute", "5m": "5 minutes", "15m": "15 minutes",
        "1h": "1 hour",
    }
    interval = interval_map.get(window, "5 minutes")
    pool = await get_pool()
    sql = f"""
        SELECT time, lat, lon, alt_m, mission_state
        FROM telemetry_events
        WHERE drone_id = $1
          AND time > NOW() - INTERVAL '{interval}'
          AND lat IS NOT NULL AND lon IS NOT NULL
        ORDER BY time DESC
        LIMIT $2
    """
    rows = await pool.fetch(sql, drone_id, limit)
    return [dict(r) for r in rows]
