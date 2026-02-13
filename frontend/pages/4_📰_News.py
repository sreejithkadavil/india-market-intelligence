"""News Impact Analyzer - Track market news and AI analysis."""
import streamlit as st
import requests
import pandas as pd
import os

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="News - India Market Intelligence", page_icon="📰", layout="wide")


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


st.title("📰 News Impact Analyzer")
st.markdown("Track market news and analyze their impact on stocks using AI")
st.markdown("---")

# Tabs
tab_market, tab_stock, tab_headline = st.tabs([
    "🌍 Market News",
    "📊 Stock-Specific News",
    "🔎 Headline Analyzer",
])

# Tab 1: Market News
with tab_market:
    st.markdown("### Latest Market News")
    st.markdown("Top market news with AI-powered summary")

    col_limit, col_btn = st.columns([1, 2])
    with col_limit:
        limit = st.slider("Number of news items", 5, 30, 15, key="news_limit")
    with col_btn:
        fetch_news = st.button("📰 Fetch Latest News", key="fetch_market_news", type="primary")

    if fetch_news:
        with st.spinner("Fetching market news and generating AI summary..."):
            result = api_get("/api/news/market", params={"limit": limit}, timeout=60)

        if result:
            st.session_state["market_news"] = result

    data = st.session_state.get("market_news")
    if data:
        # AI Summary
        ai_summary = data.get("ai_summary", "")
        if ai_summary:
            st.markdown("#### 🤖 AI Market Summary")
            with st.container():
                st.markdown(ai_summary)
            st.markdown("---")

        # News list
        news = data.get("news", [])
        total = data.get("total", 0)
        st.markdown(f"#### 📋 News Feed ({total} items)")

        for i, n in enumerate(news):
            with st.container():
                col_main, col_meta = st.columns([3, 1])
                with col_main:
                    headline = n.get("headline", "No headline")
                    link = n.get("link", "")
                    summary = n.get("summary", "")

                    if link:
                        st.markdown(f"**{i+1}. [{headline}]({link})**")
                    else:
                        st.markdown(f"**{i+1}. {headline}**")

                    if summary and summary != headline:
                        st.caption(summary[:200] + "..." if len(summary) > 200 else summary)

                with col_meta:
                    source = n.get("source", "Unknown")
                    published = n.get("published", "")
                    st.markdown(f"*{source}*")
                    if published:
                        st.caption(published)

                if i < len(news) - 1:
                    st.divider()

# Tab 2: Stock-Specific News
with tab_stock:
    st.markdown("### Stock News & Impact Analysis")
    st.markdown("Get news for a specific stock with AI-powered impact analysis")

    col_sym, col_exch = st.columns([2, 1])
    with col_sym:
        symbol = st.text_input(
            "Stock Symbol",
            placeholder="e.g., RELIANCE, TCS, INFY",
            key="stock_news_symbol",
        )
    with col_exch:
        exchange = st.selectbox("Exchange", ["NSE", "BSE"], key="stock_news_exchange")

    popular_stocks = ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "TATAMOTORS", "ITC"]
    st.markdown("**Quick pick:**")
    quick_cols = st.columns(len(popular_stocks))
    for i, s in enumerate(popular_stocks):
        with quick_cols[i]:
            if st.button(s, key=f"quick_stock_{s}", use_container_width=True):
                symbol = s

    if symbol:
        symbol = symbol.upper().strip()
        with st.spinner(f"Fetching news for {symbol} and analyzing impact..."):
            result = api_get(
                f"/api/news/stock/{symbol}",
                params={"exchange": exchange},
                timeout=60,
            )

        if result and not result.get("error"):
            # Stock context
            stock_data = result.get("stock_data", {})
            if stock_data:
                st.markdown(f"#### {symbol} Overview")
                sc1, sc2, sc3 = st.columns(3)
                with sc1:
                    price = stock_data.get("price")
                    st.metric(
                        "Price",
                        f"₹{price:,.2f}" if isinstance(price, (int, float)) else "N/A",
                    )
                with sc2:
                    change = stock_data.get("change_pct", 0)
                    st.metric(
                        "Change",
                        f"{change:+.2f}%" if isinstance(change, (int, float)) else "N/A",
                    )
                with sc3:
                    sector = stock_data.get("sector", "N/A")
                    st.metric("Sector", sector)

            # AI Analysis
            ai_analysis = result.get("ai_analysis", "")
            if ai_analysis:
                st.markdown("#### 🤖 AI Impact Analysis")
                st.markdown(ai_analysis)
                st.markdown("---")

            # News list
            news = result.get("news", [])
            if news:
                st.markdown(f"#### 📋 {symbol} News ({len(news)} items)")
                for i, n in enumerate(news):
                    with st.container():
                        headline = n.get("headline", "No headline")
                        link = n.get("link", "")
                        source = n.get("source", "Unknown")
                        published = n.get("published", "")

                        if link:
                            st.markdown(f"**{i+1}. [{headline}]({link})**")
                        else:
                            st.markdown(f"**{i+1}. {headline}**")

                        meta = f"*{source}*"
                        if published:
                            meta += f" | {published}"
                        st.caption(meta)

                        if i < len(news) - 1:
                            st.divider()
            else:
                st.info(f"No recent news found for {symbol}")

# Tab 3: Headline Analyzer
with tab_headline:
    st.markdown("### 🔎 Analyze a Headline")
    st.markdown("Paste any news headline to get AI-powered impact analysis")

    headline = st.text_area(
        "News Headline",
        placeholder="e.g., RBI keeps repo rate unchanged at 6.5%, signals accommodative stance",
        height=80,
        key="headline_input",
    )

    col_hl_sym, col_hl_content = st.columns([1, 3])
    with col_hl_sym:
        hl_symbol = st.text_input(
            "Related Stock (optional)",
            placeholder="e.g., SBIN",
            key="headline_symbol",
        )
    with col_hl_content:
        hl_content = st.text_area(
            "Additional Context (optional)",
            placeholder="Paste article content for deeper analysis...",
            height=80,
            key="headline_content",
        )

    if st.button("🤖 Analyze Headline", key="analyze_hl", type="primary"):
        if not headline:
            st.warning("Please enter a headline to analyze")
        else:
            payload = {
                "headline": headline,
                "symbol": hl_symbol.upper().strip() if hl_symbol else "",
                "content": hl_content or headline,
            }
            with st.spinner("AI is analyzing the headline's market impact..."):
                result = api_post("/api/news/analyze-headline", payload, timeout=60)

            if result and not result.get("error"):
                st.markdown("#### Analysis Result")

                if result.get("symbol"):
                    st.markdown(f"**Stock:** {result['symbol']}")

                ai_analysis = result.get("ai_analysis", "")
                if ai_analysis:
                    st.markdown(ai_analysis)
                else:
                    st.info("No AI analysis available. Check ANTHROPIC_API_KEY in .env")
            elif result and result.get("error"):
                st.error(result["error"])

    # Example headlines
    st.markdown("---")
    st.markdown("#### 💡 Example Headlines to Try")
    examples = [
        "Reliance Industries announces ₹75,000 crore investment in green energy",
        "TCS wins $2 billion deal with major European bank",
        "RBI raises repo rate by 25 basis points to combat inflation",
        "Adani Group stocks crash 20% after short-seller report",
        "India GDP growth hits 7.8% in Q3, beats all estimates",
    ]
    for ex in examples:
        if st.button(f"📝 {ex}", key=f"example_hl_{hash(ex)}"):
            st.session_state["headline_input"] = ex
            st.rerun()
