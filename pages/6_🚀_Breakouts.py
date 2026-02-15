"""Technical Breakout Scanner — Find stocks breaking bullish conditions RIGHT NOW."""
import streamlit as st
import requests
import pandas as pd
import os

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="Breakout Scanner - India Market Intelligence", page_icon="🚀", layout="wide")


def api_get(endpoint, params=None, timeout=180):
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to backend API. Start FastAPI server first.")
        return None
    except requests.exceptions.Timeout:
        st.warning("Scan timed out — try scanning a smaller universe (Nifty 50).")
        return None
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


# Signal type descriptions and colors
SIGNAL_INFO = {
    "golden_cross": {"emoji": "✝️", "name": "Golden Cross", "color": "#FFD700", "desc": "EMA 50 crossed above EMA 200 — major bullish trend reversal"},
    "macd_crossover": {"emoji": "📈", "name": "MACD Crossover", "color": "#00E676", "desc": "MACD line crossed above signal line — momentum turning bullish"},
    "rsi_reversal": {"emoji": "🔄", "name": "RSI Reversal", "color": "#2979FF", "desc": "RSI bounced from oversold or crossed 50 — buying pressure returning"},
    "bollinger_breakout": {"emoji": "💥", "name": "Bollinger Breakout", "color": "#FF6D00", "desc": "Price broke above upper Bollinger Band after squeeze — explosive move"},
    "volume_breakout": {"emoji": "🔊", "name": "Volume Breakout", "color": "#D500F9", "desc": "Price up on 2x+ average volume — strong institutional interest"},
    "52w_high_breakout": {"emoji": "🏔️", "name": "52-Week High", "color": "#00BFA5", "desc": "Price at or near 52-week high — highest conviction breakout"},
    "supertrend_flip": {"emoji": "🔀", "name": "SuperTrend Flip", "color": "#FF1744", "desc": "SuperTrend indicator flipped bullish — trend reversal confirmed"},
    "ema_stack_bullish": {"emoji": "📊", "name": "EMA Stack", "color": "#76FF03", "desc": "Price > EMA20 > EMA50 > EMA200 — perfect bullish alignment"},
    "adx_strong_trend": {"emoji": "💪", "name": "Strong ADX Trend", "color": "#FFAB00", "desc": "ADX > 25 with +DI dominating — powerful directional move underway"},
    "stochastic_cross": {"emoji": "🔃", "name": "Stochastic Cross", "color": "#00B0FF", "desc": "%K crossed above %D — short-term bullish momentum trigger"},
}

# Page header
st.markdown("# 🚀 Technical Breakout Scanner")
st.markdown("### Stocks breaking bullish technical conditions **right now**")
st.markdown("Scans for Golden Cross, MACD crossover, RSI reversal, volume surges, 52-week highs, SuperTrend flips, and more.")
st.markdown("---")

# Controls
col_universe, col_scan = st.columns([2, 1])
with col_universe:
    universe = st.radio(
        "Stock Universe",
        ["Nifty 50 (fastest)", "Nifty 100", "All 200+ (Nifty + Midcap)", "SmallCap 250", "Full Universe 500+ (incl SmallCap)"],
        index=1,
        horizontal=True,
    )
with col_scan:
    st.markdown("##")
    scan_btn = st.button("🔍 SCAN NOW", type="primary", use_container_width=True)

# Map selection to API param
universe_map = {
    "Nifty 50 (fastest)": "nifty50",
    "Nifty 100": "nifty100",
    "All 200+ (Nifty + Midcap)": "all",
    "SmallCap 250": "smallcap",
    "Full Universe 500+ (incl SmallCap)": "all_with_smallcap",
}
stock_list = universe_map[universe]

if scan_btn:
    scan_time = "1-3 min" if "50" in universe or "100" in universe else "5-10 min" if "500" in universe else "3-5 min"
    with st.spinner(f"⏳ Scanning {universe} for bullish breakouts... ({scan_time})"):
        data = api_get("/api/breakouts/scan", params={"stock_list": stock_list}, timeout=300)

    if data:
        st.session_state["breakout_data"] = data

# Display results
data = st.session_state.get("breakout_data")

if data and not data.get("error"):
    total_scanned = data.get("total_scanned", 0)
    total_breakouts = data.get("total_breakouts", 0)
    category_counts = data.get("category_counts", {})
    breakout_stocks = data.get("breakout_stocks", [])

    # Summary metrics
    st.markdown("---")
    st.markdown("## 📊 Scan Results")

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric("Stocks Scanned", total_scanned)
    with m2:
        st.metric("Breakouts Found", total_breakouts, delta=f"{total_breakouts/max(total_scanned,1)*100:.0f}%")
    with m3:
        multi_signal = len([s for s in breakout_stocks if s.get("signal_count", 0) >= 3])
        st.metric("Multi-Signal (3+)", multi_signal, help="Stocks with 3+ simultaneous bullish signals — highest conviction")
    with m4:
        high_conf = len([s for s in breakout_stocks if s.get("confidence", 0) >= 60])
        st.metric("High Confidence (60%+)", high_conf)

    # Signal category summary
    st.markdown("### 🏷️ Breakout Categories")
    cat_cols = st.columns(5)
    for i, (cat_key, count) in enumerate(sorted(category_counts.items(), key=lambda x: x[1], reverse=True)):
        info = SIGNAL_INFO.get(cat_key, {"emoji": "📌", "name": cat_key, "color": "#999"})
        with cat_cols[i % 5]:
            st.markdown(
                f'<div style="background:{info["color"]}22; border-left:4px solid {info["color"]}; '
                f'padding:8px 12px; border-radius:4px; margin-bottom:8px;">'
                f'<b>{info["emoji"]} {info["name"]}</b><br>'
                f'<span style="font-size:1.5rem; font-weight:bold;">{count}</span> stocks'
                f'</div>',
                unsafe_allow_html=True,
            )

    # ========== TOP BREAKOUT STOCKS ==========
    st.markdown("---")
    st.markdown("## 🏆 Top Breakout Stocks (Ranked by Signal Strength)")
    st.markdown("*Stocks with the most bullish signals firing simultaneously. More signals = higher conviction.*")

    if breakout_stocks:
        for i, stock in enumerate(breakout_stocks[:30]):
            symbol = stock.get("symbol", "?")
            price = stock.get("price", 0)
            change = stock.get("change_pct", 0)
            signals = stock.get("signal_details", [])
            signal_count = stock.get("signal_count", 0)
            confidence = stock.get("confidence", 0)
            sector = stock.get("sector", "")

            # Confidence color
            if confidence >= 70:
                conf_color = "#00E676"
                conf_label = "HIGH"
            elif confidence >= 40:
                conf_color = "#FFAB00"
                conf_label = "MODERATE"
            else:
                conf_color = "#2979FF"
                conf_label = "LOW"

            change_color = "#00E676" if change > 0 else "#FF1744" if change < 0 else "#999"
            change_arrow = "▲" if change > 0 else "▼" if change < 0 else "—"

            with st.container():
                # Header row
                hc1, hc2, hc3, hc4, hc5 = st.columns([2, 1.5, 1, 1.5, 1.5])

                with hc1:
                    st.markdown(
                        f'<span style="font-size:1.3rem; font-weight:bold;">{i+1}. {symbol}</span> '
                        f'<span style="color:#888; font-size:0.85rem;">{sector}</span>',
                        unsafe_allow_html=True,
                    )
                with hc2:
                    st.markdown(
                        f'<span style="font-size:1.1rem;">₹{price:,.2f}</span> '
                        f'<span style="color:{change_color}; font-weight:bold;">{change_arrow} {change:+.2f}%</span>',
                        unsafe_allow_html=True,
                    )
                with hc3:
                    st.markdown(
                        f'<span style="font-size:1.1rem; font-weight:bold;">{signal_count} signals</span>',
                        unsafe_allow_html=True,
                    )
                with hc4:
                    st.markdown(
                        f'<span style="background:{conf_color}; color:#000; padding:3px 10px; '
                        f'border-radius:12px; font-weight:bold; font-size:0.85rem;">'
                        f'{conf_label} {confidence:.0f}%</span>',
                        unsafe_allow_html=True,
                    )
                with hc5:
                    # Signal type badges
                    signal_types = stock.get("signals", [])
                    badges = ""
                    for st_type in signal_types:
                        info = SIGNAL_INFO.get(st_type, {"emoji": "📌", "color": "#999"})
                        badges += f'<span title="{info.get("name", st_type)}" style="background:{info["color"]}33; border:1px solid {info["color"]}; padding:1px 6px; border-radius:8px; font-size:0.75rem; margin-right:3px;">{info["emoji"]}</span>'
                    st.markdown(badges, unsafe_allow_html=True)

                # Signal details (expandable)
                with st.expander(f"📋 Signal details for {symbol}"):
                    for sig in signals:
                        st.markdown(f"• {sig}")

                if i < min(len(breakout_stocks), 30) - 1:
                    st.divider()

    # ========== CATEGORY DETAIL TABS ==========
    st.markdown("---")
    st.markdown("## 📑 Browse by Signal Type")

    by_category = data.get("by_category", {})

    # Show only categories that have stocks
    active_cats = {k: v for k, v in by_category.items() if v}

    if active_cats:
        tab_names = []
        tab_keys = []
        for k, v in sorted(active_cats.items(), key=lambda x: len(x[1]), reverse=True):
            info = SIGNAL_INFO.get(k, {"emoji": "📌", "name": k})
            tab_names.append(f"{info['emoji']} {info['name']} ({len(v)})")
            tab_keys.append(k)

        tabs = st.tabs(tab_names)

        for tab, cat_key in zip(tabs, tab_keys):
            with tab:
                info = SIGNAL_INFO.get(cat_key, {"name": cat_key, "desc": "", "color": "#999"})
                st.markdown(f"**{info['desc']}**")
                st.markdown("")

                cat_stocks = by_category[cat_key]
                for stock in cat_stocks:
                    symbol = stock.get("symbol", "?")
                    price = stock.get("price", 0)
                    change = stock.get("change_pct", 0)
                    label = stock.get("label", "")
                    strength = stock.get("strength", 0)
                    sector = stock.get("sector", "")

                    change_emoji = "🟢" if change > 0 else "🔴" if change < 0 else "⚪"
                    bars = "█" * int(strength) + "░" * (3 - int(strength))

                    st.markdown(
                        f"{change_emoji} **{symbol}** ({sector}) — ₹{price:,.2f} ({change:+.2f}%) | "
                        f"Strength: {bars} | {label}"
                    )

elif data and data.get("error"):
    st.error(f"Scan error: {data['error']}")

else:
    # No data yet - show explanation
    st.markdown("---")
    st.markdown("### 📖 What This Scanner Detects")
    st.markdown("")

    for cat_key, info in SIGNAL_INFO.items():
        st.markdown(
            f'{info["emoji"]} **{info["name"]}** — {info["desc"]}'
        )

    st.markdown("")
    st.markdown("---")
    st.info("👆 Select a stock universe and click **SCAN NOW** to find stocks with bullish breakouts.")
    st.caption("⚠️ This is for educational purposes only. Not investment advice. Always do your own research.")
