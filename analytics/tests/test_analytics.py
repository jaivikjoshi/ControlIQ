"""Tests for anomaly detection and optimizer."""
from __future__ import annotations

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from datetime import datetime, timezone, timedelta
import pytest

from analytics.anomaly import detect_anomalies, detect_mission_stall, _zscore, _iqr_scores
from analytics.optimizer import DroneState, PendingMission, greedy_schedule, DISPATCH_GRACE_PERIOD_S
from analytics.bottleneck import compute_leg_timings, fleet_bottleneck_summary


class TestZScore:
    def test_normal_values_have_low_scores(self):
        values = [10.0, 10.1, 9.9, 10.2, 9.8] * 10
        scores = _zscore(values)
        assert all(abs(s) < 2.0 for s in scores)

    def test_outlier_has_high_score(self):
        values = [10.0] * 20 + [50.0]
        scores = _zscore(values)
        assert abs(scores[-1]) > 3.0


class TestIQRScores:
    def test_no_outliers_returns_zeros(self):
        values = list(range(1, 21))
        scores = _iqr_scores(values)
        assert all(s == 0.0 for s in scores)

    def test_extreme_outlier_detected(self):
        values = [5.0] * 20 + [500.0]
        scores = _iqr_scores(values)
        assert scores[-1] > 0


class TestDetectAnomalies:
    def test_returns_empty_for_small_window(self):
        result = detect_anomalies("drone-0", "cpu_pct", [50.0, 51.0], [], None)
        assert result == []

    def test_detects_cpu_spike(self):
        base = [30.0] * 20
        spike = base + [99.0, 98.0, 97.0]
        timestamps = [datetime.now(timezone.utc)] * len(spike)
        anomalies = detect_anomalies("drone-0", "cpu_pct", spike, timestamps, None)
        assert len(anomalies) > 0
        for a in anomalies:
            assert a["signal"] == "cpu_pct"
            assert a["severity"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL")


class TestMissionStall:
    def test_no_stall_in_normal_state(self):
        result = detect_mission_stall("drone-0", None, "CRUISE", 30.0)
        assert result is None

    def test_stall_detected_after_threshold(self):
        result = detect_mission_stall("drone-0", None, "CRUISE", 120.0)
        assert result is not None
        assert result["signal"] == "mission_stall"
        assert result["severity"] == "HIGH"

    def test_no_stall_for_terminal_states(self):
        for state in ("IDLE", "LANDED", "ABORTED"):
            result = detect_mission_stall("drone-0", None, state, 999.0)
            assert result is None


class TestGreedyScheduler:
    def _make_drone(self, did, battery, state="IDLE"):
        return DroneState(
            drone_id=did,
            battery_pct=battery,
            last_mission_completed_at=None,
            current_state=state,
        )

    def _make_mission(self, mid, offset_s=0):
        scheduled = datetime.now(timezone.utc) - timedelta(seconds=offset_s)
        return PendingMission(mission_id=mid, scheduled_at=scheduled, estimated_duration_s=300)

    def test_assigns_missions_to_available_drones(self):
        drones = [self._make_drone(f"d-{i}", 80) for i in range(3)]
        missions = [self._make_mission(f"m-{i}") for i in range(3)]
        result = greedy_schedule(drones, missions)
        assigned = [a for a in result["schedule"] if a["drone_id"] is not None]
        assert len(assigned) == 3

    def test_skips_low_battery_drones(self):
        drones = [self._make_drone("d-0", 10)]  # below threshold
        missions = [self._make_mission("m-0")]
        result = greedy_schedule(drones, missions)
        assert result["schedule"][0]["drone_id"] is None

    def test_reduces_late_dispatches(self):
        drones = [self._make_drone(f"d-{i}", 90) for i in range(10)]
        # All missions are already late (scheduled 5 min ago)
        missions = [
            self._make_mission(f"m-{i}", offset_s=DISPATCH_GRACE_PERIOD_S + 60)
            for i in range(5)
        ]
        result = greedy_schedule(drones, missions)
        # Baseline and after should both show late dispatches
        # but all should be assigned to drones (not pending)
        assigned = [a for a in result["schedule"] if a["drone_id"] is not None]
        assert len(assigned) == 5


class TestBottleneck:
    def test_computes_leg_durations(self):
        now = datetime.now(timezone.utc)
        transitions = [
            {"state": "IDLE", "time": now},
            {"state": "TAKEOFF", "time": now + timedelta(seconds=30)},
            {"state": "CRUISE", "time": now + timedelta(seconds=60)},
        ]
        legs = compute_leg_timings(transitions)
        assert len(legs) == 2
        assert legs[0]["leg_name"] == "IDLE→TAKEOFF"
        assert abs(legs[0]["duration_s"] - 30.0) < 0.1

    def test_flags_bottleneck_over_threshold(self):
        now = datetime.now(timezone.utc)
        transitions = [
            {"state": "IDLE", "time": now},
            {"state": "TAKEOFF", "time": now + timedelta(seconds=200)},  # > 60s threshold
        ]
        legs = compute_leg_timings(transitions)
        assert legs[0]["is_bottleneck"] is True
