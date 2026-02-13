"""India Market Intelligence Dashboard - Streamlit Entry Point."""
import streamlit as st
import requests
import os

# Page config must be first Streamlit command
st.set_page_config(
    page_title="India Market Intelligence",
    page_icon="🇮🇳",
    layout="wide",
    initial_sidebar_state="expanded",
)

# API base URL
API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1a1a2e;
        margin-bottom: 0;
    }
    .sub-header {
        font-size: 1rem;
        color: #6c757d;
        margin-top: -10px;
    }
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1.2rem;
        border-radius: 12px;
        color: white;
        text-align: center;
    }
    .metric-value {
        font-size: 1.8rem;
        font-weight: 700;
    }
    .metric-label {
        font-size: 0.85rem;
        opacity: 0.85;
    }
    .positive { color: #00c853; }
    .negative { color: #ff1744; }
    .neutral { color: #ffc107; }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        padding: 10px 20px;
        border-radius: 8px 8px 0 0;
    }
    div[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #1a1a2e 0%, #16213e 100%);
    }
    div[data-testid="stSidebar"] .stMarkdown {
        color: #e0e0e0;
    }
</style>
""", unsafe_allow_html=True)


def api_get(endpoint: str, params: dict = None, timeout: int = 30):
    """Make GET request to backend API."""
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to backend API. Make sure the FastAPI server is running on port 8000.")
        return None
    except requests.exceptions.Timeout:
        st.warning("Request timed out. The server might be processing a large request.")
        return None
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


def api_post(endpoint: str, json_data: dict = None, timeout: int = 60):
    """Make POST request to backend API."""
    try:
        resp = requests.post(f"{API_BASE}{endpoint}", json=json_data, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to backend API. Make sure the FastAPI server is running on port 8000.")
        return None
    except requests.exceptions.Timeout:
        st.warning("Request timed out. The server might be processing a large request.")
        return None
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


# Sidebar
with st.sidebar:
    st.markdown("### 🇮🇳 India Market Intelligence")
    st.markdown("---")
    st.markdown("**AI-Powered Analysis**")
    st.markdown("For Indian Retail Investors")
    st.markdown("---")

    # Navigation info
    st.markdown("#### 📑 Pages")
    st.markdown("""
    - **Dashboard** - Market Overview
    - **Screener** - Smart Stock Search
    - **Portfolio** - Health Analyzer
    - **News** - Impact Analysis
    - **Technical** - Chart Analysis
    """)

    st.markdown("---")
    st.markdown("#### ⚙️ Settings")

    # Watchlist symbols
    default_symbols = "RELIANCE,TCS,HDFCBANK,INFY,ICICIBANK"
    watchlist_input = st.text_input(
        "Watchlist Symbols",
        value=st.session_state.get("watchlist_symbols", default_symbols),
        help="Comma-separated NSE symbols",
    )
    st.session_state["watchlist_symbols"] = watchlist_input

    st.markdown("---")
    st.caption("Built with Claude AI + FastAPI + Streamlit")
    st.caption("Data: Yahoo Finance, NSE, RSS Feeds")


# Main page content
st.markdown('<p class="main-header">🇮🇳 India Market Intelligence</p>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">AI-powered stock market analysis for Indian retail investors</p>', unsafe_allow_html=True)
st.markdown("---")

# Quick market overview on home page
st.markdown("### 🌍 Market Overview")

with st.spinner("Loading market data..."):
    overview = api_get("/api/market-overview", timeout=45)

if overview:
    global_data = overview.get("global_markets", {})
    sectors = overview.get("sector_performance", {})

    # Global indices
    if global_data:
        st.markdown("#### Global & India Indices")
        cols = st.columns(4)
        for i, (name, data) in enumerate(global_data.items()):
            if isinstance(data, dict):
                price = data.get("price", "N/A")
                change = data.get("change_pct", 0)
                color = "positive" if change and change > 0 else "negative" if change and change < 0 else "neutral"
                arrow = "▲" if change and change > 0 else "▼" if change and change < 0 else "—"

                with cols[i % 4]:
                    st.metric(
                        label=name,
                        value=f"{price:,.2f}" if isinstance(price, (int, float)) else str(price),
                        delta=f"{change:.2f}%" if isinstance(change, (int, float)) else "N/A",
                    )

    # Sector performance
    if sectors:
        st.markdown("#### 📊 Sector Performance")
        sector_cols = st.columns(4)
        for i, (name, data) in enumerate(sectors.items()):
            if isinstance(data, dict):
                change = data.get("change_pct", 0)
                with sector_cols[i % 4]:
                    st.metric(
                        label=name.replace("Nifty ", "").replace("NIFTY ", ""),
                        value=f"{data.get('price', 'N/A')}",
                        delta=f"{change:.2f}%" if isinstance(change, (int, float)) else "N/A",
                    )
else:
    st.info("Start the FastAPI backend to see market data: `uvicorn backend.api.main:app --reload`")

# Quick links
st.markdown("---")
st.markdown("### 🚀 Quick Actions")
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.markdown("#### 📋 Morning Brief")
    st.markdown("Get your AI-powered morning market intelligence briefing")
    if st.button("Get Morning Brief", key="home_brief"):
        st.switch_page("frontend/pages/1_📊_Dashboard.py")

with col2:
    st.markdown("#### 🔍 Stock Screener")
    st.markdown("Search stocks using natural language powered by AI")
    if st.button("Open Screener", key="home_screener"):
        st.switch_page("frontend/pages/2_🔍_Screener.py")

with col3:
    st.markdown("#### 💼 Portfolio")
    st.markdown("Analyze your portfolio health with AI insights")
    if st.button("Analyze Portfolio", key="home_portfolio"):
        st.switch_page("frontend/pages/3_💼_Portfolio.py")

with col4:
    st.markdown("#### 📰 News Impact")
    st.markdown("Track news and their impact on your stocks")
    if st.button("View News", key="home_news"):
        st.switch_page("frontend/pages/4_📰_News.py")
