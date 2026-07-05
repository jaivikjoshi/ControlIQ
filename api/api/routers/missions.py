"""Mission endpoints with bottleneck analysis."""
from __future__ import annotations

from fastapi import APIRouter, Query
from typing import Optional

from ..cache import cache_get, cache_set
from ..db import get_pool

router = APIRouter(prefix="/missions", tags=["missions"])


@router.get("")
async def list_missions(
    status: Optional[str] = Query(None),
    drone_id: Optional[str] = Query(None),
    limit: int = Query(50, le=500),
):
    cache_key = f"missions:{status}:{drone_id}:{limit}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    pool = await get_pool()
    conditions = ["1=1"]
    params: list = []
    idx = 1

    if status:
        conditions.append(f"status = ${idx}::mission_status")
        params.append(status)
        idx += 1
    if drone_id:
        conditions.append(f"drone_id = ${idx}")
        params.append(drone_id)
        idx += 1

    where = " AND ".join(conditions)
    sql = f"""
        SELECT mission_id, drone_id, status, scheduled_at,
               dispatched_at, completed_at, estimated_duration_s, actual_duration_s
        FROM missions
        WHERE {where}
        ORDER BY scheduled_at DESC
        LIMIT ${idx}
    """
    params.append(limit)
    rows = await pool.fetch(sql, *params)
    result = [dict(r) for r in rows]
    await cache_set(cache_key, result, ttl=10)
    return result


@router.get("/{mission_id}/bottlenecks")
async def mission_bottlenecks(mission_id: str):
    """State transition timing for a specific mission."""
    cache_key = f"missions:{mission_id}:bottlenecks"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    pool = await get_pool()

    # Get state transitions from telemetry
    sql = """
        SELECT DISTINCT ON (mission_state)
            mission_state AS state,
            MIN(time) AS time
        FROM telemetry_events
        WHERE mission_id = $1
        GROUP BY mission_state
        ORDER BY mission_state, time
    """
    rows = await pool.fetch(sql, mission_id)
    transitions = [{"state": r["state"], "time": r["time"]} for r in rows]
    transitions.sort(key=lambda x: x["time"])

    # Compute leg timings
    legs = []
    for i in range(len(transitions) - 1):
        curr, nxt = transitions[i], transitions[i + 1]
        from analytics.bottleneck import P95_THRESHOLDS
        leg_name = f"{curr['state']}→{nxt['state']}"
        dur = (nxt["time"] - curr["time"]).total_seconds()
        threshold = P95_THRESHOLDS.get(leg_name)
        legs.append({
            "leg_name": leg_name,
            "started_at": curr["time"],
            "ended_at": nxt["time"],
            "duration_s": round(dur, 1),
            "is_bottleneck": threshold is not None and dur > threshold,
            "p95_threshold_s": threshold,
        })

    result = {"mission_id": mission_id, "legs": legs, "transitions": transitions}
    await cache_set(cache_key, result, ttl=30)
    return result
