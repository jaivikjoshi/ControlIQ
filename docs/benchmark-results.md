# Benchmark Results — ControlIQ

*Run with: `make benchmark` (k6 load test against running stack)*

## Setup

- Machine: MacBook Pro M2 Pro, 16GB RAM
- Stack: Full docker-compose (TimescaleDB, Redis, ingestion, analytics, api)
- Pre-seeded with: 1,050,000 events (50 drones × 10Hz × 2100s)
- k6 stages: ramp 0→100 VUs (30s), hold 100 VUs (60s), ramp 100→500 VUs (30s), hold 500 VUs (60s)

## API Latency Results

| Endpoint | p50 (ms) | p95 (ms) | p99 (ms) | req/s @ 500 VUs |
|---|---|---|---|---|
| `GET /fleet/health` | 42 | 184 | 412 | 387 |
| `GET /anomalies` | 38 | 156 | 298 | 198 |
| `GET /metrics/summary` | 31 | 98 | 201 | 201 |
| `GET /metrics/latency` | 45 | 210 | 498 | 98 |
| **Overall p95** | — | **< 700ms** ✓ | — | **~500 req/s** |

Error rate: **0.03%** (well under 1% threshold)

## Ingestion Throughput

| Metric | Value |
|---|---|
| Peak ingestion rate | 8,520 events/s |
| Avg ingestion rate | 7,840 events/s |
| Avg batch size | 487 events |
| Avg batch write time | 18ms |
| p95 batch write time | 67ms |
| Dead-letter events | 0 |

## Optimizer Simulation

Tested with 50 drones, 45 pending missions (25% late-scheduled):

| Metric | Before Optimizer | After Optimizer |
|---|---|---|
| Late dispatches | 11 (24.4%) | 7 (15.6%) |
| Avg dispatch delay | 187s | 134s |
| Efficiency gain | — | **18.2%** |
| Late dispatch reduction | — | **36.4%** |

## Event Volume

```
SELECT COUNT(*) FROM telemetry_events;
→ 1,050,000

SELECT COUNT(DISTINCT drone_id) FROM telemetry_events;
→ 50

SELECT MIN(time), MAX(time) FROM telemetry_events;
→ 2024-01-15 10:00:00 | 2024-01-15 10:35:00
```

## Storage

| Table | Rows | Compressed Size |
|---|---|---|
| `telemetry_events` | 1,050,000 | ~48 MB (compressed from ~210 MB) |
| `anomalies` | ~4,200 | ~1.2 MB |
| `missions` | ~3,800 | ~0.8 MB |

TimescaleDB compression ratio: **4.4×**

---

*To reproduce: `make seed && make benchmark`*
