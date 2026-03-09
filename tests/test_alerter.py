"""Tests for the alert manager."""

import pytest

from src.alerter import AlertManager
from src.models import EndpointState, EndpointStatus


class TestAlertManager:
    def test_no_alert_on_first_check(self):
        alerter = AlertManager()
        state = EndpointState(
            name="test", url="https://example.com",
            current_status=EndpointStatus.HEALTHY,
        )
        alert = alerter.check_transition(state)
        assert alert is None

    def test_alert_on_down(self):
        alerter = AlertManager()
        state = EndpointState(
            name="test", url="https://example.com",
            current_status=EndpointStatus.HEALTHY,
        )
        # First check — registers initial status
        alerter.check_transition(state)

        # Transition to down
        state.current_status = EndpointStatus.DOWN
        state.consecutive_failures = 3
        alert = alerter.check_transition(state)
        assert alert is not None
        assert alert.new_status == EndpointStatus.DOWN
        assert "DOWN" in alert.message

    def test_alert_on_recovery(self):
        alerter = AlertManager()
        state = EndpointState(
            name="test", url="https://example.com",
            current_status=EndpointStatus.DOWN,
        )
        alerter.check_transition(state)

        state.current_status = EndpointStatus.HEALTHY
        alert = alerter.check_transition(state)
        assert alert is not None
        assert alert.new_status == EndpointStatus.HEALTHY
        assert "RECOVERED" in alert.message

    def test_alert_on_degraded(self):
        alerter = AlertManager()
        state = EndpointState(
            name="test", url="https://example.com",
            current_status=EndpointStatus.HEALTHY,
        )
        alerter.check_transition(state)

        state.current_status = EndpointStatus.DEGRADED
        alert = alerter.check_transition(state)
        assert alert is not None
        assert "degraded" in alert.message

    def test_no_alert_same_status(self):
        alerter = AlertManager()
        state = EndpointState(
            name="test", url="https://example.com",
            current_status=EndpointStatus.HEALTHY,
        )
        alerter.check_transition(state)
        alert = alerter.check_transition(state)
        assert alert is None

    def test_cooldown_prevents_duplicate_alerts(self):
        alerter = AlertManager(cooldown_seconds=300)
        state = EndpointState(
            name="test", url="https://example.com",
            current_status=EndpointStatus.HEALTHY,
        )
        alerter.check_transition(state)

        # First alert fires
        state.current_status = EndpointStatus.DOWN
        alert1 = alerter.check_transition(state)
        assert alert1 is not None

        # Quick recovery + down again — should be suppressed by cooldown
        state.current_status = EndpointStatus.HEALTHY
        alerter.check_transition(state)
        state.current_status = EndpointStatus.DOWN
        alert2 = alerter.check_transition(state)
        assert alert2 is None

    def test_alerts_stored_in_list(self):
        alerter = AlertManager()
        state = EndpointState(
            name="test", url="https://example.com",
            current_status=EndpointStatus.HEALTHY,
        )
        alerter.check_transition(state)

        state.current_status = EndpointStatus.DOWN
        state.consecutive_failures = 3
        alerter.check_transition(state)

        assert len(alerter.alerts) == 1

    def test_multiple_endpoints_tracked_independently(self):
        alerter = AlertManager()

        state_a = EndpointState(
            name="api-a", url="https://a.com",
            current_status=EndpointStatus.HEALTHY,
        )
        state_b = EndpointState(
            name="api-b", url="https://b.com",
            current_status=EndpointStatus.HEALTHY,
        )
        alerter.check_transition(state_a)
        alerter.check_transition(state_b)

        # Only A goes down
        state_a.current_status = EndpointStatus.DOWN
        state_a.consecutive_failures = 3
        alert = alerter.check_transition(state_a)
        assert alert is not None
        assert alert.endpoint_name == "api-a"

        # B stays healthy — no alert
        alert_b = alerter.check_transition(state_b)
        assert alert_b is None
