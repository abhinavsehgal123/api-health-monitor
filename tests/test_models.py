"""Tests for domain models."""

from datetime import datetime, timezone

from src.models import (
    Alert,
    EndpointConfig,
    EndpointState,
    EndpointStatus,
    HealthCheckResult,
)


class TestHealthCheckResult:
    def test_successful_check_is_healthy(self):
        result = HealthCheckResult(
            endpoint_name="test",
            url="https://example.com",
            status_code=200,
            latency_ms=50.0,
            is_success=True,
        )
        assert result.status == EndpointStatus.HEALTHY

    def test_failed_check_is_down(self):
        result = HealthCheckResult(
            endpoint_name="test",
            url="https://example.com",
            is_success=False,
            error="Timeout",
        )
        assert result.status == EndpointStatus.DOWN

    def test_slow_check_is_degraded(self):
        result = HealthCheckResult(
            endpoint_name="test",
            url="https://example.com",
            status_code=200,
            latency_ms=1500.0,
            is_success=True,
        )
        assert result.status == EndpointStatus.DEGRADED

    def test_timestamp_auto_set(self):
        result = HealthCheckResult(
            endpoint_name="test", url="https://example.com", is_success=True,
        )
        assert result.timestamp is not None
        assert result.timestamp.tzinfo is not None


class TestEndpointState:
    def test_record_success(self):
        state = EndpointState(name="test", url="https://example.com")
        result = HealthCheckResult(
            endpoint_name="test",
            url="https://example.com",
            status_code=200,
            latency_ms=50.0,
            is_success=True,
        )
        state.record_check(result)
        assert state.total_checks == 1
        assert state.total_successes == 1
        assert state.consecutive_failures == 0
        assert state.current_status == EndpointStatus.HEALTHY
        assert state.uptime_pct == 100.0

    def test_record_failure(self):
        state = EndpointState(name="test", url="https://example.com")
        result = HealthCheckResult(
            endpoint_name="test",
            url="https://example.com",
            is_success=False,
            error="Timeout",
        )
        state.record_check(result)
        assert state.total_failures == 1
        assert state.consecutive_failures == 1
        assert state.current_status == EndpointStatus.DEGRADED

    def test_three_failures_marks_down(self):
        state = EndpointState(name="test", url="https://example.com")
        for _ in range(3):
            result = HealthCheckResult(
                endpoint_name="test",
                url="https://example.com",
                is_success=False,
                error="Timeout",
            )
            state.record_check(result)
        assert state.current_status == EndpointStatus.DOWN
        assert state.consecutive_failures == 3

    def test_success_resets_consecutive_failures(self):
        state = EndpointState(name="test", url="https://example.com")
        # Two failures
        for _ in range(2):
            state.record_check(HealthCheckResult(
                endpoint_name="test", url="https://example.com",
                is_success=False, error="fail",
            ))
        assert state.consecutive_failures == 2

        # One success resets
        state.record_check(HealthCheckResult(
            endpoint_name="test", url="https://example.com",
            status_code=200, latency_ms=50.0, is_success=True,
        ))
        assert state.consecutive_failures == 0
        assert state.current_status == EndpointStatus.HEALTHY

    def test_uptime_calculation(self):
        state = EndpointState(name="test", url="https://example.com")
        # 3 successes, 1 failure = 75%
        for _ in range(3):
            state.record_check(HealthCheckResult(
                endpoint_name="test", url="https://example.com",
                status_code=200, latency_ms=50.0, is_success=True,
            ))
        state.record_check(HealthCheckResult(
            endpoint_name="test", url="https://example.com",
            is_success=False, error="fail",
        ))
        assert state.uptime_pct == 75.0


class TestEndpointConfig:
    def test_defaults(self):
        config = EndpointConfig(name="test", url="https://example.com")
        assert config.method == "GET"
        assert config.timeout_seconds == 10.0
        assert config.interval_seconds == 30.0
        assert config.expected_status == 200

    def test_custom_values(self):
        config = EndpointConfig(
            name="custom",
            url="https://api.example.com/health",
            method="POST",
            timeout_seconds=5.0,
            expected_status=204,
            headers={"Authorization": "Bearer token"},
        )
        assert config.method == "POST"
        assert config.expected_status == 204
        assert "Authorization" in config.headers
