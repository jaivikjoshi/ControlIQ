-- ControlIQ: Anomaly and Bottleneck Tables

CREATE TABLE IF NOT EXISTS anomalies (
    anomaly_id          UUID            PRIMARY KEY DEFAULT uuid_generate_v4(),
    detected_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    drone_id            TEXT            NOT NULL,
    mission_id          TEXT,
    signal              TEXT            NOT NULL,   -- e.g. 'battery_pct', 'ingestion_latency_ms'
    severity            anomaly_severity NOT NULL DEFAULT 'MEDIUM',
    score               REAL,                       -- Z-score or IQR magnitude
    value               REAL,                       -- actual signal value at detection
    threshold           REAL,                       -- threshold that was breached
    context             JSONB           DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_anomalies_drone_time
    ON anomalies (drone_id, detected_at DESC);
CREATE INDEX IF NOT EXISTS idx_anomalies_severity
    ON anomalies (severity, detected_at DESC);
CREATE INDEX IF NOT EXISTS idx_anomalies_signal
    ON anomalies (signal, detected_at DESC);

-- ─── Mission bottleneck analysis ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS mission_leg_timings (
    id                  BIGSERIAL       PRIMARY KEY,
    mission_id          TEXT            NOT NULL,
    drone_id            TEXT            NOT NULL,
    leg_name            TEXT            NOT NULL,   -- e.g. 'TAKEOFF→CRUISE'
    started_at          TIMESTAMPTZ,
    ended_at            TIMESTAMPTZ,
    duration_s          REAL,
    is_bottleneck       BOOLEAN         DEFAULT FALSE,
    p95_threshold_s     REAL
);

CREATE INDEX IF NOT EXISTS idx_mlt_mission
    ON mission_leg_timings (mission_id);
CREATE INDEX IF NOT EXISTS idx_mlt_bottleneck
    ON mission_leg_timings (is_bottleneck, started_at DESC);

-- ─── Optimizer run results ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS optimizer_runs (
    run_id              UUID            PRIMARY KEY DEFAULT uuid_generate_v4(),
    ran_at              TIMESTAMPTZ     DEFAULT NOW(),
    missions_scheduled  INTEGER,
    late_dispatches_before INTEGER,
    late_dispatches_after  INTEGER,
    avg_dispatch_delay_s_before REAL,
    avg_dispatch_delay_s_after  REAL,
    efficiency_gain_pct REAL,
    schedule            JSONB           DEFAULT '[]'
);
