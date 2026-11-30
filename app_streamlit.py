"""
Streamlit Web Dashboard for Portfolio Analytics AI Agent.
Features conversational Q&A chat, interactive sector exposure visualization,
schema & database exploration, and automated benchmark evaluation.

Run with:
    streamlit run app_streamlit.py
"""

import sys
import time
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import streamlit as st

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.agent import PortfolioAgent
from src.database import DatabaseManager
from src.exposure_calculator import ExposureCalculatorTool
from src.config import GROUND_TRUTH_PATH

# Streamlit Page Config
st.set_page_config(
    page_title="Portfolio Analytics AI Agent",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Styling
st.markdown("""
<style>
    .metric-box {
        background: linear-gradient(135deg, #1E88E5 0%, #1565C0 100%);
        color: white;
        padding: 16px;
        border-radius: 10px;
        text-align: center;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }
    .badge-tool {
        background-color: #E3F2FD;
        color: #0D47A1;
        padding: 4px 8px;
        border-radius: 6px;
        font-weight: 600;
        font-size: 13px;
    }
    .stChatFloatingInputContainer {
        padding-bottom: 20px;
    }
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def get_agent():
    return PortfolioAgent()


@st.cache_resource
def get_db():
    return DatabaseManager()


agent = get_agent()
db = get_db()

# Initialize Chat History in Session State
if "messages" not in st.session_state:
    st.session_state["messages"] = [
        {
            "role": "assistant",
            "content": "Hello! I am your **Portfolio Analytics AI Agent**. Ask me any question about your investment portfolios, securities, holdings, performance, or request sector exposure breakdowns.",
            "tool": None,
            "sql": None,
            "data": None,
            "latency": None,
        }
    ]

# Sidebar
st.sidebar.title("💼 Portfolio Analytics")
st.sidebar.markdown("**AI Agent & Risk Platform**")
st.sidebar.markdown("---")

nav_choice = st.sidebar.radio(
    "Navigation",
    [
        "💬 Interactive Chat Q&A",
        "📊 Sector Exposure Analytics",
        "🗄️ Database & Schema Explorer",
        "🧪 Ground Truth Benchmark",
    ],
    index=0,
)

st.sidebar.markdown("---")
st.sidebar.markdown("### 📌 Quick Info")
st.sidebar.markdown(
    "- **Portfolios:** 13 Active/Passive Funds\n"
    "- **Securities:** 25 Equities & 5 Bonds\n"
    "- **Rule:** Bond holdings are excluded from equity sector exposure\n"
    "- **Security:** Read-only SQL safety validator active"
)

if st.sidebar.button("🗑️ Clear Chat History"):
    st.session_state["messages"] = [
        {
            "role": "assistant",
            "content": "Chat history cleared. How can I help you today?",
            "tool": None,
            "sql": None,
            "data": None,
            "latency": None,
        }
    ]
    st.rerun()

# ==============================================================================
# TAB 1: INTERACTIVE CHAT Q&A
# ==============================================================================
if nav_choice == "💬 Interactive Chat Q&A":
    st.title("💬 Portfolio Analytics AI Chat")
    st.markdown("Ask natural language questions to query the portfolio database or calculate sector exposures.")

    # Suggested Prompts Row
    st.markdown("**Suggested Questions:**")
    prompt_cols = st.columns(3)
    sample_questions = [
        "How many portfolios do we have in total?",
        "What are the names of all active portfolios?",
        "Which securities are in the Technology sector?",
        "What is the total AUM for portfolios with high target risk level?",
        "Show me the top 5 holdings by cost basis in the Growth Equity Fund",
        "What are the sector exposures for the Tech Innovation Fund?",
    ]

    clicked_sample = None
    for idx, sample in enumerate(sample_questions):
        col = prompt_cols[idx % 3]
        if col.button(sample, key=f"prompt_btn_{idx}", use_container_width=True):
            clicked_sample = sample

    st.markdown("---")

    # Display Chat History
    for msg in st.session_state["messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            
            # Show tool badge & metadata if available
            if msg.get("tool"):
                col_m1, col_m2 = st.columns([1, 1])
                with col_m1:
                    st.caption(f"🔧 **Tool Used:** `{msg['tool']}`")
                with col_m2:
                    if msg.get("latency"):
                        st.caption(f"⚡ **Latency:** `{msg['latency']:.4f}s`")

            # Show SQL query if generated
            if msg.get("sql"):
                with st.expander("🔍 View Generated SQL Query", expanded=False):
                    st.code(msg["sql"], language="sql")

            # Show Tabular Data or Exposure Chart if present
            if msg.get("data") is not None:
                data_val = msg["data"]
                if isinstance(data_val, pd.DataFrame) and not data_val.empty:
                    st.dataframe(data_val, use_container_width=True)
                elif isinstance(data_val, list) and len(data_val) > 0 and isinstance(data_val[0], dict):
                    df_chart = pd.DataFrame(data_val)
                    if "sector" in df_chart.columns and "exposure_percentage" in df_chart.columns:
                        st.dataframe(df_chart, use_container_width=True)

    # Chat Input Handling
    query_to_process = None
    chat_input = st.chat_input("Type your question here (e.g. 'What are the sector exposures for Tech Innovation Fund?')...")

    if clicked_sample:
        query_to_process = clicked_sample
    elif chat_input:
        query_to_process = chat_input

    if query_to_process:
        # 1. Append User Message
        st.session_state["messages"].append({
            "role": "user",
            "content": query_to_process,
        })
        with st.chat_message("user"):
            st.markdown(query_to_process)

        # 2. Run Agent
        with st.chat_message("assistant"):
            with st.spinner("Analyzing query and computing results..."):
                response = agent.answer_question(query_to_process)

            st.markdown(response.answer)

            # Metadata
            col_m1, col_m2 = st.columns([1, 1])
            with col_m1:
                st.caption(f"🔧 **Tool Used:** `{response.tool_used}`")
            with col_m2:
                st.caption(f"⚡ **Latency:** `{response.execution_time_seconds:.4f}s`")

            if response.sql_query:
                with st.expander("🔍 View Generated SQL Query", expanded=True):
                    st.code(response.sql_query, language="sql")

            # Render data visualizations
            if isinstance(response.raw_data, pd.DataFrame) and not response.raw_data.empty:
                st.dataframe(response.raw_data, use_container_width=True)
            elif isinstance(response.raw_data, list) and response.tool_used == "exposure_calculator":
                df_exp = pd.DataFrame(response.raw_data)
                st.dataframe(df_exp, use_container_width=True)

                # Render Donut Chart
                fig, ax = plt.subplots(figsize=(5, 3.5))
                ax.pie(
                    df_exp["exposure_percentage"],
                    labels=df_exp["sector"],
                    autopct="%1.1f%%",
                    startangle=140,
                    wedgeprops=dict(width=0.45, edgecolor="w"),
                )
                ax.set_title("Equity Sector Allocation", fontsize=11, fontweight="bold")
                st.pyplot(fig)

        # Save Assistant Message to State
        st.session_state["messages"].append({
            "role": "assistant",
            "content": response.answer,
            "tool": response.tool_used,
            "sql": response.sql_query,
            "data": response.raw_data,
            "latency": response.execution_time_seconds,
        })


# ==============================================================================
# TAB 2: SECTOR EXPOSURE ANALYTICS
# ==============================================================================
elif nav_choice == "📊 Sector Exposure Analytics":
    st.title("📊 Sector Exposure Analytics Tool")
    st.markdown(
        "Combines holding weights with security sector mappings. "
        "**Fixed-income / bond holdings are strictly ignored, and sector weights are normalized across equities.**"
    )

    portfolios = db.get_all_portfolios()
    port_dict = {f"{p['portfolio_name']} (ID: {p['portfolio_id']})": p["portfolio_id"] for p in portfolios}

    selected_label = st.selectbox("Select a Portfolio:", list(port_dict.keys()), index=2)
    selected_pid = port_dict[selected_label]

    exposure_tool = ExposureCalculatorTool(db)
    result = exposure_tool.calculate_exposure(selected_pid)

    # Scorecard Metrics Row
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Portfolio ID", result["portfolio_id"])
    m2.metric("Equity Holdings Count", result["total_equity_holdings"])
    m3.metric("Total Equity Weight", f"{result['total_equity_weight'] * 100:.1f}%")
    m4.metric("Excluded Bond Holdings", f"{result['excluded_bonds_count']} bonds")

    st.markdown("---")

    if result["sector_exposures"]:
        col_table, col_chart = st.columns([1, 1])

        df_exp = pd.DataFrame(result["sector_exposures"])

        with col_table:
            st.subheader("📋 Sector Breakdown Table")
            st.dataframe(result["table"], use_container_width=True)
            st.text(result["summary"])

        with col_chart:
            st.subheader("🍩 Visual Distribution")
            fig, ax = plt.subplots(figsize=(6, 5))
            sectors = df_exp["sector"]
            percentages = df_exp["exposure_percentage"]

            wedges, texts, autotexts = ax.pie(
                percentages,
                labels=sectors,
                autopct="%1.1f%%",
                startangle=140,
                wedgeprops=dict(width=0.45, edgecolor="w"),
            )
            plt.setp(autotexts, size=9, weight="bold")
            plt.setp(texts, size=10)
            ax.set_title(f"Equity Sector Exposure: {result['portfolio_name']}", fontsize=12, fontweight="bold")
            st.pyplot(fig)

        # Show Underlying Holdings Expander
        with st.expander("🔎 View All Underlying Holdings for this Portfolio"):
            q_holdings = """
            SELECT h.holding_id, s.symbol, s.company_name, s.asset_type, 
                   COALESCE(sec.sector_name, 'N/A (Bond)') as sector,
                   h.quantity, s.current_price, h.current_weight, h.cost_basis
            FROM holdings h
            JOIN securities s ON h.security_id = s.security_id
            LEFT JOIN sectors sec ON s.sector_id = sec.sector_id
            WHERE h.portfolio_id = ?
            ORDER BY s.asset_type DESC, h.current_weight DESC;
            """
            df_h, _ = db.execute_query(q_holdings, params=(selected_pid,))
            st.dataframe(df_h, use_container_width=True)
    else:
        st.info("This portfolio contains no equity holdings.")


# ==============================================================================
# TAB 3: DATABASE & SCHEMA EXPLORER
# ==============================================================================
elif nav_choice == "🗄️ Database & Schema Explorer":
    st.title("🗄️ Database & Schema Explorer")
    st.markdown("Inspect loaded SQLite tables, schema definitions, and run safe read-only SQL queries.")

    tables = db.get_table_names()
    selected_tbl = st.selectbox("Select Table to Inspect:", tables, index=tables.index("portfolios") if "portfolios" in tables else 0)

    if selected_tbl:
        c1, c2 = st.columns([1, 3])
        with c1:
            st.subheader("Schema Columns")
            schema_info = db.get_table_schema(selected_tbl)
            st.dataframe(pd.DataFrame(schema_info)[["name", "type", "pk", "notnull"]], use_container_width=True)

        with c2:
            st.subheader(f"Data Preview: `{selected_tbl}`")
            df_preview, _ = db.execute_query(f"SELECT * FROM {selected_tbl} LIMIT 50;")
            st.dataframe(df_preview, use_container_width=True)
            st.caption(f"Showing up to 50 records from table '{selected_tbl}'.")

    st.markdown("---")
    st.subheader("🛡️ Safe SQL Playground")
    st.markdown("Write and execute custom read-only queries (SELECT / WITH). Mutations are automatically blocked.")

    default_query = "SELECT p.portfolio_name, p.target_risk_level, p.total_aum, p.status FROM portfolios p WHERE p.status = 'Active';"
    user_sql = st.text_area("SQL Query:", value=default_query, height=100)

    if st.button("Execute SQL Query", type="primary"):
        try:
            res_df, duration = db.execute_query(user_sql)
            st.success(f"Query executed successfully in {duration:.4f}s ({len(res_df)} rows returned)")
            st.dataframe(res_df, use_container_width=True)
        except Exception as e:
            st.error(f"SQL Execution Error: {e}")


# ==============================================================================
# TAB 4: GROUND TRUTH BENCHMARK EVALUATOR
# ==============================================================================
elif nav_choice == "🧪 Ground Truth Benchmark":
    st.title("🧪 Ground Truth Benchmark Suite")
    st.markdown("Run automated evaluation of the agent across all 10 ground truth questions.")

    if st.button("🚀 Run Full Benchmark Suite", type="primary"):
        import evaluate
        with st.spinner("Executing 10 evaluation test cases..."):
            summary = evaluate.evaluate_agent(GROUND_TRUTH_PATH)

        st.subheader("Evaluation Scorecards")
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Overall Accuracy", f"{summary['accuracy_percentage']:.1f}%")
        b2.metric("Tests Passed", f"{summary['passed']} / {summary['total_questions']}")
        b3.metric("Tool Routing Accuracy", f"{summary['tool_routing_accuracy_percentage']:.1f}%")
        b4.metric("Avg Latency", f"{summary['average_latency_seconds']:.4f}s")

        st.markdown("### Test Case Results Breakdown")
        results_df = pd.DataFrame(summary["results"])[[
            "id", "type", "overall_pass", "actual_tool", "latency_seconds", "question", "match_reason"
        ]].rename(columns={
            "id": "ID",
            "type": "Test Type",
            "overall_pass": "Status",
            "actual_tool": "Tool Used",
            "latency_seconds": "Latency (s)",
            "question": "Question",
            "match_reason": "Verification Note",
        })
        results_df["Status"] = results_df["Status"].apply(lambda p: "✅ PASS" if p else "❌ FAIL")
        st.dataframe(results_df, use_container_width=True)
