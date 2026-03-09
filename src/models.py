"""Domain models for API health monitoring."""

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field, HttpUrl


class EndpointStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"
    UNKNOWN = "unknown"


class EndpointConfig(BaseModel):
    """Configuration for a single monitored endpoint."""

    name: str
    url: HttpUrl
    method: str = "GET"
    timeout_seconds: float = 10.0
    interval_seconds: float = 30.0
    headers: dict[str, str] = Field(default_factory=dict)
    expected_status: int = 200
    # Thresholds
    degraded_latency_ms: float = 1000.0
    unhealthy_after_failures: int = 3


class HealthCheckResult(BaseModel):
    """Result of a single health check probe."""

    endpoint_name: str
    url: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status_code: int | None = None
    latency_ms: float | None = None
    is_success: bool = False
    error: str | None = None

    @property
    def status(self) -> EndpointStatus:
        if not self.is_success:
            return EndpointStatus.DOWN
        if self.latency_ms and self.latency_ms > 1000:
            return EndpointStatus.DEGRADED
        return EndpointStatus.HEALTHY


class EndpointState(BaseModel):
    """Tracked state for an endpoint over time."""

    name: str
    url: str
    current_status: EndpointStatus = EndpointStatus.UNKNOWN
    consecutive_failures: int = 0
    total_checks: int = 0
    total_successes: int = 0
    total_failures: int = 0
    avg_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    last_checked: datetime | None = None
    last_success: datetime | None = None
    last_failure: datetime | None = None
    uptime_pct: float = 100.0

    def record_check(self, result: HealthCheckResult) -> None:
        """Update state from a new check result."""
        self.total_checks += 1
        self.last_checked = result.timestamp

        if result.is_success:
            self.total_successes += 1
            self.consecutive_failures = 0
            self.last_success = result.timestamp
            if result.latency_ms and result.latency_ms > 1000:
                self.current_status = EndpointStatus.DEGRADED
            else:
                self.current_status = EndpointStatus.HEALTHY
        else:
            self.total_failures += 1
            self.consecutive_failures += 1
            self.last_failure = result.timestamp
            if self.consecutive_failures >= 3:
                self.current_status = EndpointStatus.DOWN
            else:
                self.current_status = EndpointStatus.DEGRADED

        if self.total_checks > 0:
            self.uptime_pct = (self.total_successes / self.total_checks) * 100


class Alert(BaseModel):
    """An alert triggered by a status change."""

    endpoint_name: str
    previous_status: EndpointStatus
    new_status: EndpointStatus
    message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    resolved: bool = False
