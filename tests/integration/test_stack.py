"""
Integration test: verifies the full stack can receive events from the
HTTP ingestion endpoint and read them back via the API.

Requires: docker compose up (timescaledb, redis, ingestion, api) to be running.
Run with: pytest tests/integration/ -v --timeout=30
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

import httpx
import pytest

API_BASE = "http://localhost:8000"
INGEST_BASE = "http://localhost:8001"


@pytest.fixture(scope="module")
def drone_id():
    return f"test-drone-{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def sample_events(drone_id):
    return [
        {
            "event_id": str(uuid.uuid4()),
            "time": datetime.now(timezone.utc).isoformat(),
            "drone_id": drone_id,
            "mission_state": "CRUISE",
            "battery_pct": 75.0 - i * 0.1,
            "cpu_pct": 40.0 + i,
            "temp_c": 35.0,
            "signal_rssi_db": -65.0,
            "lat": 37.75 + i * 0.0001,
            "lon": -122.45,
            "alt_m": 50.0,
        }
        for i in range(50)
    ]


class TestIngestionHTTP:
    def test_health(self):
        r = httpx.get(f"{INGEST_BASE}/health", timeout=5)
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_ingest_batch(self, sample_events):
        r = httpx.post(
            f"{INGEST_BASE}/ingest",
            json={"events": sample_events},
            timeout=10,
        )
        assert r.status_code == 202
        assert r.json()["accepted"] == len(sample_events)

    def test_ingest_empty_batch_rejected(self):
        r = httpx.post(f"{INGEST_BASE}/ingest", json={"events": []}, timeout=5)
        assert r.status_code == 400


class TestAPIEndpoints:
    def test_health(self):
        r = httpx.get(f"{API_BASE}/health", timeout=5)
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert "total_events" in data

    def test_fleet_health(self):
        r = httpx.get(f"{API_BASE}/fleet/health", timeout=5)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_anomaly_list(self):
        r = httpx.get(f"{API_BASE}/anomalies", timeout=5)
        assert r.status_code == 200
        data = r.json()
        assert "items" in data
        assert "total" in data

    def test_metrics_summary(self):
        r = httpx.get(f"{API_BASE}/metrics/summary", timeout=5)
        assert r.status_code == 200
        data = r.json()
        assert "total_events" in data

    def test_drone_events_appear_after_ingest(self, drone_id, sample_events):
        # Wait up to 5s for ingestion to complete
        for _ in range(10):
            r = httpx.get(f"{API_BASE}/fleet/{drone_id}/status", timeout=5)
            if r.status_code == 200 and r.json().get("latest"):
                break
            time.sleep(0.5)
        else:
            pytest.fail("Events did not appear in API within 5 seconds")

    def test_latency_endpoint(self):
        r = httpx.get(f"{API_BASE}/metrics/latency?window=1h", timeout=5)
        assert r.status_code == 200

    def test_throughput_endpoint(self):
        r = httpx.get(f"{API_BASE}/metrics/throughput?window=1h", timeout=5)
        assert r.status_code == 200
