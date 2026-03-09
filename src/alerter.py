"""Alert manager — detects status transitions and dispatches notifications."""

import logging
from datetime import datetime, timezone

import httpx

from src.models import Alert, EndpointState, EndpointStatus

logger = logging.getLogger(__name__)


class AlertManager:
    """Tracks endpoint status transitions and fires alerts."""

    def __init__(self, webhook_url: str | None = None, cooldown_seconds: int = 300) -> None:
        self.webhook_url = webhook_url
        self.cooldown_seconds = cooldown_seconds
        self._previous_statuses: dict[str, EndpointStatus] = {}
        self._last_alert_time: dict[str, datetime] = {}
        self.alerts: list[Alert] = []

    def check_transition(self, state: EndpointState) -> Alert | None:
        """Check if a status transition warrants an alert."""
        previous = self._previous_statuses.get(state.name, EndpointStatus.UNKNOWN)
        current = state.current_status

        self._previous_statuses[state.name] = current

        # No alert on initial check or same status
        if previous == EndpointStatus.UNKNOWN or previous == current:
            return None

        # Cooldown check
        now = datetime.now(timezone.utc)
        last_alert = self._last_alert_time.get(state.name)
        if last_alert and (now - last_alert).total_seconds() < self.cooldown_seconds:
            return None

        # Build alert
        if current == EndpointStatus.DOWN:
            message = (
                f"ALERT: {state.name} is DOWN "
                f"({state.consecutive_failures} consecutive failures)"
            )
        elif current == EndpointStatus.DEGRADED:
            message = f"WARNING: {state.name} is degraded (high latency or intermittent failures)"
        elif current == EndpointStatus.HEALTHY and previous in (
            EndpointStatus.DOWN,
            EndpointStatus.DEGRADED,
        ):
            message = f"RECOVERED: {state.name} is back to healthy"
        else:
            return None

        alert = Alert(
            endpoint_name=state.name,
            previous_status=previous,
            new_status=current,
            message=message,
        )

        self.alerts.append(alert)
        self._last_alert_time[state.name] = now
        logger.info("Alert: %s", message)

        return alert

    async def dispatch(self, alert: Alert) -> bool:
        """Send alert to webhook (Slack, Discord, etc.)."""
        if not self.webhook_url:
            logger.info("No webhook configured, alert logged only: %s", alert.message)
            return True

        emoji = {"down": "🔴", "degraded": "🟡", "healthy": "🟢"}.get(
            alert.new_status.value, "⚪"
        )

        payload = {
            "text": f"{emoji} {alert.message}",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": (
                            f"{emoji} *{alert.endpoint_name}*\n"
                            f"Status: `{alert.previous_status.value}` → "
                            f"`{alert.new_status.value}`\n"
                            f"{alert.message}"
                        ),
                    },
                }
            ],
        }

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(self.webhook_url, json=payload, timeout=10)
                resp.raise_for_status()
                logger.info("Alert dispatched to webhook for %s", alert.endpoint_name)
                return True
        except Exception as e:
            logger.error("Failed to dispatch alert: %s", e)
            return False
