"""Latency and throughput metrics endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Query

from ..cache import cache_get, cache_set
from ..db import get_pool

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/latency")
async def latency_metrics(window: str = Query("1h")):
    """p50/p95/p99 ingestion latency from TimescaleDB continuous aggregate."""
    cache_key = f"metrics:latency:{window}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    interval_map = {
        "15m": "15 minutes", "1h": "1 hour",
        "6h": "6 hours", "24h": "24 hours",
    }
    interval = interval_map.get(window, "1 hour")

    pool = await get_pool()
    sql = f"""
        SELECT
            bucket,
            events_ingested,
            ROUND(avg_latency_ms::numeric, 2)  AS avg_latency_ms,
            ROUND(p95_latency_ms::numeric, 2)  AS p95_latency_ms,
            ROUND(p99_latency_ms::numeric, 2)  AS p99_latency_ms,
            ROUND(max_latency_ms::numeric, 2)  AS max_latency_ms
        FROM latency_1m
        WHERE bucket > NOW() - INTERVAL '{interval}'
        ORDER BY bucket
    """
    rows = await pool.fetch(sql)

    # Fallback: compute live if no materialized data yet
    if not rows:
        sql_live = f"""
            SELECT
                time_bucket('1 minute', time)  AS bucket,
                COUNT(*)                        AS events_ingested,
                ROUND(AVG(ingestion_latency_ms)::numeric, 2) AS avg_latency_ms,
                ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP
                    (ORDER BY ingestion_latency_ms)::numeric, 2) AS p95_latency_ms,
                ROUND(PERCENTILE_CONT(0.99) WITHIN GROUP
                    (ORDER BY ingestion_latency_ms)::numeric, 2) AS p99_latency_ms,
                ROUND(MAX(ingestion_latency_ms)::numeric, 2)     AS max_latency_ms
            FROM telemetry_events
            WHERE time > NOW() - INTERVAL '{interval}'
              AND ingestion_latency_ms IS NOT NULL
            GROUP BY bucket
            ORDER BY bucket
        """
        rows = await pool.fetch(sql_live)

    result = [dict(r) for r in rows]
    await cache_set(cache_key, result, ttl=15)
    return result


@router.get("/throughput")
async def throughput_metrics(window: str = Query("1h")):
    """Events ingested per minute over the given window."""
    cache_key = f"metrics:throughput:{window}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    interval_map = {"15m": "15 minutes", "1h": "1 hour", "6h": "6 hours", "24h": "24 hours"}
    interval = interval_map.get(window, "1 hour")

    pool = await get_pool()
    sql = f"""
        SELECT
            time_bucket('1 minute', time) AS bucket,
            COUNT(*) AS events_per_minute,
            COUNT(DISTINCT drone_id) AS active_drones
        FROM telemetry_events
        WHERE time > NOW() - INTERVAL '{interval}'
        GROUP BY bucket
        ORDER BY bucket
    """
    rows = await pool.fetch(sql)
    result = [dict(r) for r in rows]
    await cache_set(cache_key, result, ttl=15)
    return result


@router.get("/summary")
async def metrics_summary():
    """High-level KPI snapshot — total events, p95 latency, active drones."""
    cache_key = "metrics:summary"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    pool = await get_pool()
    sql = """
        SELECT
            COUNT(*) AS total_events,
            COUNT(DISTINCT drone_id) AS total_drones,
            ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP
                (ORDER BY ingestion_latency_ms)::numeric, 2) AS p95_latency_ms,
            ROUND(AVG(ingestion_latency_ms)::numeric, 2)     AS avg_latency_ms,
            MIN(time) AS earliest_event,
            MAX(time) AS latest_event
        FROM telemetry_events
        WHERE ingestion_latency_ms IS NOT NULL
    """
    row = await pool.fetchrow(sql)
    result = dict(row) if row else {}
    await cache_set(cache_key, result, ttl=30)
    return result


@router.get("/optimizer")
async def optimizer_history(limit: int = Query(10, le=50)):
    """Recent optimizer run results — before/after late dispatch comparison."""
    pool = await get_pool()
    sql = """
        SELECT run_id, ran_at, missions_scheduled,
               late_dispatches_before, late_dispatches_after,
               efficiency_gain_pct
        FROM optimizer_runs
        ORDER BY ran_at DESC
        LIMIT $1
    """
    rows = await pool.fetch(sql, limit)
    return [dict(r) for r in rows]
