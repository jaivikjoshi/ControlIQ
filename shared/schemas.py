"""Shared Pydantic schemas used by generator, ingestion, analytics, and API."""
from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class MissionState(str, Enum):
    IDLE = "IDLE"
    TAKEOFF = "TAKEOFF"
    CRUISE = "CRUISE"
    HOVER = "HOVER"
    RTL = "RTL"
    LANDED = "LANDED"
    FAULT = "FAULT"
    ABORTED = "ABORTED"


class AnomalySeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class MissionStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    ABORTED = "ABORTED"


class TelemetryEvent(BaseModel):
    """A single telemetry snapshot from a drone."""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    time: datetime = Field(default_factory=datetime.utcnow)
    drone_id: str
    mission_id: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    alt_m: Optional[float] = None
    battery_pct: Optional[float] = Field(None, ge=0, le=100)
    velocity_ms: Optional[float] = Field(None, ge=0)
    heading_deg: Optional[float] = Field(None, ge=0, le=360)
    mission_state: MissionState = MissionState.IDLE
    cpu_pct: Optional[float] = Field(None, ge=0, le=100)
    temp_c: Optional[float] = None
    signal_rssi_db: Optional[float] = None
    ingestion_latency_ms: Optional[float] = None
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("battery_pct", mode="before")
    @classmethod
    def clamp_battery(cls, v: Any) -> Any:
        if v is not None:
            return max(0.0, min(100.0, float(v)))
        return v

    class Config:
        json_encoders = {datetime: lambda dt: dt.isoformat()}


class AnomalyRecord(BaseModel):
    anomaly_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    detected_at: datetime = Field(default_factory=datetime.utcnow)
    drone_id: str
    mission_id: Optional[str] = None
    signal: str
    severity: AnomalySeverity = AnomalySeverity.MEDIUM
    score: Optional[float] = None
    value: Optional[float] = None
    threshold: Optional[float] = None
    context: dict[str, Any] = Field(default_factory=dict)


class MissionRecord(BaseModel):
    mission_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    drone_id: str
    status: MissionStatus = MissionStatus.SCHEDULED
    scheduled_at: datetime = Field(default_factory=datetime.utcnow)
    dispatched_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    estimated_duration_s: Optional[int] = None
    actual_duration_s: Optional[int] = None
    route_waypoints: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class FleetHealthSummary(BaseModel):
    drone_id: str
    last_seen: Optional[datetime]
    mission_state: MissionState
    battery_pct: Optional[float]
    signal_rssi_db: Optional[float]
    cpu_pct: Optional[float]
    anomaly_count_1h: int = 0
    readiness_score: float = Field(ge=0, le=1)


class LatencyMetrics(BaseModel):
    window_start: datetime
    window_end: datetime
    event_count: int
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    max_latency_ms: float
