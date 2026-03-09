"""Configuration management using Pydantic Settings."""

from pathlib import Path

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings

from src.models import EndpointConfig


class MonitorSettings(BaseSettings):
    """Application settings with env var overrides."""

    # Storage
    db_path: Path = Path("data/health_checks.db")

    # Alerting
    alert_webhook_url: str | None = None
    alert_cooldown_seconds: int = 300

    # Dashboard
    dashboard_port: int = 8501

    # Polling
    default_interval_seconds: float = 30.0
    default_timeout_seconds: float = 10.0

    model_config = {"env_prefix": "MONITOR_"}


def load_endpoints(config_path: str = "config/endpoints.yaml") -> list[EndpointConfig]:
    """Load endpoint configurations from YAML file."""
    path = Path(config_path)
    if not path.exists():
        return []

    with open(path) as f:
        data = yaml.safe_load(f)

    return [EndpointConfig(**ep) for ep in data.get("endpoints", [])]
