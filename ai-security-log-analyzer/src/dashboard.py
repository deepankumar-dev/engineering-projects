"""Streamlit dashboard: password gate, alert table with filters, alert detail
with LLM summary and evidence, and an alerts-over-time chart.
"""
from __future__ import annotations

import json
import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import select

from src.models import Alert, Event, get_session

load_dotenv()

st.set_page_config(page_title="AI Security Log Analyzer", page_icon="🛡️", layout="wide")

DASHBOARD_PASSWORD = os.environ.get("DASHBOARD_PASSWORD", "changeme")


def check_password() -> bool:
    if st.session_state.get("authenticated"):
        return True

    st.title("🛡️ AI Security Log Analyzer")
    st.caption("SSH intrusion detection prototype — synthetic demo data")
    pw = st.text_input("Password", type="password")
    if st.button("Log in"):
        if pw == DASHBOARD_PASSWORD:
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect password")
    return False


@st.cache_data(ttl=30)
def load_alerts(db_path: str = "data/logs.db") -> pd.DataFrame:
    session = get_session(db_path)
    alerts = list(session.execute(select(Alert).order_by(Alert.window_start.desc())).scalars())
    session.close()
    rows = [
        {
            "id": a.id,
            "rule_name": a.rule_name,
            "source_ip": a.source_ip,
            "window_start": a.window_start,
            "window_end": a.window_end,
            "severity": a.severity,
            "summary": a.summary,
            "recommended_action": a.recommended_action,
            "evidence_event_ids": a.evidence_event_ids,
        }
        for a in alerts
    ]
    return pd.DataFrame(rows)


@st.cache_data(ttl=30)
def load_events_by_ids(event_ids: tuple[int, ...], db_path: str = "data/logs.db") -> list[str]:
    if not event_ids:
        return []
    session = get_session(db_path)
    events = list(session.execute(select(Event).where(Event.id.in_(event_ids))).scalars())
    session.close()
    return [e.raw_line for e in events]


def main():
    if not check_password():
        return

    st.title("🛡️ AI Security Log Analyzer")
    st.caption("SSH auth log intrusion detection — rules + Isolation Forest + LLM triage summaries")

    db_path = "data/logs.db"
    if not os.path.exists(db_path):
        st.warning("No database found. Run `python -m src.pipeline` first to generate demo data.")
        return

    df = load_alerts(db_path)
    if df.empty:
        st.info("No alerts found. Run the detection pipeline first.")
        return

    col1, col2, col3 = st.columns(3)
    col1.metric("Total alerts", len(df))
    col2.metric("Distinct source IPs", df["source_ip"].nunique())
    col3.metric("High severity", int((df["severity"] == "high").sum()))

    st.subheader("Alerts over time")
    chart_df = df.copy()
    chart_df["window_start"] = pd.to_datetime(chart_df["window_start"])
    daily = chart_df.set_index("window_start").resample("D").size().rename("alerts").reset_index()
    st.bar_chart(daily, x="window_start", y="alerts")

    st.subheader("Alerts")
    fcol1, fcol2 = st.columns(2)
    rule_filter = fcol1.multiselect("Rule", sorted(df["rule_name"].unique()), default=list(df["rule_name"].unique()))
    severity_filter = fcol2.multiselect(
        "Severity", sorted(df["severity"].unique()), default=list(df["severity"].unique())
    )

    filtered = df[df["rule_name"].isin(rule_filter) & df["severity"].isin(severity_filter)]
    st.dataframe(
        filtered[["id", "rule_name", "source_ip", "window_start", "severity", "summary"]],
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Alert detail")
    if filtered.empty:
        st.write("No alerts match the current filters.")
        return

    selected_id = st.selectbox("Select an alert ID to triage", filtered["id"].tolist())
    alert_row = filtered[filtered["id"] == selected_id].iloc[0]

    st.markdown(f"**Rule:** {alert_row['rule_name']} &nbsp;&nbsp; **Source IP:** {alert_row['source_ip']} "
                f"&nbsp;&nbsp; **Severity:** {alert_row['severity']}")
    st.markdown(f"**Window:** {alert_row['window_start']} → {alert_row['window_end']}")
    st.markdown(f"**Summary:** {alert_row['summary']}")
    st.markdown(f"**Recommended action:** {alert_row['recommended_action']}")

    event_ids = tuple(json.loads(alert_row["evidence_event_ids"]))
    st.markdown("**Evidence (raw log lines):**")
    for line in load_events_by_ids(event_ids, db_path)[:10]:
        st.code(line, language=None)


if __name__ == "__main__":
    main()
