"""Tests for the storage layer."""

import tempfile
from pathlib import Path

import pytest

from src.models import EndpointState, EndpointStatus, HealthCheckResult
from src.storage import HealthStore


@pytest.fixture
def store(tmp_path):
    db_path = tmp_path / "test.db"
    s = HealthStore(db_path)
    yield s
    s.close()


class TestHealthStore:
    def test_save_and_retrieve_check(self, store):
        result = HealthCheckResult(
            endpoint_name="test",
            url="https://example.com",
            status_code=200,
            latency_ms=42.5,
            is_success=True,
        )
        store.save_check(result)

        checks = store.get_recent_checks("test")
        assert len(checks) == 1
        assert checks.iloc[0]["endpoint_name"] == "test"
        assert checks.iloc[0]["latency_ms"] == 42.5
        assert checks.iloc[0]["is_success"] == 1

    def test_save_multiple_checks(self, store):
        for i in range(5):
            store.save_check(HealthCheckResult(
                endpoint_name="test",
                url="https://example.com",
                status_code=200,
                latency_ms=float(i * 10),
                is_success=True,
            ))

        checks = store.get_recent_checks("test")
        assert len(checks) == 5

    def test_get_recent_checks_limit(self, store):
        for i in range(10):
            store.save_check(HealthCheckResult(
                endpoint_name="test",
                url="https://example.com",
                is_success=True,
                status_code=200,
                latency_ms=50.0,
            ))

        checks = store.get_recent_checks("test", limit=3)
        assert len(checks) == 3

    def test_get_or_create_state_new(self, store):
        state = store.get_or_create_state("new-endpoint", "https://example.com")
        assert state.name == "new-endpoint"
        assert state.current_status == EndpointStatus.UNKNOWN
        assert state.total_checks == 0

    def test_save_and_load_state(self, store):
        state = EndpointState(
            name="test",
            url="https://example.com",
            current_status=EndpointStatus.HEALTHY,
            total_checks=10,
            total_successes=9,
            total_failures=1,
            uptime_pct=90.0,
        )
        store.save_state(state)

        # Clear cache to force reload from DB
        store._states.clear()
        loaded = store.get_or_create_state("test", "https://example.com")
        assert loaded.current_status == EndpointStatus.HEALTHY
        assert loaded.total_checks == 10
        assert loaded.uptime_pct == 90.0

    def test_get_all_states(self, store):
        for name in ["api-a", "api-b", "api-c"]:
            state = EndpointState(name=name, url=f"https://{name}.com")
            store.save_state(state)

        states = store.get_all_states()
        assert len(states) == 3

    def test_filter_checks_by_endpoint(self, store):
        for name in ["api-a", "api-b"]:
            store.save_check(HealthCheckResult(
                endpoint_name=name,
                url=f"https://{name}.com",
                is_success=True,
                status_code=200,
                latency_ms=50.0,
            ))

        a_checks = store.get_recent_checks("api-a")
        assert len(a_checks) == 1
        assert a_checks.iloc[0]["endpoint_name"] == "api-a"

    def test_get_latency_series(self, store):
        for i in range(5):
            store.save_check(HealthCheckResult(
                endpoint_name="test",
                url="https://example.com",
                status_code=200,
                latency_ms=float(50 + i),
                is_success=True,
            ))
        # Failed check should not appear in latency series
        store.save_check(HealthCheckResult(
            endpoint_name="test",
            url="https://example.com",
            is_success=False,
            error="fail",
        ))

        series = store.get_latency_series("test")
        assert len(series) == 5
