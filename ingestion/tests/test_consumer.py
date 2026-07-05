"""Tests for ingestion DB and event parsing."""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ingestion.consumer import _parse_event


class TestParseEvent:
    def test_parses_valid_event(self):
        now = datetime.now(timezone.utc)
        raw = json.dumps({
            "event_id": "abc-123",
            "drone_id": "drone-001",
            "time": now.isoformat(),
            "battery_pct": 75.0,
            "mission_state": "CRUISE",
        }).encode()
        result = _parse_event(raw)
        assert result is not None
        assert result["drone_id"] == "drone-001"
        assert "ingestion_latency_ms" in result
        assert result["ingestion_latency_ms"] >= 0

    def test_computes_latency(self):
        past = datetime.now(timezone.utc) - timedelta(milliseconds=200)
        raw = json.dumps({
            "drone_id": "d",
            "time": past.isoformat(),
        }).encode()
        result = _parse_event(raw)
        assert result["ingestion_latency_ms"] >= 200

    def test_returns_none_on_invalid_json(self):
        result = _parse_event(b"not json {{{{")
        assert result is None

    def test_missing_time_gets_filled(self):
        raw = json.dumps({"drone_id": "d", "battery_pct": 50}).encode()
        result = _parse_event(raw)
        assert result is not None
        assert isinstance(result["time"], datetime)
