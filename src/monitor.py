"""Main monitor — orchestrates polling, alerting, and scheduling."""

import asyncio
import logging
import signal
import sys

from src.alerter import AlertManager
from src.checker import HealthChecker
from src.config import MonitorSettings, load_endpoints
from src.models import EndpointConfig
from src.storage import HealthStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


class Monitor:
    """Main monitor loop — polls endpoints on schedule and fires alerts."""

    def __init__(
        self,
        endpoints: list[EndpointConfig],
        store: HealthStore,
        alerter: AlertManager,
    ) -> None:
        self.endpoints = endpoints
        self.store = store
        self.alerter = alerter
        self.checker = HealthChecker(store)
        self._running = False

    async def poll_once(self) -> None:
        """Run a single poll cycle across all endpoints."""
        results = await self.checker.check_all(self.endpoints)
        for result in results:
            state = self.store.get_or_create_state(result.endpoint_name, result.url)
            alert = self.alerter.check_transition(state)
            if alert:
                await self.alerter.dispatch(alert)

        healthy = sum(1 for r in results if r.is_success)
        logger.info(
            "Poll complete: %d/%d healthy", healthy, len(results)
        )

    async def run(self, interval: float = 30.0) -> None:
        """Run the monitor loop until stopped."""
        self._running = True
        logger.info(
            "Starting monitor — %d endpoints, %ds interval",
            len(self.endpoints),
            interval,
        )

        while self._running:
            try:
                await self.poll_once()
            except Exception:
                logger.exception("Error in poll cycle")
            await asyncio.sleep(interval)

        await self.checker.close()
        self.store.close()
        logger.info("Monitor stopped.")

    def stop(self) -> None:
        self._running = False


def main() -> None:
    settings = MonitorSettings()
    endpoints = load_endpoints()

    if not endpoints:
        logger.error("No endpoints configured. Add endpoints to config/endpoints.yaml")
        sys.exit(1)

    store = HealthStore(settings.db_path)
    alerter = AlertManager(
        webhook_url=settings.alert_webhook_url,
        cooldown_seconds=settings.alert_cooldown_seconds,
    )
    monitor = Monitor(endpoints, store, alerter)

    loop = asyncio.new_event_loop()

    def handle_signal(*_: object) -> None:
        logger.info("Shutdown signal received")
        monitor.stop()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    loop.run_until_complete(monitor.run(interval=settings.default_interval_seconds))


if __name__ == "__main__":
    main()
