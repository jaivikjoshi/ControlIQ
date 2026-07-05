"""MQTT → DB consumer with batching, retry, and OTel instrumentation."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Any

import aiomqtt
from opentelemetry import metrics, trace

from .db import batch_upsert, get_pool, write_dead_letter

logger = logging.getLogger(__name__)

BATCH_SIZE = 500
BATCH_FLUSH_INTERVAL_S = 1.0
MAX_RETRY_ATTEMPTS = 5
RETRY_BASE_DELAY_S = 0.5

tracer = trace.get_tracer("ingestion.consumer")
meter = metrics.get_meter("ingestion.consumer")

events_ingested = meter.create_counter(
    "ingestion.events_ingested",
    description="Total events successfully written to DB",
)
events_failed = meter.create_counter(
    "ingestion.events_failed",
    description="Events that failed after retries",
)
batch_duration = meter.create_histogram(
    "ingestion.batch_duration_ms",
    description="Time to write a batch to DB (ms)",
)
latency_hist = meter.create_histogram(
    "ingestion.event_latency_ms",
    description="End-to-end latency from event time to DB write (ms)",
)


def _parse_event(raw: bytes) -> dict[str, Any] | None:
    try:
        data = json.loads(raw)
        # Compute ingestion latency
        event_time_str = data.get("time")
        if event_time_str:
            event_time = datetime.fromisoformat(
                event_time_str.replace("Z", "+00:00")
            )
            now = datetime.now(timezone.utc)
            data["ingestion_latency_ms"] = (
                now - event_time
            ).total_seconds() * 1000
            data["time"] = event_time
        else:
            data["time"] = datetime.now(timezone.utc)
        return data
    except Exception as exc:
        logger.warning("Failed to parse event: %s — %s", exc, raw[:200])
        return None


async def _flush_batch(pool, batch: list[dict]) -> bool:
    for attempt in range(1, MAX_RETRY_ATTEMPTS + 1):
        try:
            t0 = time.monotonic()
            with tracer.start_as_current_span("ingestion.batch_write") as span:
                span.set_attribute("batch.size", len(batch))
                await batch_upsert(pool, batch)

            elapsed_ms = (time.monotonic() - t0) * 1000
            batch_duration.record(elapsed_ms)
            events_ingested.add(len(batch))

            # Record per-event latency
            for ev in batch:
                lat = ev.get("ingestion_latency_ms")
                if lat is not None:
                    latency_hist.record(lat)

            return True
        except Exception as exc:
            delay = RETRY_BASE_DELAY_S * (2 ** (attempt - 1))
            logger.warning(
                "Batch write attempt %d/%d failed: %s — retrying in %.1fs",
                attempt, MAX_RETRY_ATTEMPTS, exc, delay,
            )
            if attempt < MAX_RETRY_ATTEMPTS:
                await asyncio.sleep(delay)

    return False


async def run_consumer():
    mqtt_host = os.getenv("MQTT_HOST", "localhost")
    mqtt_port = int(os.getenv("MQTT_PORT", "1883"))

    pool = await get_pool()
    batch: list[dict] = []
    last_flush = time.monotonic()

    logger.info("Starting MQTT consumer on %s:%s", mqtt_host, mqtt_port)

    while True:
        try:
            async with aiomqtt.Client(hostname=mqtt_host, port=mqtt_port) as client:
                await client.subscribe("telemetry/#", qos=1)
                logger.info("Subscribed to telemetry/#")

                async for message in client.messages:
                    event = _parse_event(message.payload)
                    if event:
                        batch.append(event)

                    now = time.monotonic()
                    should_flush = (
                        len(batch) >= BATCH_SIZE
                        or (batch and now - last_flush >= BATCH_FLUSH_INTERVAL_S)
                    )

                    if should_flush:
                        current_batch = batch[:]
                        batch.clear()
                        last_flush = now

                        success = await _flush_batch(pool, current_batch)
                        if not success:
                            events_failed.add(len(current_batch))
                            for ev in current_batch:
                                await write_dead_letter(
                                    pool,
                                    json.dumps(ev, default=str),
                                    "max retries exceeded",
                                )

        except aiomqtt.MqttError as exc:
            logger.error("MQTT error: %s — reconnecting in 5s", exc)
            await asyncio.sleep(5)
        except Exception as exc:
            logger.exception("Unexpected consumer error: %s", exc)
            await asyncio.sleep(5)
