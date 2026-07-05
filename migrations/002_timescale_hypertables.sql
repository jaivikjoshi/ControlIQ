-- ControlIQ: TimescaleDB Hypertables + Compression
-- Requires TimescaleDB extension (pre-loaded in the Docker image)

CREATE EXTENSION IF NOT EXISTS timescaledb;

-- Convert telemetry_events to hypertable (7-day chunks)
SELECT create_hypertable(
    'telemetry_events',
    'time',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE
);

-- Enable compression (compress chunks older than 1 day)
ALTER TABLE telemetry_events SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'drone_id',
    timescaledb.compress_orderby   = 'time DESC'
);

SELECT add_compression_policy('telemetry_events', INTERVAL '1 day', if_not_exists => TRUE);

-- ─── Continuous Aggregates ─────────────────────────────────────────────────

-- 1-minute battery aggregates per drone
CREATE MATERIALIZED VIEW IF NOT EXISTS battery_1m
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 minute', time)   AS bucket,
    drone_id,
    AVG(battery_pct)                AS avg_battery,
    MIN(battery_pct)                AS min_battery,
    MAX(battery_pct)                AS max_battery,
    COUNT(*)                        AS event_count
FROM telemetry_events
GROUP BY bucket, drone_id
WITH NO DATA;

SELECT add_continuous_aggregate_policy('battery_1m',
    start_offset => INTERVAL '1 hour',
    end_offset   => INTERVAL '1 minute',
    schedule_interval => INTERVAL '1 minute',
    if_not_exists => TRUE
);

-- 1-minute ingestion latency aggregates
CREATE MATERIALIZED VIEW IF NOT EXISTS latency_1m
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 minute', time)   AS bucket,
    COUNT(*)                        AS events_ingested,
    AVG(ingestion_latency_ms)       AS avg_latency_ms,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY ingestion_latency_ms) AS p95_latency_ms,
    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY ingestion_latency_ms) AS p99_latency_ms,
    MAX(ingestion_latency_ms)       AS max_latency_ms
FROM telemetry_events
WHERE ingestion_latency_ms IS NOT NULL
GROUP BY bucket
WITH NO DATA;

SELECT add_continuous_aggregate_policy('latency_1m',
    start_offset => INTERVAL '1 hour',
    end_offset   => INTERVAL '1 minute',
    schedule_interval => INTERVAL '1 minute',
    if_not_exists => TRUE
);

-- 5-minute fleet state summary
CREATE MATERIALIZED VIEW IF NOT EXISTS fleet_state_5m
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('5 minutes', time)  AS bucket,
    drone_id,
    mission_state,
    COUNT(*)                        AS state_count,
    AVG(cpu_pct)                    AS avg_cpu,
    AVG(temp_c)                     AS avg_temp,
    AVG(signal_rssi_db)             AS avg_rssi
FROM telemetry_events
GROUP BY bucket, drone_id, mission_state
WITH NO DATA;

SELECT add_continuous_aggregate_policy('fleet_state_5m',
    start_offset => INTERVAL '2 hours',
    end_offset   => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '5 minutes',
    if_not_exists => TRUE
);
