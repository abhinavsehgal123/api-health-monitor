# API Health Monitor

Async API health monitoring system with uptime tracking, alerting, and a live Streamlit dashboard.

Monitors multiple API endpoints concurrently, tracks response times and uptime, detects outages, and sends alerts via webhook (Slack, Discord, etc.).

## Features

- **Async polling** — concurrent health checks using httpx with configurable intervals
- **Uptime tracking** — per-endpoint success rate, latency percentiles, consecutive failure detection
- **Smart alerting** — status transition detection (healthy → degraded → down), cooldown to prevent alert fatigue, webhook dispatch
- **SQLite storage** — WAL mode for concurrent reads, indexed for fast dashboard queries
- **Live dashboard** — Streamlit + Plotly with response time charts, success rate heatmaps, latency distributions, and alert history
- **YAML config** — add/remove endpoints without code changes

## Architecture

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  Scheduler   │────▶│ HealthChecker│────▶│   Storage    │
│  (interval)  │     │  (async)     │     │  (SQLite)    │
└──────────────┘     └──────┬───────┘     └──────┬───────┘
                            │                     │
                     ┌──────▼───────┐     ┌──────▼───────┐
                     │ AlertManager │     │  Dashboard   │
                     │  (webhook)   │     │ (Streamlit)  │
                     └──────────────┘     └──────────────┘
```

## Quick Start

```bash
# Install
pip install -e ".[dev]"

# Configure endpoints
vim config/endpoints.yaml

# Run the monitor
python -m src.monitor

# Launch dashboard (separate terminal)
streamlit run dashboard/app.py
```

## Demo Mode

```bash
# Generate 7 days of realistic demo data
python scripts/seed_demo_data.py

# View the dashboard
streamlit run dashboard/app.py
```

## Configuration

Endpoints are defined in `config/endpoints.yaml`:

```yaml
endpoints:
  - name: GitHub API
    url: https://api.github.com
    interval_seconds: 30
    timeout_seconds: 10
    expected_status: 200
    degraded_latency_ms: 800
```

Environment variables (prefix `MONITOR_`):

| Variable | Default | Description |
|----------|---------|-------------|
| `MONITOR_DB_PATH` | `data/health_checks.db` | SQLite database path |
| `MONITOR_ALERT_WEBHOOK_URL` | `None` | Slack/Discord webhook URL |
| `MONITOR_ALERT_COOLDOWN_SECONDS` | `300` | Min seconds between alerts per endpoint |
| `MONITOR_DEFAULT_INTERVAL_SECONDS` | `30` | Default polling interval |

## Testing

```bash
pytest -v --cov=src
```

## Tech Stack

Python, asyncio, httpx, Pydantic, SQLite, Streamlit, Plotly, APScheduler, pytest
