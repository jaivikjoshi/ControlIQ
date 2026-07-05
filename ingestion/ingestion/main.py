"""FastAPI ingestion service — HTTP endpoint + MQTT consumer."""
from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from prometheus_client import (
    Counter,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST,
)

from .consumer import run_consumer
from .db import batch_upsert, close_pool, get_pool
from .otel import setup_otel

logger = logging.getLogger(__name__)

# Prometheus metrics
HTTP_REQUESTS = Counter("ingestion_http_requests_total", "HTTP requests", ["method", "path", "status"])
HTTP_LATENCY = Histogram("ingestion_http_latency_seconds", "HTTP request latency", ["path"])
EVENTS_HTTP = Counter("ingestion_events_http_total", "Events ingested via HTTP")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_otel("ingestion")
    # Start MQTT consumer as background task
    consumer_task = asyncio.create_task(run_consumer())
    logger.info("Ingestion service started.")
    yield
    consumer_task.cancel()
    try:
        await consumer_task
    except asyncio.CancelledError:
        pass
    await close_pool()
    logger.info("Ingestion service stopped.")


app = FastAPI(
    title="ControlIQ Ingestion API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    t0 = time.monotonic()
    response = await call_next(request)
    elapsed = time.monotonic() - t0
    path = request.url.path
    HTTP_REQUESTS.labels(request.method, path, response.status_code).inc()
    HTTP_LATENCY.labels(path).observe(elapsed)
    return response


class EventBatch(BaseModel):
    events: list[dict[str, Any]]


@app.post("/ingest", status_code=status.HTTP_202_ACCEPTED)
async def ingest_events(batch: EventBatch):
    """HTTP fallback ingestion endpoint (MQTT is primary path)."""
    if not batch.events:
        raise HTTPException(status_code=400, detail="Empty event batch")
    if len(batch.events) > 10_000:
        raise HTTPException(status_code=413, detail="Batch too large (max 10000)")

    now = datetime.now(timezone.utc)
    for ev in batch.events:
        if "time" not in ev:
            ev["time"] = now
        elif isinstance(ev["time"], str):
            ev["time"] = datetime.fromisoformat(ev["time"].replace("Z", "+00:00"))
        if "ingestion_latency_ms" not in ev and isinstance(ev.get("time"), datetime):
            ev["ingestion_latency_ms"] = (now - ev["time"]).total_seconds() * 1000

    pool = await get_pool()
    await batch_upsert(pool, batch.events)
    EVENTS_HTTP.inc(len(batch.events))
    return {"accepted": len(batch.events)}


@app.get("/health")
async def health():
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.fetchval("SELECT 1")
    return {"status": "ok", "service": "ingestion"}


@app.get("/metrics")
async def prometheus_metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
