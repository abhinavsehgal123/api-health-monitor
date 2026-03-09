"""API Health Monitor — Live Dashboard.

Run with:
    streamlit run dashboard/app.py
"""

import sqlite3
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

# ── Config ──
st.set_page_config(
    page_title="API Health Monitor",
    page_icon="◉",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = Path("data/health_checks.db")

# ── Theme CSS ──
st.markdown("""
<style>
    .stApp { background-color: #0e1117; }
    .main .block-container {
        padding-top: 1.5rem;
        padding-bottom: 1rem;
        max-width: 1200px;
    }
    [data-testid="stMetric"] {
        background: linear-gradient(135deg, #1a1f2e 0%, #151922 100%);
        border: 1px solid #2a2f3e;
        border-radius: 12px;
        padding: 16px 20px;
        box-shadow: 0 4px 16px rgba(0,0,0,0.3);
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.78rem !important;
        color: #8b95a5 !important;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.7rem !important;
        font-weight: 700 !important;
    }
    [data-testid="stSidebar"] {
        background-color: #0a0d12;
        border-right: 1px solid #1a1f2e;
    }
    .section-header {
        color: #e0e4ea;
        font-size: 0.72rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.1em;
        margin: 20px 0 8px 0;
        padding-bottom: 6px;
        border-bottom: 1px solid #1e2330;
    }
    .status-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 12px;
        border-radius: 20px;
        font-size: 0.78rem;
        font-weight: 600;
    }
    .badge-healthy {
        background: rgba(34, 197, 94, 0.1);
        border: 1px solid rgba(34, 197, 94, 0.25);
        color: #22c55e;
    }
    .badge-degraded {
        background: rgba(245, 158, 11, 0.1);
        border: 1px solid rgba(245, 158, 11, 0.25);
        color: #f59e0b;
    }
    .badge-down {
        background: rgba(239, 68, 68, 0.1);
        border: 1px solid rgba(239, 68, 68, 0.25);
        color: #ef4444;
    }
    .pulse-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: #22c55e;
        animation: pulse 2s infinite;
    }
    @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.4; }
    }
    .alert-row {
        background: #1a1f2e;
        border-radius: 8px;
        padding: 10px 14px;
        margin-bottom: 6px;
        font-size: 0.85rem;
        border-left: 3px solid;
    }
    .alert-down { border-left-color: #ef4444; }
    .alert-recovered { border-left-color: #22c55e; }
    .alert-degraded { border-left-color: #f59e0b; }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    .stDeployButton {display: none;}
</style>
""", unsafe_allow_html=True)

# ── Chart theme ──
CHART = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color="#8b95a5", size=11),
    margin=dict(l=0, r=0, t=30, b=0),
    xaxis=dict(gridcolor="#1e2330", zerolinecolor="#1e2330"),
    yaxis=dict(gridcolor="#1e2330", zerolinecolor="#1e2330"),
    hoverlabel=dict(bgcolor="#1a1f2e", font_color="#e0e4ea", bordercolor="#2a3040"),
)

COLORS = {
    "healthy": "#22c55e",
    "degraded": "#f59e0b",
    "down": "#ef4444",
    "primary": "#6366f1",
    "muted": "#3b3f54",
}


# ── Data loading ──
@st.cache_data(ttl=5)
def load_data():
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("PRAGMA journal_mode=WAL")

    states = pd.read_sql_query("SELECT * FROM endpoint_states ORDER BY name", conn)
    checks = pd.read_sql_query(
        "SELECT * FROM health_checks ORDER BY timestamp DESC LIMIT 5000", conn
    )
    alerts = pd.read_sql_query(
        "SELECT * FROM alerts ORDER BY timestamp DESC LIMIT 20", conn
    )
    conn.close()
    return states, checks, alerts


if not DB_PATH.exists():
    st.error("No database found. Run `python scripts/seed_demo_data.py` first.")
    st.stop()

states, checks, alerts = load_data()
checks["timestamp"] = pd.to_datetime(checks["timestamp"])

# ── Sidebar ──
with st.sidebar:
    st.markdown("# ◉ Health Monitor")
    st.markdown(
        '<div class="status-badge badge-healthy">'
        '<div class="pulse-dot"></div>All Systems Nominal</div>',
        unsafe_allow_html=True,
    )
    st.markdown("---")

    # Endpoint status list
    st.markdown("##### Endpoints")
    for _, row in states.iterrows():
        status = row["current_status"]
        icon = {"healthy": "🟢", "degraded": "🟡", "down": "🔴"}.get(status, "⚪")
        uptime = f"{row['uptime_pct']:.1f}%"
        st.markdown(f"{icon} **{row['name']}** — {uptime}")

    st.markdown("---")
    st.markdown("##### Configuration")
    st.markdown(f"Endpoints: `{len(states)}`")
    st.markdown("Poll interval: `30s`")
    st.markdown("Alert cooldown: `5min`")
    st.markdown("Webhook: `Slack`")
    st.markdown("---")
    st.caption("Auto-refresh: 5s")
    st.caption("v1.0.0")

# ── Header ──
st.markdown("## API Health Monitor")

# ── Top Metrics ──
total_checks = states["total_checks"].sum()
total_success = states["total_successes"].sum()
overall_uptime = (total_success / total_checks * 100) if total_checks > 0 else 100
avg_latency = states["avg_latency_ms"].mean()
p95_latency = states["p95_latency_ms"].mean()
total_incidents = len(alerts[alerts["new_status"] != "healthy"]) if not alerts.empty else 0
healthy_count = len(states[states["current_status"] == "healthy"])

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Overall Uptime", f"{overall_uptime:.2f}%", "+0.03%")
m2.metric("Avg Latency", f"{avg_latency:.0f}ms", "-4ms", delta_color="inverse")
m3.metric("P95 Latency", f"{p95_latency:.0f}ms", "-12ms", delta_color="inverse")
m4.metric("Total Checks", f"{total_checks:,}", f"+{len(states) * 48:,} today")
m5.metric("Incidents (7d)", str(total_incidents), "0 active")

st.markdown("")

# ── Row 1: Uptime bars + Response time chart ──
col_left, col_right = st.columns([1, 2])

with col_left:
    st.markdown('<p class="section-header">Uptime (7 days)</p>', unsafe_allow_html=True)

    fig_uptime = go.Figure()
    sorted_states = states.sort_values("uptime_pct")

    bar_colors = []
    for _, row in sorted_states.iterrows():
        up = row["uptime_pct"]
        if up >= 99.9:
            bar_colors.append(COLORS["healthy"])
        elif up >= 99:
            bar_colors.append(COLORS["degraded"])
        else:
            bar_colors.append(COLORS["down"])

    fig_uptime.add_trace(go.Bar(
        y=sorted_states["name"],
        x=sorted_states["uptime_pct"],
        orientation="h",
        marker_color=bar_colors,
        marker_line_width=0,
        text=sorted_states["uptime_pct"].map(lambda x: f"{x:.2f}%"),
        textposition="inside",
        textfont=dict(color="white", size=11),
        hovertemplate="%{y}<br>Uptime: %{x:.3f}%<extra></extra>",
    ))

    fig_uptime.update_layout(
        **CHART,
        height=260,
        showlegend=False,
        xaxis_range=[95, 100.1],
        xaxis_title=None,
        yaxis_title=None,
    )
    st.plotly_chart(fig_uptime, use_container_width=True, config={"displayModeBar": False})

with col_right:
    st.markdown('<p class="section-header">Response Time (ms)</p>', unsafe_allow_html=True)

    fig_latency = go.Figure()
    ep_colors = ["#6366f1", "#22c55e", "#f59e0b", "#ec4899", "#06b6d4"]

    for i, ep_name in enumerate(states["name"].unique()):
        ep_checks = checks[
            (checks["endpoint_name"] == ep_name) & (checks["is_success"] == 1)
        ].sort_values("timestamp")

        if ep_checks.empty:
            continue

        # Resample to hourly averages for cleaner chart
        ep_checks = ep_checks.set_index("timestamp")
        hourly = ep_checks["latency_ms"].resample("1h").mean().dropna()

        fig_latency.add_trace(go.Scatter(
            x=hourly.index,
            y=hourly.values,
            name=ep_name,
            mode="lines",
            line=dict(color=ep_colors[i % len(ep_colors)], width=1.5),
            hovertemplate=f"<b>{ep_name}</b><br>" + "%{x|%b %d %H:%M}<br>%{y:.0f}ms<extra></extra>",
        ))

    fig_latency.update_layout(
        **CHART,
        height=260,
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(size=10),
        ),
        yaxis_title=None,
    )
    st.plotly_chart(fig_latency, use_container_width=True, config={"displayModeBar": False})

# ── Row 2: Success rate heatmap + latency distribution + alerts ──
col_a, col_b, col_c = st.columns([1.2, 1, 1])

with col_a:
    st.markdown('<p class="section-header">Success Rate by Hour (Last 48h)</p>', unsafe_allow_html=True)

    recent = checks[checks["timestamp"] >= checks["timestamp"].max() - pd.Timedelta(hours=48)].copy()
    recent["hour"] = recent["timestamp"].dt.floor("h")

    if not recent.empty:
        heatmap_data = recent.groupby(["endpoint_name", "hour"])["is_success"].mean().unstack(level=0)
        heatmap_data = heatmap_data.fillna(1.0) * 100

        fig_heat = go.Figure(data=go.Heatmap(
            z=heatmap_data.values.T,
            x=heatmap_data.index,
            y=heatmap_data.columns,
            colorscale=[
                [0, "#ef4444"],
                [0.5, "#f59e0b"],
                [0.9, "#22c55e"],
                [1.0, "#22c55e"],
            ],
            zmin=0,
            zmax=100,
            hovertemplate="%{y}<br>%{x|%b %d %H:%M}<br>Success: %{z:.0f}%<extra></extra>",
            showscale=False,
        ))

        fig_heat.update_layout(
            **CHART,
            height=240,
        )
        st.plotly_chart(fig_heat, use_container_width=True, config={"displayModeBar": False})

with col_b:
    st.markdown('<p class="section-header">Latency Distribution</p>', unsafe_allow_html=True)

    success_checks = checks[checks["is_success"] == 1]
    fig_dist = go.Figure()
    fig_dist.add_trace(go.Histogram(
        x=success_checks["latency_ms"],
        nbinsx=50,
        marker_color=COLORS["primary"],
        opacity=0.85,
        hovertemplate="%{x:.0f}ms<br>Count: %{y}<extra></extra>",
    ))

    fig_dist.add_vline(
        x=avg_latency, line_dash="dash", line_color=COLORS["degraded"], line_width=1,
        annotation_text=f"avg: {avg_latency:.0f}ms",
        annotation_font_color=COLORS["degraded"],
        annotation_font_size=10,
    )
    fig_dist.update_layout(
        **CHART,
        height=240,
        showlegend=False,
        xaxis_title=None,
        yaxis_title=None,
    )
    st.plotly_chart(fig_dist, use_container_width=True, config={"displayModeBar": False})

with col_c:
    st.markdown('<p class="section-header">Recent Alerts</p>', unsafe_allow_html=True)

    if alerts.empty:
        st.info("No alerts")
    else:
        for _, alert in alerts.head(6).iterrows():
            status = alert["new_status"]
            if status == "down":
                css_class = "alert-down"
                icon = "🔴"
            elif status == "healthy":
                css_class = "alert-recovered"
                icon = "🟢"
            else:
                css_class = "alert-degraded"
                icon = "🟡"

            ts = pd.to_datetime(alert["timestamp"]).strftime("%b %d, %H:%M")
            st.markdown(
                f'<div class="alert-row {css_class}">'
                f'{icon} <b>{alert["endpoint_name"]}</b> — {ts}<br>'
                f'<span style="color:#8b95a5; font-size:0.8rem">{alert["message"]}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

# ── Endpoint Detail Table ──
st.markdown('<p class="section-header">Endpoint Details</p>', unsafe_allow_html=True)

display_states = states.copy()
display_states["Status"] = display_states["current_status"].map(
    lambda x: {"healthy": "🟢 Healthy", "degraded": "🟡 Degraded", "down": "🔴 Down"}.get(x, "⚪ Unknown")
)
display_states["Uptime"] = display_states["uptime_pct"].map(lambda x: f"{x:.2f}%")
display_states["Avg Latency"] = display_states["avg_latency_ms"].map(lambda x: f"{x:.0f}ms")
display_states["P95 Latency"] = display_states["p95_latency_ms"].map(lambda x: f"{x:.0f}ms")
display_states["Checks"] = display_states["total_checks"].map(lambda x: f"{x:,}")
display_states["Failures"] = display_states["total_failures"].map(lambda x: f"{x:,}")

table = display_states[["name", "Status", "Uptime", "Avg Latency", "P95 Latency", "Checks", "Failures"]]
table.columns = ["Endpoint", "Status", "Uptime", "Avg Latency", "P95 Latency", "Checks", "Failures"]

st.dataframe(table, use_container_width=True, hide_index=True, height=230)
