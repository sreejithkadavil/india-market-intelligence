"""Morning Intelligence Brief - Dashboard Page."""
import streamlit as st
import requests
import os
from datetime import datetime

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="Dashboard - India Market Intelligence", page_icon="📊", layout="wide")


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


st.title("📊 Morning Intelligence Brief")
st.markdown("AI-powered morning market briefing with global cues, India market data, and personalized watchlist analysis")
st.markdown("---")

# Watchlist config
default_symbols = st.session_state.get("watchlist_symbols", "RELIANCE,TCS,HDFCBANK,INFY,ICICIBANK")
symbols_input = st.text_input(
    "Enter watchlist symbols (comma-separated)",
    value=default_symbols,
    help="NSE stock symbols e.g. RELIANCE,TCS,HDFCBANK",
)

col_btn1, col_btn2 = st.columns([1, 5])
with col_btn1:
    generate_brief = st.button("🤖 Generate Morning Brief", type="primary", use_container_width=True)

if generate_brief or st.session_state.get("brief_data"):
    if generate_brief:
        with st.spinner("Generating AI-powered morning brief... This may take 30-60 seconds..."):
            params = {"symbols": symbols_input} if symbols_input else {}
            data = api_get("/api/brief/morning", params=params, timeout=90)
            if data:
                st.session_state["brief_data"] = data

    data = st.session_state.get("brief_data")
    if data:
        # Timestamp
        timestamp = data.get("timestamp", "")
        if timestamp:
            st.caption(f"Generated at: {timestamp}")

        # Global Markets Section
        st.markdown("### 🌍 Global Market Cues")
        global_markets = data.get("global_markets", {})
        if global_markets:
            cols = st.columns(min(len(global_markets), 4))
            for i, (name, mkt) in enumerate(global_markets.items()):
                if isinstance(mkt, dict):
                    with cols[i % 4]:
                        price = mkt.get("price", 0)
                        change = mkt.get("change_pct", 0)
                        st.metric(
                            label=name,
                            value=f"{price:,.2f}" if isinstance(price, (int, float)) else str(price),
                            delta=f"{change:.2f}%" if isinstance(change, (int, float)) else "N/A",
                        )

        # India Market Section
        st.markdown("### 🇮🇳 India Market")
        india_data = data.get("india_market", {})
        if india_data:
            india_cols = st.columns(min(len(india_data), 3))
            for i, (name, mkt) in enumerate(india_data.items()):
                if isinstance(mkt, dict):
                    with india_cols[i % 3]:
                        price = mkt.get("price", 0)
                        change = mkt.get("change_pct", 0)
                        st.metric(
                            label=name,
                            value=f"{price:,.2f}" if isinstance(price, (int, float)) else str(price),
                            delta=f"{change:.2f}%" if isinstance(change, (int, float)) else "N/A",
                        )

        # Watchlist Impact
        st.markdown("### 📋 Watchlist Impact")
        watchlist = data.get("watchlist_impact", [])
        if watchlist:
            wl_cols = st.columns(min(len(watchlist), 4))
            for i, stock in enumerate(watchlist):
                with wl_cols[i % 4]:
                    change = stock.get("change_pct", 0)
                    st.metric(
                        label=f"{stock.get('symbol', '?')}",
                        value=f"₹{stock.get('price', 0):,.2f}" if isinstance(stock.get('price'), (int, float)) else "N/A",
                        delta=f"{change:.2f}%" if isinstance(change, (int, float)) else "N/A",
                        help=stock.get("name", ""),
                    )

        # Sector Performance
        st.markdown("### 📊 Sector Performance")
        sectors = data.get("sectors", {})
        if sectors:
            sector_cols = st.columns(min(len(sectors), 4))
            for i, (name, sec_data) in enumerate(sectors.items()):
                if isinstance(sec_data, dict):
                    with sector_cols[i % 4]:
                        change = sec_data.get("change_pct", 0)
                        st.metric(
                            label=name.replace("Nifty ", "").replace("NIFTY ", ""),
                            value=f"{sec_data.get('price', 'N/A')}",
                            delta=f"{change:.2f}%" if isinstance(change, (int, float)) else "N/A",
                        )

        # Latest News
        st.markdown("### 📰 Latest Market News")
        news = data.get("news", [])
        if news:
            for n in news[:5]:
                with st.container():
                    col_news, col_src = st.columns([4, 1])
                    with col_news:
                        headline = n.get("headline", "No headline")
                        link = n.get("link", "")
                        if link:
                            st.markdown(f"**[{headline}]({link})**")
                        else:
                            st.markdown(f"**{headline}**")
                    with col_src:
                        st.caption(n.get("source", ""))
                        st.caption(n.get("published", ""))

        # AI Brief
        st.markdown("### 🤖 AI Intelligence Brief")
        ai_brief = data.get("ai_brief", "")
        if ai_brief:
            st.markdown(ai_brief)
        else:
            st.info("AI brief not available. Make sure ANTHROPIC_API_KEY is set in .env")

else:
    st.info("Click 'Generate Morning Brief' to get your AI-powered market intelligence briefing.")

    # Show quick market data in the meantime
    with st.spinner("Loading market overview..."):
        overview = api_get("/api/market-overview", timeout=30)

    if overview:
        global_data = overview.get("global_markets", {})
        if global_data:
            st.markdown("### Quick Market Snapshot")
            cols = st.columns(4)
            for i, (name, mkt) in enumerate(global_data.items()):
                if isinstance(mkt, dict):
                    with cols[i % 4]:
                        price = mkt.get("price", 0)
                        change = mkt.get("change_pct", 0)
                        st.metric(
                            label=name,
                            value=f"{price:,.2f}" if isinstance(price, (int, float)) else str(price),
                            delta=f"{change:.2f}%" if isinstance(change, (int, float)) else "N/A",
                        )
