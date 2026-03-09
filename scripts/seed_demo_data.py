"""Generate realistic demo data for the dashboard."""

import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB_PATH = Path("data/health_checks.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

conn = sqlite3.connect(str(DB_PATH))
conn.executescript("""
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
    CREATE INDEX IF NOT EXISTS idx_checks_endpoint_ts
        ON health_checks(endpoint_name, timestamp DESC);
    CREATE INDEX IF NOT EXISTS idx_alerts_ts ON alerts(timestamp DESC);
""")

# Clear existing demo data
conn.execute("DELETE FROM health_checks")
conn.execute("DELETE FROM endpoint_states")
conn.execute("DELETE FROM alerts")
conn.commit()

random.seed(42)

endpoints = [
    {"name": "GitHub API", "url": "https://api.github.com", "base_latency": 85, "reliability": 0.997},
    {"name": "JSONPlaceholder", "url": "https://jsonplaceholder.typicode.com/posts/1", "base_latency": 42, "reliability": 0.999},
    {"name": "httpbin", "url": "https://httpbin.org/get", "base_latency": 150, "reliability": 0.985},
    {"name": "PokeAPI", "url": "https://pokeapi.co/api/v2/pokemon/pikachu", "base_latency": 65, "reliability": 0.995},
    {"name": "CoinGecko API", "url": "https://api.coingecko.com/api/v3/ping", "base_latency": 120, "reliability": 0.975},
]

now = datetime.now(timezone.utc)
start = now - timedelta(days=7)
interval = timedelta(seconds=30)

print("Generating 7 days of health check data...")

checks = []
alerts_data = []
t = start

# httpbin outage window
outage_start = start + timedelta(days=3, hours=14)
outage_end = outage_start + timedelta(hours=2, minutes=30)

# CoinGecko degraded window
degraded_start = start + timedelta(days=5, hours=8)
degraded_end = degraded_start + timedelta(hours=4)

check_count = 0
while t <= now:
    for ep in endpoints:
        # Determine if this check happens (some endpoints have longer intervals)
        if ep["name"] == "httpbin" and random.random() > 0.5:
            continue  # 60s interval simulated

        is_success = True
        status_code = 200
        error = None
        latency = max(10, random.gauss(ep["base_latency"], ep["base_latency"] * 0.3))

        # Simulate httpbin outage
        if ep["name"] == "httpbin" and outage_start <= t <= outage_end:
            if random.random() > 0.15:
                is_success = False
                status_code = 503
                error = "Expected 200, got 503"
                latency = random.gauss(2500, 500)
        # Simulate CoinGecko degradation
        elif ep["name"] == "CoinGecko API" and degraded_start <= t <= degraded_end:
            latency = random.gauss(1800, 400)
            if random.random() > 0.7:
                is_success = False
                status_code = 429
                error = "Expected 200, got 429"
        # Normal random failures
        elif random.random() > ep["reliability"]:
            is_success = False
            if random.random() > 0.5:
                status_code = 500
                error = "Expected 200, got 500"
            else:
                status_code = None
                error = "Timeout"
                latency = 10000

        checks.append((
            ep["name"], ep["url"], t.isoformat(),
            status_code, round(latency, 2), int(is_success), error,
        ))
        check_count += 1

    t += interval

# Bulk insert
conn.executemany(
    """INSERT INTO health_checks
       (endpoint_name, url, timestamp, status_code, latency_ms, is_success, error)
       VALUES (?, ?, ?, ?, ?, ?, ?)""",
    checks,
)
print(f"Inserted {check_count} health checks")

# Compute endpoint states
for ep in endpoints:
    rows = conn.execute(
        "SELECT is_success, latency_ms FROM health_checks WHERE endpoint_name = ?",
        (ep["name"],),
    ).fetchall()
    total = len(rows)
    successes = sum(1 for r in rows if r[0])
    failures = total - successes
    latencies = [r[1] for r in rows if r[0] and r[1]]
    latencies.sort()
    avg_lat = sum(latencies) / len(latencies) if latencies else 0
    p95_lat = latencies[int(len(latencies) * 0.95)] if latencies else 0
    uptime = (successes / total * 100) if total else 100

    conn.execute(
        """INSERT OR REPLACE INTO endpoint_states
           (name, url, current_status, consecutive_failures,
            total_checks, total_successes, total_failures,
            avg_latency_ms, p95_latency_ms,
            last_checked, last_success, last_failure, uptime_pct)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            ep["name"], ep["url"], "healthy", 0,
            total, successes, failures,
            round(avg_lat, 2), round(p95_lat, 2),
            now.isoformat(), now.isoformat(),
            (outage_end if ep["name"] == "httpbin" else None),
            round(uptime, 2),
        ),
    )

# Insert some alerts
alert_events = [
    (outage_start, "httpbin", "healthy", "down", "ALERT: httpbin is DOWN (3 consecutive failures)"),
    (outage_end, "httpbin", "down", "healthy", "RECOVERED: httpbin is back to healthy"),
    (degraded_start, "CoinGecko API", "healthy", "degraded", "WARNING: CoinGecko API is degraded (high latency)"),
    (degraded_end, "CoinGecko API", "degraded", "healthy", "RECOVERED: CoinGecko API is back to healthy"),
    (start + timedelta(days=1, hours=3), "GitHub API", "healthy", "degraded", "WARNING: GitHub API is degraded (high latency)"),
    (start + timedelta(days=1, hours=3, minutes=5), "GitHub API", "degraded", "healthy", "RECOVERED: GitHub API is back to healthy"),
]

for ts, name, prev, new, msg in alert_events:
    conn.execute(
        "INSERT INTO alerts (endpoint_name, previous_status, new_status, message, timestamp, resolved) VALUES (?, ?, ?, ?, ?, ?)",
        (name, prev, new, msg, ts.isoformat(), 1),
    )

conn.commit()
conn.close()
print("Demo data generation complete!")
print(f"Database: {DB_PATH}")
