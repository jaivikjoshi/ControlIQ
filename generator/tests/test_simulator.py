"""Tests for DroneSimulator state machine and distributions."""
from __future__ import annotations

import pytest

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from generator.simulator import DroneSimulator
from generator.distributions import battery_drain, add_gps_noise, should_inject_fault


class TestBatteryDrain:
    def test_cruise_drains_more_than_idle(self):
        idle_drain = battery_drain("IDLE", 1.0, 100.0)
        cruise_drain = battery_drain("CRUISE", 1.0, 100.0)
        assert idle_drain > cruise_drain  # idle has lower drain, so result is higher

    def test_battery_never_goes_below_zero(self):
        result = battery_drain("FAULT", 1000.0, 5.0)
        assert result >= 0.0

    def test_landed_no_drain(self):
        result = battery_drain("LANDED", 10.0, 50.0)
        assert abs(result - 50.0) < 1.0  # noise only


class TestGPSNoise:
    def test_noise_is_small(self):
        lat, lon = 37.75, -122.45
        for _ in range(100):
            nlat, nlon = add_gps_noise(lat, lon)
            assert abs(nlat - lat) < 0.001
            assert abs(nlon - lon) < 0.001


class TestDroneSimulator:
    def test_initial_state(self):
        d = DroneSimulator("drone-test")
        assert d.mission_state == "IDLE"
        assert 80 <= d.battery_pct <= 100

    def test_tick_returns_required_fields(self):
        d = DroneSimulator("drone-test")
        event = d.tick(0.1)
        for key in ("drone_id", "mission_state", "battery_pct", "lat", "lon"):
            assert key in event

    def test_battery_decreases_over_time(self):
        d = DroneSimulator("drone-test")
        d.mission_state = "CRUISE"
        initial = d.battery_pct
        for _ in range(100):
            d.tick(1.0)
        assert d.battery_pct < initial

    def test_rtl_triggered_at_low_battery(self):
        d = DroneSimulator("drone-test")
        d.mission_state = "CRUISE"
        d.battery_pct = 15.0
        d.tick(0.1)
        assert d.mission_state == "RTL"

    def test_fault_transitions_to_aborted(self):
        d = DroneSimulator("drone-test")
        d._transition("FAULT")
        d._state_dwell = 0.0  # force immediate transition
        d.tick(1.0)
        assert d.mission_state == "ABORTED"

    def test_state_machine_full_cycle(self):
        """Drone should eventually land after many ticks."""
        d = DroneSimulator("drone-test")
        d.battery_pct = 50.0
        states_seen = set()
        for _ in range(5000):
            event = d.tick(0.5)
            states_seen.add(event["mission_state"])
            if event["mission_state"] == "LANDED":
                break
        assert "LANDED" in states_seen
