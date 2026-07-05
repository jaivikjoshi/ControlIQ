"""Fleet health and drone status endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Query

from ..cache import cache_get, cache_set
from ..db import get_pool

router = APIRouter(prefix="/fleet", tags=["fleet"])


@router.get("/health")
async def fleet_health(limit: int = Query(100, le=500)):
    """Aggregated health snapshot for all drones (last 5 minutes)."""
    cache_key = f"fleet:health:{limit}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    pool = await get_pool()
    sql = """
        WITH latest AS (
            SELECT DISTINCT ON (drone_id)
                drone_id, mission_state, battery_pct,
                cpu_pct, signal_rssi_db, time AS last_seen, mission_id
            FROM telemetry_events
            ORDER BY drone_id, time DESC
        ),
        recent_anomalies AS (
            SELECT drone_id, COUNT(*) AS anomaly_count_1h
            FROM anomalies
            WHERE detected_at > NOW() - INTERVAL '1 hour'
            GROUP BY drone_id
        )
        SELECT
            l.drone_id,
            l.last_seen,
            l.mission_state,
            l.battery_pct,
            l.signal_rssi_db,
            l.cpu_pct,
            COALESCE(ra.anomaly_count_1h, 0) AS anomaly_count_1h,
            ROUND(
                (COALESCE(l.battery_pct, 0) / 100.0 * 0.5
                + CASE WHEN l.mission_state IN ('FAULT','ABORTED') THEN 0 ELSE 0.3 END
                + CASE WHEN COALESCE(ra.anomaly_count_1h, 0) = 0 THEN 0.2 ELSE 0 END)::numeric,
                3
            ) AS readiness_score
        FROM latest l
        LEFT JOIN recent_anomalies ra USING (drone_id)
        ORDER BY readiness_score DESC
        LIMIT $1
    """
    rows = await pool.fetch(sql, limit)
    result = [dict(r) for r in rows]
    await cache_set(cache_key, result, ttl=10)
    return result


@router.get("/{drone_id}/status")
async def drone_status(drone_id: str):
    """Latest telemetry snapshot and recent anomalies for a single drone."""
    cache_key = f"drone:status:{drone_id}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    pool = await get_pool()
    latest_sql = """
        SELECT * FROM telemetry_events
        WHERE drone_id = $1
        ORDER BY time DESC
        LIMIT 1
    """
    anomaly_sql = """
        SELECT anomaly_id, detected_at, signal, severity, score, value, context
        FROM anomalies
        WHERE drone_id = $1
        ORDER BY detected_at DESC
        LIMIT 10
    """
    row = await pool.fetchrow(latest_sql, drone_id)
    if row is None:
        return {"error": "drone not found"}

    anomalies = await pool.fetch(anomaly_sql, drone_id)
    result = {
        "latest": dict(row),
        "recent_anomalies": [dict(a) for a in anomalies],
    }
    await cache_set(cache_key, result, ttl=5)
    return result
