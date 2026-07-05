"""Anomaly query endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Query
from typing import Optional

from ..cache import cache_get, cache_set
from ..db import get_pool

router = APIRouter(prefix="/anomalies", tags=["anomalies"])


@router.get("")
async def list_anomalies(
    severity: Optional[str] = Query(None, description="Filter: LOW|MEDIUM|HIGH|CRITICAL"),
    signal: Optional[str] = Query(None),
    drone_id: Optional[str] = Query(None),
    limit: int = Query(50, le=500),
    offset: int = Query(0),
):
    """Paginated anomaly list with optional filters."""
    cache_key = f"anomalies:{severity}:{signal}:{drone_id}:{limit}:{offset}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    pool = await get_pool()
    conditions = ["1=1"]
    params: list = []
    idx = 1

    if severity:
        conditions.append(f"severity = ${idx}::anomaly_severity")
        params.append(severity)
        idx += 1
    if signal:
        conditions.append(f"signal = ${idx}")
        params.append(signal)
        idx += 1
    if drone_id:
        conditions.append(f"drone_id = ${idx}")
        params.append(drone_id)
        idx += 1

    where = " AND ".join(conditions)
    sql = f"""
        SELECT anomaly_id, detected_at, drone_id, mission_id,
               signal, severity, score, value, threshold, context
        FROM anomalies
        WHERE {where}
        ORDER BY detected_at DESC
        LIMIT ${idx} OFFSET ${idx+1}
    """
    params.extend([limit, offset])
    rows = await pool.fetch(sql, *params)

    # Count for pagination
    count_sql = f"SELECT COUNT(*) FROM anomalies WHERE {where}"
    total = await pool.fetchval(count_sql, *params[:-2])

    result = {
        "total": total,
        "items": [dict(r) for r in rows],
    }
    await cache_set(cache_key, result, ttl=10)
    return result


@router.get("/summary")
async def anomaly_summary():
    """Aggregated anomaly counts by severity and signal (last 24h)."""
    cache_key = "anomalies:summary"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    pool = await get_pool()
    sql = """
        SELECT
            signal,
            severity,
            COUNT(*) AS count,
            COUNT(DISTINCT drone_id) AS affected_drones
        FROM anomalies
        WHERE detected_at > NOW() - INTERVAL '24 hours'
        GROUP BY signal, severity
        ORDER BY count DESC
    """
    rows = await pool.fetch(sql)
    result = [dict(r) for r in rows]
    await cache_set(cache_key, result, ttl=30)
    return result
