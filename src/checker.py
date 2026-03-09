"""Async health check engine — the core polling loop."""

import asyncio
import logging
from datetime import datetime, timezone

import httpx

from src.models import EndpointConfig, EndpointStatus, HealthCheckResult
from src.storage import HealthStore

logger = logging.getLogger(__name__)


class HealthChecker:
    """Performs async health checks against configured endpoints."""

    def __init__(self, store: HealthStore, timeout: float = 10.0) -> None:
        self.store = store
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout),
                follow_redirects=True,
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        return self._client

    async def check_endpoint(self, config: EndpointConfig) -> HealthCheckResult:
        """Probe a single endpoint and return the result."""
        client = await self._get_client()
        start = asyncio.get_event_loop().time()

        try:
            response = await client.request(
                method=config.method,
                url=str(config.url),
                headers=config.headers,
                timeout=config.timeout_seconds,
            )
            elapsed_ms = (asyncio.get_event_loop().time() - start) * 1000

            is_success = response.status_code == config.expected_status
            result = HealthCheckResult(
                endpoint_name=config.name,
                url=str(config.url),
                status_code=response.status_code,
                latency_ms=round(elapsed_ms, 2),
                is_success=is_success,
                error=None if is_success else f"Expected {config.expected_status}, got {response.status_code}",
            )

        except httpx.TimeoutException:
            elapsed_ms = (asyncio.get_event_loop().time() - start) * 1000
            result = HealthCheckResult(
                endpoint_name=config.name,
                url=str(config.url),
                latency_ms=round(elapsed_ms, 2),
                is_success=False,
                error="Timeout",
            )

        except httpx.ConnectError as e:
            result = HealthCheckResult(
                endpoint_name=config.name,
                url=str(config.url),
                is_success=False,
                error=f"Connection error: {e}",
            )

        except Exception as e:
            result = HealthCheckResult(
                endpoint_name=config.name,
                url=str(config.url),
                is_success=False,
                error=f"Unexpected error: {type(e).__name__}: {e}",
            )

        # Store result and update state
        self.store.save_check(result)
        state = self.store.get_or_create_state(config.name, str(config.url))
        old_status = state.current_status
        state.record_check(result)
        self.store.save_state(state)

        # Check for status transitions
        if old_status != state.current_status and old_status != EndpointStatus.UNKNOWN:
            logger.warning(
                "Status change: %s %s -> %s",
                config.name,
                old_status.value,
                state.current_status.value,
            )

        return result

    async def check_all(self, endpoints: list[EndpointConfig]) -> list[HealthCheckResult]:
        """Check all endpoints concurrently."""
        tasks = [self.check_endpoint(ep) for ep in endpoints]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        valid_results: list[HealthCheckResult] = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error("Check failed for %s: %s", endpoints[i].name, result)
                valid_results.append(
                    HealthCheckResult(
                        endpoint_name=endpoints[i].name,
                        url=str(endpoints[i].url),
                        is_success=False,
                        error=str(result),
                    )
                )
            else:
                valid_results.append(result)

        return valid_results

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()
