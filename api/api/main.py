"""ControlIQ Query API — FastAPI application."""
from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

from .db import close_pool, get_pool
from .routers import anomalies, fleet, metrics, missions, telemetry

logger = logging.getLogger(__name__)

HTTP_REQUESTS = Counter("api_requests_total", "API requests", ["method", "path", "status"])
HTTP_LATENCY = Histogram("api_latency_seconds", "API latency", ["path"],
                         buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 0.7, 1.0, 2.0, 5.0])


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    logger.info("API service started.")
    yield
    await close_pool()
    logger.info("API service stopped.")


app = FastAPI(
    title="ControlIQ Robotics Telemetry API",
    description=(
        "Production robotics telemetry platform for Jaivik Joshi. "
        "Ingests drone fleet events, detects anomalies, and surfaces "
        "latency/reliability metrics for Skydio-style autonomous systems."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = os.getenv("API_CORS_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins + ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    t0 = time.monotonic()
    response = await call_next(request)
    elapsed = time.monotonic() - t0
    path = request.url.path.rstrip("/") or "/"
    HTTP_REQUESTS.labels(request.method, path, response.status_code).inc()
    HTTP_LATENCY.labels(path).observe(elapsed)
    return response


# Register routers
app.include_router(fleet.router)
app.include_router(telemetry.router)
app.include_router(anomalies.router)
app.include_router(missions.router)
app.include_router(metrics.router)


@app.get("/health", tags=["infra"])
async def health():
    pool = await get_pool()
    async with pool.acquire() as conn:
        count = await conn.fetchval("SELECT COUNT(*) FROM telemetry_events")
    return {"status": "ok", "total_events": count}


@app.get("/metrics", include_in_schema=False)
async def prometheus_metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/", include_in_schema=False)
async def root():
    return {
        "project": "ControlIQ — Robotics Telemetry + Optimization Platform",
        "author": "Jaivik Joshi",
        "docs": "/docs",
        "health": "/health",
    }
