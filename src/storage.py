"""SQLite storage layer for health check results and endpoint state."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from src.models import EndpointState, EndpointStatus, HealthCheckResult


class HealthStore:
    """SQLite-backed storage for health check data."""

    def __init__(self, db_path: str | Path = "data/health_checks.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._create_tables()
        self._states: dict[str, EndpointState] = {}

    def _create_tables(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS health_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                endpoint_name TEXT NOT NULL,
                url TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                status_code INTEGER,
                latency_ms REAL,
                is_success INTEGER NOT NULL,
                error TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_checks_endpoint_ts
                ON health_checks(endpoint_name, timestamp DESC);

            CREATE TABLE IF NOT EXISTS endpoint_states (
                name TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                current_status TEXT NOT NULL DEFAULT 'unknown',
                consecutive_failures INTEGER DEFAULT 0,
                total_checks INTEGER DEFAULT 0,
                total_successes INTEGER DEFAULT 0,
                total_failures INTEGER DEFAULT 0,
                avg_latency_ms REAL DEFAULT 0,
                p95_latency_ms REAL DEFAULT 0,
                last_checked TEXT,
                last_success TEXT,
                last_failure TEXT,
                uptime_pct REAL DEFAULT 100.0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                endpoint_name TEXT NOT NULL,
                previous_status TEXT,
                new_status TEXT NOT NULL,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                resolved INTEGER DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_alerts_ts
                ON alerts(timestamp DESC);
        """)

    def save_check(self, result: HealthCheckResult) -> None:
        self._conn.execute(
            """INSERT INTO health_checks
               (endpoint_name, url, timestamp, status_code, latency_ms, is_success, error)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                result.endpoint_name,
                result.url,
                result.timestamp.isoformat(),
                result.status_code,
                result.latency_ms,
                int(result.is_success),
                result.error,
            ),
        )
        self._conn.commit()

    def get_or_create_state(self, name: str, url: str) -> EndpointState:
        if name in self._states:
            return self._states[name]

        row = self._conn.execute(
            "SELECT * FROM endpoint_states WHERE name = ?", (name,)
        ).fetchone()

        if row:
            state = EndpointState(
                name=row[0],
                url=row[1],
                current_status=EndpointStatus(row[2]),
                consecutive_failures=row[3],
                total_checks=row[4],
                total_successes=row[5],
                total_failures=row[6],
                avg_latency_ms=row[7],
                p95_latency_ms=row[8],
                uptime_pct=row[12],
            )
        else:
            state = EndpointState(name=name, url=url)

        self._states[name] = state
        return state

    def save_state(self, state: EndpointState) -> None:
        self._conn.execute(
            """INSERT OR REPLACE INTO endpoint_states
               (name, url, current_status, consecutive_failures,
                total_checks, total_successes, total_failures,
                avg_latency_ms, p95_latency_ms,
                last_checked, last_success, last_failure, uptime_pct, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (
                state.name,
                state.url,
                state.current_status.value,
                state.consecutive_failures,
                state.total_checks,
                state.total_successes,
                state.total_failures,
                state.avg_latency_ms,
                state.p95_latency_ms,
                state.last_checked.isoformat() if state.last_checked else None,
                state.last_success.isoformat() if state.last_success else None,
                state.last_failure.isoformat() if state.last_failure else None,
                state.uptime_pct,
            ),
        )
        self._conn.commit()

    def get_recent_checks(
        self, endpoint_name: str | None = None, limit: int = 500
    ) -> pd.DataFrame:
        if endpoint_name:
            query = """SELECT * FROM health_checks
                       WHERE endpoint_name = ?
                       ORDER BY timestamp DESC LIMIT ?"""
            params: tuple = (endpoint_name, limit)
        else:
            query = "SELECT * FROM health_checks ORDER BY timestamp DESC LIMIT ?"
            params = (limit,)

        return pd.read_sql_query(query, self._conn, params=params)

    def get_all_states(self) -> pd.DataFrame:
        return pd.read_sql_query(
            "SELECT * FROM endpoint_states ORDER BY name", self._conn
        )

    def get_latency_series(self, endpoint_name: str, limit: int = 200) -> pd.DataFrame:
        return pd.read_sql_query(
            """SELECT timestamp, latency_ms FROM health_checks
               WHERE endpoint_name = ? AND is_success = 1
               ORDER BY timestamp DESC LIMIT ?""",
            self._conn,
            params=(endpoint_name, limit),
        )

    def get_alerts(self, limit: int = 50) -> pd.DataFrame:
        return pd.read_sql_query(
            "SELECT * FROM alerts ORDER BY timestamp DESC LIMIT ?",
            self._conn,
            params=(limit,),
        )

    def close(self) -> None:
        self._conn.close()
