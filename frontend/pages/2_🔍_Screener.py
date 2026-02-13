"""Smart Stock Screener - AI-powered stock search."""
import streamlit as st
import requests
import pandas as pd
import os

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="Screener - India Market Intelligence", page_icon="🔍", layout="wide")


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
    """Format value as INR."""
    if value is None:
        return "N/A"
    if isinstance(value, (int, float)):
        return f"₹{value:,.2f}"
    return str(value)


def render_stock_table(stocks, title=""):
    """Render a styled stock table."""
    if not stocks:
        st.info("No stocks found matching criteria.")
        return

    if title:
        st.markdown(f"#### {title}")

    df = pd.DataFrame(stocks)

    # Select and rename columns
    display_cols = {
        "symbol": "Symbol",
        "name": "Name",
        "price": "Price (₹)",
        "change_pct": "Change %",
        "pe_ratio": "P/E",
        "market_cap": "Market Cap",
        "sector": "Sector",
        "fundamental_score": "Score",
        "rating": "Rating",
    }

    available = {k: v for k, v in display_cols.items() if k in df.columns}
    df_display = df[list(available.keys())].rename(columns=available)

    # Format numeric columns
    if "Price (₹)" in df_display.columns:
        df_display["Price (₹)"] = df_display["Price (₹)"].apply(
            lambda x: f"₹{x:,.2f}" if isinstance(x, (int, float)) else "N/A"
        )
    if "Change %" in df_display.columns:
        df_display["Change %"] = df_display["Change %"].apply(
            lambda x: f"{x:+.2f}%" if isinstance(x, (int, float)) else "N/A"
        )
    if "P/E" in df_display.columns:
        df_display["P/E"] = df_display["P/E"].apply(
            lambda x: f"{x:.1f}" if isinstance(x, (int, float)) else "N/A"
        )
    if "Score" in df_display.columns:
        df_display["Score"] = df_display["Score"].apply(
            lambda x: f"{x:.1f}/10" if isinstance(x, (int, float)) else "N/A"
        )

    st.dataframe(df_display, use_container_width=True, hide_index=True)
    st.caption(f"Showing {len(df_display)} stocks")


# Page header
st.title("🔍 Smart Stock Screener")
st.markdown("Search stocks using natural language. Powered by Claude AI.")
st.markdown("---")

# Tabs for different screening modes
tab_ai, tab_52w, tab_gainers, tab_sector = st.tabs([
    "🤖 AI Search",
    "📈 52-Week Highs",
    "🚀 Top Gainers",
    "🏢 By Sector",
])

# Tab 1: AI Natural Language Search
with tab_ai:
    st.markdown("### Natural Language Stock Search")
    st.markdown("Ask questions like: *'Show me large cap IT stocks with PE below 30'* or *'Find banking stocks with high dividend yield'*")

    query = st.text_input(
        "What stocks are you looking for?",
        placeholder="e.g., Show me undervalued pharma stocks with strong growth",
        key="ai_query",
    )

    example_queries = [
        "Large cap IT stocks with PE below 25",
        "Banking stocks with high ROE",
        "Undervalued pharma companies",
        "High dividend yield blue chips",
        "Mid cap stocks with revenue growth > 20%",
    ]

    st.markdown("**Quick examples:**")
    example_cols = st.columns(len(example_queries))
    for i, eq in enumerate(example_queries):
        with example_cols[i]:
            if st.button(eq, key=f"example_{i}", use_container_width=True):
                query = eq

    if query:
        with st.spinner(f"Searching: '{query}'... AI is analyzing stocks..."):
            result = api_post("/api/screener/search", {"query": query}, timeout=90)

        if result and not result.get("error"):
            # Summary
            col_total, col_filters = st.columns([1, 3])
            with col_total:
                st.metric("Stocks Found", result.get("total_found", 0))
            with col_filters:
                filters = result.get("filters_applied", {})
                if filters:
                    filter_tags = []
                    for k, v in filters.items():
                        if v and k != "keywords":
                            filter_tags.append(f"**{k}**: {v}")
                    if filter_tags:
                        st.markdown("Filters: " + " | ".join(filter_tags))

            # Stock table
            stocks = result.get("stocks", [])
            render_stock_table(stocks, f"Results for: '{query}'")

            # AI Analysis
            ai_analysis = result.get("ai_analysis", "")
            if ai_analysis:
                with st.expander("🤖 AI Analysis", expanded=True):
                    st.markdown(ai_analysis)
        elif result and result.get("error"):
            st.error(result["error"])

# Tab 2: 52-Week Highs
with tab_52w:
    st.markdown("### 📈 Stocks Near 52-Week Highs")
    st.markdown("Stocks trading within 5% of their 52-week high - potential breakout candidates")

    if st.button("Scan 52-Week Highs", key="scan_52w", type="primary"):
        with st.spinner("Scanning Nifty 100 stocks for 52-week highs..."):
            result = api_get("/api/screener/52-week-high", timeout=120)

        if result:
            stocks = result.get("stocks", [])
            total = result.get("total", 0)
            st.metric("Stocks Near 52W High", total)

            if stocks:
                df = pd.DataFrame(stocks)
                display_cols = {
                    "symbol": "Symbol",
                    "name": "Name",
                    "price": "Price (₹)",
                    "week_52_high": "52W High (₹)",
                    "pct_from_high": "% From High",
                    "change_pct": "Today %",
                    "sector": "Sector",
                }
                available = {k: v for k, v in display_cols.items() if k in df.columns}
                df_display = df[list(available.keys())].rename(columns=available)

                if "Price (₹)" in df_display.columns:
                    df_display["Price (₹)"] = df_display["Price (₹)"].apply(
                        lambda x: f"₹{x:,.2f}" if isinstance(x, (int, float)) else "N/A"
                    )
                if "52W High (₹)" in df_display.columns:
                    df_display["52W High (₹)"] = df_display["52W High (₹)"].apply(
                        lambda x: f"₹{x:,.2f}" if isinstance(x, (int, float)) else "N/A"
                    )
                if "% From High" in df_display.columns:
                    df_display["% From High"] = df_display["% From High"].apply(
                        lambda x: f"{x:+.2f}%" if isinstance(x, (int, float)) else "N/A"
                    )

                st.dataframe(df_display, use_container_width=True, hide_index=True)
            else:
                st.info("No stocks currently near their 52-week highs.")

# Tab 3: Top Gainers
with tab_gainers:
    st.markdown("### 🚀 Top Gainers Today")
    st.markdown("Stocks with >2% gains today from Nifty 100")

    if st.button("Find Top Gainers", key="scan_gainers", type="primary"):
        with st.spinner("Scanning for top gainers..."):
            result = api_get("/api/screener/top-gainers", timeout=120)

        if result:
            stocks = result.get("stocks", [])
            total = result.get("total", 0)
            st.metric("Top Gainers", total)

            if stocks:
                df = pd.DataFrame(stocks)
                display_cols = {
                    "symbol": "Symbol",
                    "name": "Name",
                    "price": "Price (₹)",
                    "change_pct": "Change %",
                    "volume": "Volume",
                    "sector": "Sector",
                }
                available = {k: v for k, v in display_cols.items() if k in df.columns}
                df_display = df[list(available.keys())].rename(columns=available)

                if "Price (₹)" in df_display.columns:
                    df_display["Price (₹)"] = df_display["Price (₹)"].apply(
                        lambda x: f"₹{x:,.2f}" if isinstance(x, (int, float)) else "N/A"
                    )
                if "Change %" in df_display.columns:
                    df_display["Change %"] = df_display["Change %"].apply(
                        lambda x: f"{x:+.2f}%" if isinstance(x, (int, float)) else "N/A"
                    )

                st.dataframe(df_display, use_container_width=True, hide_index=True)
            else:
                st.info("No stocks with >2% gains found right now. Market may be closed or flat.")

# Tab 4: Sector Search
with tab_sector:
    st.markdown("### 🏢 Stocks by Sector")

    sectors = [
        "IT", "Banking", "Pharma", "Auto", "FMCG", "Energy",
        "Metals", "Telecom", "Infra", "Realty", "Financial Services",
    ]

    selected_sector = st.selectbox("Select Sector", sectors, key="sector_select")

    if st.button("Search Sector", key="search_sector", type="primary"):
        with st.spinner(f"Fetching {selected_sector} stocks..."):
            result = api_get(f"/api/screener/sector/{selected_sector}", timeout=90)

        if result:
            stocks = result.get("stocks", [])
            total = result.get("total", 0)
            st.metric(f"{selected_sector} Stocks", total)
            render_stock_table(stocks, f"{selected_sector} Sector Stocks")
