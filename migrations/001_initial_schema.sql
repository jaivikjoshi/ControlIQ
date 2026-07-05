-- ControlIQ: Initial Schema
-- Run order: 001 → 002 → 003

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Mission state enum
CREATE TYPE mission_state AS ENUM (
    'IDLE', 'TAKEOFF', 'CRUISE', 'HOVER', 'RTL', 'LANDED', 'FAULT', 'ABORTED'
);

CREATE TYPE anomaly_severity AS ENUM ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL');
CREATE TYPE mission_status AS ENUM ('SCHEDULED', 'ACTIVE', 'COMPLETED', 'FAILED', 'ABORTED');

-- ─── Core telemetry table (will become hypertable in 002) ──────────────────
CREATE TABLE IF NOT EXISTS telemetry_events (
    event_id            UUID            NOT NULL DEFAULT uuid_generate_v4(),
    time                TIMESTAMPTZ     NOT NULL,
    drone_id            TEXT            NOT NULL,
    mission_id          TEXT,
    lat                 DOUBLE PRECISION,
    lon                 DOUBLE PRECISION,
    alt_m               DOUBLE PRECISION,
    battery_pct         REAL,
    velocity_ms         REAL,
    heading_deg         REAL,
    mission_state       mission_state   DEFAULT 'IDLE',
    cpu_pct             REAL,
    temp_c              REAL,
    signal_rssi_db      REAL,
    ingestion_latency_ms REAL,
    payload             JSONB           DEFAULT '{}',
    PRIMARY KEY (event_id, time)
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_te_drone_time
    ON telemetry_events (drone_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_te_mission
    ON telemetry_events (mission_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_te_state
    ON telemetry_events (mission_state, time DESC);

-- ─── Missions ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS missions (
    mission_id          UUID            PRIMARY KEY DEFAULT uuid_generate_v4(),
    drone_id            TEXT            NOT NULL,
    status              mission_status  DEFAULT 'SCHEDULED',
    scheduled_at        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    dispatched_at       TIMESTAMPTZ,
    completed_at        TIMESTAMPTZ,
    estimated_duration_s INTEGER,
    actual_duration_s   INTEGER,
    route_waypoints     JSONB           DEFAULT '[]',
    metadata            JSONB           DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_missions_drone
    ON missions (drone_id, scheduled_at DESC);
CREATE INDEX IF NOT EXISTS idx_missions_status
    ON missions (status, scheduled_at DESC);

-- ─── Fleet registry ────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS drones (
    drone_id            TEXT            PRIMARY KEY,
    model               TEXT            DEFAULT 'ControlIQ-X1',
    registered_at       TIMESTAMPTZ     DEFAULT NOW(),
    last_seen           TIMESTAMPTZ,
    home_lat            DOUBLE PRECISION,
    home_lon            DOUBLE PRECISION,
    metadata            JSONB           DEFAULT '{}'
);

-- ─── Dead-letter queue for failed ingestion ────────────────────────────────
CREATE TABLE IF NOT EXISTS dead_letter_events (
    id                  BIGSERIAL       PRIMARY KEY,
    received_at         TIMESTAMPTZ     DEFAULT NOW(),
    raw_payload         JSONB           NOT NULL,
    error_message       TEXT,
    retry_count         INTEGER         DEFAULT 0
);
