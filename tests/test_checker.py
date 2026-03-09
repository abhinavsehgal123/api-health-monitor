"""Tests for the async health checker."""

import pytest
import httpx
import respx

from src.checker import HealthChecker
from src.models import EndpointConfig, EndpointStatus
from src.storage import HealthStore


@pytest.fixture
def store(tmp_path):
    s = HealthStore(tmp_path / "test.db")
    yield s
    s.close()


@pytest.fixture
def checker(store):
    return HealthChecker(store, timeout=5.0)


@pytest.fixture
def endpoint():
    return EndpointConfig(
        name="test-api",
        url="https://api.example.com/health",
        timeout_seconds=5.0,
    )


class TestHealthChecker:
    @respx.mock
    async def test_successful_check(self, checker, endpoint):
        respx.get("https://api.example.com/health").mock(
            return_value=httpx.Response(200)
        )
        result = await checker.check_endpoint(endpoint)
        assert result.is_success is True
        assert result.status_code == 200
        assert result.latency_ms is not None
        assert result.latency_ms > 0
        await checker.close()

    @respx.mock
    async def test_unexpected_status_code(self, checker, endpoint):
        respx.get("https://api.example.com/health").mock(
            return_value=httpx.Response(503)
        )
        result = await checker.check_endpoint(endpoint)
        assert result.is_success is False
        assert result.status_code == 503
        assert "Expected 200, got 503" in result.error
        await checker.close()

    @respx.mock
    async def test_timeout(self, checker, endpoint):
        respx.get("https://api.example.com/health").mock(
            side_effect=httpx.ReadTimeout("timed out")
        )
        result = await checker.check_endpoint(endpoint)
        assert result.is_success is False
        assert result.error == "Timeout"
        await checker.close()

    @respx.mock
    async def test_connection_error(self, checker, endpoint):
        respx.get("https://api.example.com/health").mock(
            side_effect=httpx.ConnectError("refused")
        )
        result = await checker.check_endpoint(endpoint)
        assert result.is_success is False
        assert "Connection error" in result.error
        await checker.close()

    @respx.mock
    async def test_result_saved_to_store(self, checker, endpoint, store):
        respx.get("https://api.example.com/health").mock(
            return_value=httpx.Response(200)
        )
        await checker.check_endpoint(endpoint)
        checks = store.get_recent_checks("test-api")
        assert len(checks) == 1
        await checker.close()

    @respx.mock
    async def test_state_updated_after_check(self, checker, endpoint, store):
        respx.get("https://api.example.com/health").mock(
            return_value=httpx.Response(200)
        )
        await checker.check_endpoint(endpoint)
        state = store.get_or_create_state("test-api", str(endpoint.url))
        assert state.total_checks == 1
        assert state.current_status == EndpointStatus.HEALTHY
        await checker.close()

    @respx.mock
    async def test_check_all_concurrent(self, checker, store):
        endpoints = [
            EndpointConfig(name="api-a", url="https://a.example.com"),
            EndpointConfig(name="api-b", url="https://b.example.com"),
            EndpointConfig(name="api-c", url="https://c.example.com"),
        ]
        respx.get("https://a.example.com").mock(return_value=httpx.Response(200))
        respx.get("https://b.example.com").mock(return_value=httpx.Response(200))
        respx.get("https://c.example.com").mock(return_value=httpx.Response(500))

        results = await checker.check_all(endpoints)
        assert len(results) == 3
        assert results[0].is_success is True
        assert results[1].is_success is True
        assert results[2].is_success is False
        await checker.close()

    @respx.mock
    async def test_custom_expected_status(self, checker, store):
        endpoint = EndpointConfig(
            name="no-content",
            url="https://api.example.com/ping",
            expected_status=204,
        )
        respx.get("https://api.example.com/ping").mock(
            return_value=httpx.Response(204)
        )
        result = await checker.check_endpoint(endpoint)
        assert result.is_success is True
        await checker.close()
