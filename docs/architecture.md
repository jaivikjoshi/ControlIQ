# Architecture: ControlIQ Robotics Telemetry Platform

## System Diagram

```
                          ┌─────────────────────────────┐
                          │      generator service       │
                          │                             │
                          │  DroneSimulator × 50        │
                          │  ├── state machine           │
                          │  ├── battery decay           │
                          │  ├── GPS noise model         │
                          │  └── fault injection         │
                          │                             │
                          │  MQTTPublisher (paho)        │
                          │  QoS 1, topic: telemetry/{id}│
                          └─────────────┬───────────────┘
                                        │ MQTT
                                        ▼
                          ┌─────────────────────────────┐
                          │   Mosquitto (Eclipse MQTT 2) │
                          │   broker/mosquitto.conf       │
                          │   Port 1883                  │
                          └─────────────┬───────────────┘
                                        │ subscribe telemetry/#
                                        ▼
          ┌──────────────────────────────────────────────┐
          │              ingestion service               │
          │                                              │
          │  aiomqtt subscriber (asyncio)                │
          │  ├── _parse_event()                          │
          │  │   └── compute ingestion_latency_ms         │
          │  ├── batch buffer (500 events / 1s)           │
          │  ├── asyncpg batch_upsert()                  │
          │  │   └── ON CONFLICT DO NOTHING (event_id)   │
          │  ├── exponential backoff retry (5 attempts)  │
          │  └── dead-letter → Redis queue               │
          │                                              │
          │  FastAPI HTTP /ingest (fallback path)        │
          │  Prometheus /metrics                         │
          │  OTel traces + metrics → otel-collector      │
          └──────────────┬───────────────────────────────┘
                         │ asyncpg
                         ▼
┌────────────────────────────────────────────────────────────────┐
│                  TimescaleDB (PostgreSQL 15)                    │
│                                                                │
│  telemetry_events  (hypertable, 7-day chunks, compressed)     │
│  missions          (mission lifecycle tracking)               │
│  anomalies         (detected signal anomalies)                │
│  mission_leg_timings (bottleneck analysis output)             │
│  optimizer_runs    (scheduler run history)                    │
│  dead_letter_events (failed ingestion payloads)               │
│                                                                │
│  Continuous Aggregates:                                        │
│  ├── battery_1m   (1-min battery stats per drone)             │
│  ├── latency_1m   (1-min p95/p99 ingestion latency)           │
│  └── fleet_state_5m (5-min state summary per drone)           │
└────────────────────────────────────────────────────────────────┘
         │                         │
         │ poll every 30s          │ poll every 120s
         ▼                         ▼
┌─────────────────┐    ┌───────────────────────┐
│ anomaly_worker  │    │  optimizer_worker      │
│                 │    │                        │
│ per signal:     │    │  DroneState[]          │
│ ├── Z-score     │    │  PendingMission[]      │
│ ├── IQR fence   │    │  greedy_schedule()     │
│ └── mission     │    │  ├── sort by priority  │
│     stall check │    │  ├── match to          │
│                 │    │  │   highest-readiness  │
│ writes →        │    │  │   available drone    │
│ anomalies table │    │  └── write optimizer_  │
└─────────────────┘    │      runs table        │
                        └───────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────┐
│                  api service                    │
│                                                 │
│  FastAPI + asyncpg + Redis                      │
│                                                 │
│  GET /fleet/health          (Redis TTL 10s)     │
│  GET /fleet/{id}/status     (Redis TTL 5s)      │
│  GET /telemetry/{id}        (Redis TTL 10s)     │
│  GET /anomalies             (Redis TTL 10s)     │
│  GET /anomalies/summary     (Redis TTL 30s)     │
│  GET /missions              (Redis TTL 10s)     │
│  GET /missions/{id}/bottlenecks                 │
│  GET /metrics/latency       (Redis TTL 15s)     │
│  GET /metrics/throughput    (Redis TTL 15s)     │
│  GET /metrics/summary       (Redis TTL 30s)     │
│  GET /metrics/optimizer                         │
│                                                 │
│  Prometheus /metrics                            │
└──────────────────┬──────────────────────────────┘
                   │
          ┌────────┴─────────┐
          ▼                  ▼
┌──────────────────┐ ┌─────────────────────────────┐
│  React Dashboard  │ │  Observability Stack        │
│                  │ │                             │
│  Vite + TS       │ │  OTel Collector             │
│  Tailwind CSS    │ │  ├── gRPC :4317             │
│  Recharts        │ │  └── → Prometheus exporter  │
│  Leaflet GPS     │ │                             │
│                  │ │  Prometheus :9090           │
│  Pages:          │ │  Grafana :3001              │
│  ├── FleetOverview│ │  ├── Fleet Health dashboard │
│  ├── DroneDetail  │ │  ├── Latency dashboard      │
│  ├── Anomalies   │ │  └── Throughput dashboard   │
│  └── Metrics     │ │                             │
└──────────────────┘ └─────────────────────────────┘
```

## Data Flow — Single Event

1. `DroneSimulator.tick()` produces a dict with physics state
2. `MQTTPublisher.publish()` JSON-encodes and publishes to `telemetry/drone-042`
3. `Mosquitto` delivers to all subscribers (QoS 1 — at-least-once)
4. `ingestion.consumer` receives, parses, computes `ingestion_latency_ms`
5. Event appended to in-memory batch buffer
6. At 500 events OR 1s: `batch_upsert()` runs `executemany` with `ON CONFLICT DO NOTHING`
7. OTel span recorded with batch size + duration
8. Every 30s: `anomaly_worker` queries last 5 min of signals per drone, runs Z-score/IQR detection
9. Every 120s: `optimizer_worker` matches pending missions to available drones
10. API serves queries from TimescaleDB with Redis caching

## Failure Handling

- **MQTT disconnect**: `aiomqtt` reconnects with 5s delay loop
- **DB transient error**: exponential backoff, 5 attempts, then dead-letter to Redis
- **Generator fault**: `should_inject_fault()` probabilistically transitions to FAULT state
- **Low battery auto-RTL**: drones below 20% battery transition to RTL automatically
- **Redis unavailable**: cache operations fail-open (cache miss, query goes to DB)
