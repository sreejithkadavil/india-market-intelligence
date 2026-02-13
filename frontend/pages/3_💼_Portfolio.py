"""Portfolio Health Analyzer - Analyze your stock portfolio."""
import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os
import json

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="Portfolio - India Market Intelligence", page_icon="💼", layout="wide")


def api_get(endpoint, params=None, timeout=45):
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to backend API. Start FastAPI server first.")
        return None
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


def api_post(endpoint, json_data=None, timeout=60):
    try:
        resp = requests.post(f"{API_BASE}{endpoint}", json=json_data, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to backend API. Start FastAPI server first.")
        return None
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


def format_inr(value):
    if value is None:
        return "N/A"
    if isinstance(value, (int, float)):
        if abs(value) >= 10000000:  # 1 Cr
            return f"₹{value / 10000000:.2f} Cr"
        elif abs(value) >= 100000:  # 1 Lakh
            return f"₹{value / 100000:.2f} L"
        return f"₹{value:,.2f}"
    return str(value)


st.title("💼 Portfolio Health Analyzer")
st.markdown("Analyze your portfolio with AI-powered insights, sector allocation, and risk metrics")
st.markdown("---")

# Input methods
tab_manual, tab_csv, tab_sample = st.tabs(["✏️ Manual Entry", "📄 CSV Upload", "🎯 Sample Portfolio"])

holdings = []

with tab_manual:
    st.markdown("### Add Your Holdings")
    st.markdown("Enter your stock holdings below. Click '+' to add more rows.")

    # Dynamic holding entry
    if "num_holdings" not in st.session_state:
        st.session_state.num_holdings = 3

    for i in range(st.session_state.num_holdings):
        col_sym, col_qty, col_price, col_date = st.columns([2, 1, 1, 2])
        with col_sym:
            symbol = st.text_input(f"Symbol", key=f"sym_{i}", placeholder="RELIANCE")
        with col_qty:
            qty = st.number_input(f"Qty", key=f"qty_{i}", min_value=0, value=0, step=1)
        with col_price:
            price = st.number_input(f"Avg Price (₹)", key=f"price_{i}", min_value=0.0, value=0.0, step=10.0)
        with col_date:
            pdate = st.date_input(f"Purchase Date", key=f"date_{i}")

        if symbol and qty > 0 and price > 0:
            holdings.append({
                "symbol": symbol.upper().strip(),
                "quantity": int(qty),
                "avg_price": float(price),
                "purchase_date": str(pdate),
                "exchange": "NSE",
            })

    col_add, col_remove = st.columns(2)
    with col_add:
        if st.button("➕ Add Row"):
            st.session_state.num_holdings += 1
            st.rerun()
    with col_remove:
        if st.session_state.num_holdings > 1 and st.button("➖ Remove Row"):
            st.session_state.num_holdings -= 1
            st.rerun()

    if holdings:
        st.success(f"{len(holdings)} holdings ready for analysis")
        if st.button("🤖 Analyze Portfolio", key="analyze_manual", type="primary"):
            with st.spinner("Analyzing portfolio... Fetching market data and generating AI insights..."):
                result = api_post("/api/portfolio/analyze", holdings, timeout=120)
                if result:
                    st.session_state["portfolio_result"] = result

with tab_csv:
    st.markdown("### Upload Portfolio CSV")
    st.markdown("Upload a CSV file with columns: `symbol`, `quantity`, `avg_price`, `purchase_date`")

    st.markdown("**Example CSV format:**")
    st.code("""symbol,quantity,avg_price,purchase_date,exchange
RELIANCE,10,2400,2024-06-15,NSE
TCS,5,3600,2024-03-20,NSE
HDFCBANK,20,1550,2024-01-10,NSE""")

    uploaded_file = st.file_uploader("Choose CSV file", type="csv", key="csv_upload")

    if uploaded_file:
        try:
            df = pd.read_csv(uploaded_file)
            st.markdown("**Preview:**")
            st.dataframe(df.head(), use_container_width=True, hide_index=True)

            csv_holdings = []
            for _, row in df.iterrows():
                csv_holdings.append({
                    "symbol": str(row.get("symbol", "")).strip().upper(),
                    "quantity": int(row.get("quantity", 0)),
                    "avg_price": float(row.get("avg_price", 0)),
                    "purchase_date": str(row.get("purchase_date", "2024-01-01")),
                    "exchange": str(row.get("exchange", "NSE")).strip().upper(),
                })

            st.success(f"Found {len(csv_holdings)} holdings in CSV")
            if st.button("🤖 Analyze CSV Portfolio", key="analyze_csv", type="primary"):
                with st.spinner("Analyzing portfolio..."):
                    result = api_post("/api/portfolio/analyze", csv_holdings, timeout=120)
                    if result:
                        st.session_state["portfolio_result"] = result
        except Exception as e:
            st.error(f"Error reading CSV: {e}")

with tab_sample:
    st.markdown("### Sample Portfolio (Demo)")
    st.markdown("Try the analyzer with a sample Indian stock portfolio")

    sample_data = api_get("/api/portfolio/sample")
    if sample_data:
        sample_holdings = sample_data.get("holdings", [])
        if sample_holdings:
            df_sample = pd.DataFrame(sample_holdings)
            st.dataframe(df_sample, use_container_width=True, hide_index=True)

            if st.button("🤖 Analyze Sample Portfolio", key="analyze_sample", type="primary"):
                with st.spinner("Analyzing sample portfolio..."):
                    result = api_post("/api/portfolio/analyze", sample_holdings, timeout=120)
                    if result:
                        st.session_state["portfolio_result"] = result

# Display results
st.markdown("---")

result = st.session_state.get("portfolio_result")
if result and not result.get("error"):
    st.markdown("## 📊 Portfolio Analysis Results")

    # Summary metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        total_invested = result.get("total_invested", 0)
        st.metric("Total Invested", format_inr(total_invested))
    with col2:
        current_value = result.get("current_value", 0)
        st.metric("Current Value", format_inr(current_value))
    with col3:
        total_pnl = result.get("total_pnl", 0)
        pnl_pct = result.get("total_pnl_pct", 0)
        st.metric(
            "Total P&L",
            format_inr(total_pnl),
            delta=f"{pnl_pct:.2f}%" if isinstance(pnl_pct, (int, float)) else "N/A",
        )
    with col4:
        beta = result.get("portfolio_beta", 1.0)
        st.metric("Portfolio Beta", f"{beta:.2f}" if isinstance(beta, (int, float)) else "N/A")

    # Holdings detail table
    st.markdown("### 📋 Holdings Detail")
    holdings_data = result.get("holdings", [])
    if holdings_data:
        df_h = pd.DataFrame(holdings_data)
        display_cols = {
            "symbol": "Symbol",
            "name": "Name",
            "quantity": "Qty",
            "avg_price": "Avg Price",
            "current_price": "Current Price",
            "pnl": "P&L",
            "pnl_pct": "P&L %",
            "weight": "Weight %",
            "sector": "Sector",
        }
        available = {k: v for k, v in display_cols.items() if k in df_h.columns}
        df_display = df_h[list(available.keys())].rename(columns=available)

        for col in ["Avg Price", "Current Price", "P&L"]:
            if col in df_display.columns:
                df_display[col] = df_display[col].apply(
                    lambda x: f"₹{x:,.2f}" if isinstance(x, (int, float)) else "N/A"
                )
        for col in ["P&L %", "Weight %"]:
            if col in df_display.columns:
                df_display[col] = df_display[col].apply(
                    lambda x: f"{x:.2f}%" if isinstance(x, (int, float)) else "N/A"
                )

        st.dataframe(df_display, use_container_width=True, hide_index=True)

    # Charts
    col_chart1, col_chart2 = st.columns(2)

    # Sector Allocation Pie Chart
    sector_alloc = result.get("sector_allocation", {})
    if sector_alloc:
        with col_chart1:
            st.markdown("### 🥧 Sector Allocation")
            fig_sector = px.pie(
                names=list(sector_alloc.keys()),
                values=list(sector_alloc.values()),
                title="Portfolio Sector Distribution",
                color_discrete_sequence=px.colors.qualitative.Set3,
            )
            fig_sector.update_traces(textposition='inside', textinfo='percent+label')
            fig_sector.update_layout(height=400)
            st.plotly_chart(fig_sector, use_container_width=True)

    # Holdings Weight Bar Chart
    if holdings_data:
        with col_chart2:
            st.markdown("### 📊 Holdings Weight")
            weights = [
                {"Symbol": h.get("symbol", "?"), "Weight": h.get("weight", 0)}
                for h in holdings_data
                if isinstance(h.get("weight"), (int, float))
            ]
            if weights:
                df_w = pd.DataFrame(weights).sort_values("Weight", ascending=True)
                fig_weight = px.bar(
                    df_w,
                    x="Weight",
                    y="Symbol",
                    orientation="h",
                    title="Stock Weights in Portfolio",
                    color="Weight",
                    color_continuous_scale="viridis",
                )
                fig_weight.update_layout(height=400, showlegend=False)
                st.plotly_chart(fig_weight, use_container_width=True)

    # Risk metrics
    st.markdown("### ⚠️ Risk Metrics")
    risk_cols = st.columns(4)
    with risk_cols[0]:
        div_score = result.get("diversification_score", 0)
        st.metric(
            "Diversification Score",
            f"{div_score:.1f}/10" if isinstance(div_score, (int, float)) else "N/A"
        )
    with risk_cols[1]:
        concentration = result.get("concentration_risk", "")
        st.metric("Concentration Risk", concentration or "N/A")
    with risk_cols[2]:
        num_sectors = len(sector_alloc) if sector_alloc else 0
        st.metric("Sectors", num_sectors)
    with risk_cols[3]:
        num_holdings = len(holdings_data) if holdings_data else 0
        st.metric("Holdings", num_holdings)

    # AI Analysis
    ai_analysis = result.get("ai_analysis", "")
    if ai_analysis:
        st.markdown("### 🤖 AI Portfolio Analysis")
        st.markdown(ai_analysis)

elif result and result.get("error"):
    st.error(f"Error: {result['error']}")
