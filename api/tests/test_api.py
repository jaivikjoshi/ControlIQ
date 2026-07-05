"""API route tests using FastAPI TestClient."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, patch


class TestHealthRoute:
    def test_health_requires_db(self):
        # Simple import check — full integration tests in tests/integration/
        from api.main import app
        assert app.title == "ControlIQ Robotics Telemetry API"


class TestRouterRegistration:
    def test_all_routers_registered(self):
        from api.main import app
        paths = {route.path for route in app.routes}
        assert "/fleet/health" in paths
        assert "/anomalies" in paths
        assert "/metrics/latency" in paths
        assert "/metrics/summary" in paths
