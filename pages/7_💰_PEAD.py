"""PEAD Finder — Post-Earnings Announcement Drift Dashboard."""
import streamlit as st
import requests
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import os

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="PEAD Finder - India Market Intelligence", page_icon="💰", layout="wide")


def api_get(endpoint, params=None, timeout=300):
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to backend API. Start FastAPI server first.")
        return None
    except requests.exceptions.Timeout:
        st.warning("Scan timed out — try a smaller universe (Nifty 50).")
        return None
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


def fmt_cr(val):
    """Format large numbers in Crores."""
    if val is None:
        return "N/A"
    if isinstance(val, (int, float)):
        cr = val / 10000000
        if abs(cr) >= 1000:
            return f"₹{cr/1000:,.1f}K Cr"
        return f"₹{cr:,.0f} Cr"
    return str(val)


def fmt_growth(val):
    """Format growth percentage with color hint."""
    if val is None:
        return "N/A"
    return f"{val:+.1f}%"


def growth_color(val):
    if val is None:
        return "#888"
    return "#00E676" if val > 0 else "#FF1744" if val < 0 else "#FFC107"


# ============ PAGE HEADER ============
st.markdown("# 💰 PEAD Finder")
st.markdown("### Post-Earnings Announcement Drift — Find underpriced earnings winners")
st.markdown("""
*PEAD is one of the most persistent market anomalies: stocks that beat earnings estimates tend to
continue drifting upward for 60-90 days. This scanner finds those opportunities with QoQ/YoY growth
analysis and technical confirmation.*
""")
st.markdown("---")

# Controls
col_uni, col_scan = st.columns([2, 1])
with col_uni:
    universe = st.radio(
        "Stock Universe",
        ["Nifty 50 (fastest)", "Nifty 100", "All 200+ (Nifty + Midcap)", "SmallCap 250", "Full Universe 500+ (incl SmallCap)"],
        index=0,
        horizontal=True,
    )
with col_scan:
    st.markdown("##")
    scan_btn = st.button("🔍 SCAN EARNINGS", type="primary", use_container_width=True)

universe_map = {
    "Nifty 50 (fastest)": "nifty50",
    "Nifty 100": "nifty100",
    "All 200+ (Nifty + Midcap)": "all",
    "SmallCap 250": "smallcap",
    "Full Universe 500+ (incl SmallCap)": "all_with_smallcap",
}
stock_list = universe_map[universe]

if scan_btn:
    scan_time = "2-5 min" if "50" in universe or "100" in universe else "8-15 min" if "500" in universe else "5-8 min"
    with st.spinner(f"⏳ Scanning {universe} for earnings data, growth metrics & technicals... ({scan_time})"):
        data = api_get("/api/pead/scan", params={"stock_list": stock_list}, timeout=600)
    if data:
        st.session_state["pead_data"] = data

data = st.session_state.get("pead_data")

if data and not data.get("error"):
    all_stocks = data.get("all_stocks", [])
    positive = data.get("positive_surprise", [])
    negative = data.get("negative_surprise", [])
    growth_leaders = data.get("strong_revenue_growth", [])
    profit_surge = data.get("profit_surge", [])
    summary = data.get("summary", {})

    # ============ SUMMARY METRICS ============
    st.markdown("## 📊 Scan Summary")
    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        st.metric("Stocks Scanned", data.get("total_scanned", 0))
    with m2:
        st.metric("With Earnings Data", data.get("total_with_data", 0))
    with m3:
        st.metric("Beat Estimates ✅", summary.get("positive_surprises", 0))
    with m4:
        st.metric("Revenue Growth >15%", summary.get("strong_revenue_growth_15pct", 0))
    with m5:
        st.metric("Profit Surge >25%", summary.get("profit_surge_25pct", 0))

    # ============ TABS ============
    st.markdown("---")
    tab_ranked, tab_surprise, tab_growth, tab_profit, tab_all = st.tabs([
        "🏆 PEAD Ranked",
        "📈 Earnings Beats",
        "🚀 Revenue Growth",
        "💎 Profit Surge",
        "📋 All Results",
    ])

    # ============ TAB 1: PEAD RANKED ============
    with tab_ranked:
        st.markdown("### 🏆 Top PEAD Opportunities")
        st.markdown("*Ranked by combined score: earnings surprise + growth + technical confirmation*")

        top_pead = [s for s in all_stocks if s.get("pead_score", 0) > 20]
        top_pead.sort(key=lambda x: x.get("pead_score", 0), reverse=True)

        if not top_pead:
            st.info("No strong PEAD signals found. Try scanning a larger universe.")
        else:
            for i, stock in enumerate(top_pead[:25]):
                _render_pead_card(stock, i + 1)

    # ============ TAB 2: EARNINGS BEATS ============
    with tab_surprise:
        st.markdown("### 📈 Stocks That Beat Earnings Estimates")
        st.markdown("*Positive earnings surprises — actual EPS exceeded analyst estimates*")

        if not positive:
            st.info("No positive earnings surprises found in current scan.")
        else:
            # Summary chart
            top_beats = positive[:15]
            fig = go.Figure(go.Bar(
                x=[s["symbol"] for s in top_beats],
                y=[s.get("earnings_surprise_pct", 0) for s in top_beats],
                marker_color=["#00E676" if s.get("earnings_surprise_pct", 0) > 10 else "#69f0ae" for s in top_beats],
                text=[f"{s.get('earnings_surprise_pct', 0):+.1f}%" for s in top_beats],
                textposition="outside",
            ))
            fig.update_layout(
                title="Earnings Surprise % (Beat Estimates)",
                yaxis_title="Surprise %", height=350, template="plotly_dark",
                margin=dict(l=50, r=50, t=50, b=50),
            )
            st.plotly_chart(fig, use_container_width=True)

            for i, stock in enumerate(positive[:20]):
                _render_pead_card(stock, i + 1)

    # ============ TAB 3: REVENUE GROWTH ============
    with tab_growth:
        st.markdown("### 🚀 Revenue Growth Leaders (>15% YoY)")

        if not growth_leaders:
            st.info("No stocks with >15% YoY revenue growth found.")
        else:
            # Chart
            top_growth = growth_leaders[:15]
            fig = go.Figure(go.Bar(
                x=[s["symbol"] for s in top_growth],
                y=[s.get("revenue_yoy_growth", 0) for s in top_growth],
                marker_color="#2979FF",
                text=[f"{s.get('revenue_yoy_growth', 0):+.1f}%" for s in top_growth],
                textposition="outside",
            ))
            fig.update_layout(
                title="Revenue YoY Growth %",
                yaxis_title="Growth %", height=350, template="plotly_dark",
                margin=dict(l=50, r=50, t=50, b=50),
            )
            st.plotly_chart(fig, use_container_width=True)

            for i, stock in enumerate(growth_leaders[:20]):
                _render_pead_card(stock, i + 1)

    # ============ TAB 4: PROFIT SURGE ============
    with tab_profit:
        st.markdown("### 💎 Profit Surge (>25% Net Profit YoY Growth)")

        if not profit_surge:
            st.info("No stocks with >25% YoY profit growth found.")
        else:
            top_profit = profit_surge[:15]
            fig = go.Figure(go.Bar(
                x=[s["symbol"] for s in top_profit],
                y=[s.get("net_profit_yoy_growth", 0) for s in top_profit],
                marker_color="#D500F9",
                text=[f"{s.get('net_profit_yoy_growth', 0):+.1f}%" for s in top_profit],
                textposition="outside",
            ))
            fig.update_layout(
                title="Net Profit YoY Growth %",
                yaxis_title="Growth %", height=350, template="plotly_dark",
                margin=dict(l=50, r=50, t=50, b=50),
            )
            st.plotly_chart(fig, use_container_width=True)

            for i, stock in enumerate(profit_surge[:20]):
                _render_pead_card(stock, i + 1)

    # ============ TAB 5: ALL RESULTS TABLE ============
    with tab_all:
        st.markdown("### 📋 Complete Results Table")

        if all_stocks:
            # Build dataframe
            rows = []
            for s in all_stocks:
                tech = s.get("technicals", {})
                rows.append({
                    "Symbol": s.get("symbol"),
                    "Name": s.get("name", ""),
                    "Sector": s.get("sector", ""),
                    "Price": s.get("price"),
                    "PEAD Score": s.get("pead_score"),
                    "Surprise %": s.get("earnings_surprise_pct"),
                    "Rev QoQ %": s.get("revenue_qoq_growth"),
                    "Rev YoY %": s.get("revenue_yoy_growth"),
                    "Profit QoQ %": s.get("net_profit_qoq_growth"),
                    "Profit YoY %": s.get("net_profit_yoy_growth"),
                    "EBITDA Margin": s.get("ebitda_margin"),
                    "P/E": s.get("pe_ratio"),
                    "RSI": tech.get("rsi"),
                    "MACD Bull": "Yes" if tech.get("macd_bullish") else "No",
                    "Technicals": tech.get("technical_verdict", ""),
                })

            df = pd.DataFrame(rows)

            # Format
            for col in ["Price"]:
                if col in df.columns:
                    df[col] = df[col].apply(lambda x: f"₹{x:,.2f}" if isinstance(x, (int, float)) else "N/A")
            for col in ["Surprise %", "Rev QoQ %", "Rev YoY %", "Profit QoQ %", "Profit YoY %", "EBITDA Margin"]:
                if col in df.columns:
                    df[col] = df[col].apply(lambda x: f"{x:+.1f}%" if isinstance(x, (int, float)) else "N/A")
            for col in ["PEAD Score"]:
                if col in df.columns:
                    df[col] = df[col].apply(lambda x: f"{x:.0f}" if isinstance(x, (int, float)) else "N/A")
            for col in ["P/E", "RSI"]:
                if col in df.columns:
                    df[col] = df[col].apply(lambda x: f"{x:.1f}" if isinstance(x, (int, float)) else "N/A")

            st.dataframe(df, use_container_width=True, hide_index=True, height=600)
            st.caption(f"Showing {len(df)} stocks")

    st.markdown("---")
    st.caption("⚠️ PEAD is a well-documented anomaly but not guaranteed. Past earnings surprises do not guarantee future drift. Always do your own research.")

elif data and data.get("error"):
    st.error(f"Error: {data['error']}")

else:
    st.markdown("---")
    st.markdown("### 📖 What is PEAD?")
    st.markdown("""
    **Post-Earnings Announcement Drift** is one of the most persistent market anomalies. Research shows:

    - Stocks that **beat** earnings estimates tend to continue drifting **upward** for 60-90 days
    - Stocks that **miss** estimates tend to continue drifting **downward**
    - The drift is strongest in the first 2-4 weeks after earnings
    - The effect is amplified when combined with **strong revenue/profit growth** and **bullish technicals**

    ### What This Scanner Does:
    1. **Fetches quarterly financials** for all stocks (Revenue, Net Income, EBITDA, EPS)
    2. **Computes QoQ and YoY growth** — quarter-over-quarter and year-over-year
    3. **Checks earnings surprises** — did actual EPS beat analyst estimates?
    4. **Overlays technicals** — RSI, MACD, EMA, ADX, volume to confirm the trend
    5. **Ranks by PEAD score** — combined metric of surprise + growth + technical confirmation
    """)
    st.info("👆 Select a stock universe and click **SCAN EARNINGS** to find PEAD opportunities.")


# ============ HELPER FUNCTION: RENDER STOCK CARD ============
def _render_pead_card(stock: dict, rank: int):
    """Render a detailed PEAD stock card with growth, technicals, and trends."""
    symbol = stock.get("symbol", "?")
    name = stock.get("name", symbol)
    sector = stock.get("sector", "")
    price = stock.get("price", 0)
    change = stock.get("change_pct", 0)
    pead_score = stock.get("pead_score", 0)
    surprise = stock.get("earnings_surprise_pct")
    tech = stock.get("technicals", {})

    # Score badge
    if pead_score >= 60:
        score_color = "#00E676"
        score_label = "STRONG"
    elif pead_score >= 40:
        score_color = "#FFAB00"
        score_label = "MODERATE"
    elif pead_score >= 20:
        score_color = "#2979FF"
        score_label = "MILD"
    else:
        score_color = "#888"
        score_label = "WEAK"

    with st.container():
        # Row 1: Header
        h1, h2, h3, h4 = st.columns([2.5, 1.5, 1.5, 1.5])

        with h1:
            change_color = "#00E676" if change and change > 0 else "#FF1744" if change and change < 0 else "#888"
            st.markdown(
                f'<span style="font-size:1.2rem; font-weight:bold;">{rank}. {symbol}</span> '
                f'<span style="color:#888; font-size:0.85rem;">{name} | {sector}</span><br>'
                f'<span style="font-size:1.1rem;">₹{price:,.2f}</span> '
                f'<span style="color:{change_color}; font-weight:bold;">{change:+.2f}%</span>' if isinstance(change, (int, float)) else
                f'<span style="font-size:1.2rem; font-weight:bold;">{rank}. {symbol}</span> '
                f'<span style="color:#888;">{name} | {sector}</span>',
                unsafe_allow_html=True,
            )

        with h2:
            st.markdown(
                f'<div style="text-align:center;">'
                f'<span style="background:{score_color}; color:#000; padding:3px 12px; border-radius:12px; '
                f'font-weight:bold; font-size:0.9rem;">{score_label} {pead_score:.0f}/100</span><br>'
                f'<span style="font-size:0.75rem; color:#888;">PEAD Score</span></div>',
                unsafe_allow_html=True,
            )

        with h3:
            if surprise is not None:
                surp_color = "#00E676" if surprise > 0 else "#FF1744"
                st.markdown(
                    f'<div style="text-align:center;">'
                    f'<span style="color:{surp_color}; font-size:1.2rem; font-weight:bold;">{surprise:+.1f}%</span><br>'
                    f'<span style="font-size:0.75rem; color:#888;">Earnings Surprise</span></div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown('<div style="text-align:center; color:#888;">No surprise data</div>', unsafe_allow_html=True)

        with h4:
            verdict = tech.get("technical_verdict", "N/A")
            v_color = "#00E676" if "Bullish" in verdict else "#FF1744" if "Bearish" in verdict else "#FFC107"
            st.markdown(
                f'<div style="text-align:center;">'
                f'<span style="color:{v_color}; font-weight:bold;">{verdict}</span><br>'
                f'<span style="font-size:0.75rem; color:#888;">Technical Verdict</span></div>',
                unsafe_allow_html=True,
            )

        # Row 2: Growth metrics
        with st.expander(f"📊 Growth & Technicals for {symbol}"):
            gc1, gc2, gc3, gc4 = st.columns(4)

            with gc1:
                st.markdown("**📈 Revenue Growth**")
                qoq = stock.get("revenue_qoq_growth")
                yoy = stock.get("revenue_yoy_growth")
                st.markdown(f"QoQ: **{fmt_growth(qoq)}**" if qoq else "QoQ: N/A")
                st.markdown(f"YoY: **{fmt_growth(yoy)}**" if yoy else "YoY: N/A")
                rev = stock.get("latest_revenue")
                st.markdown(f"Latest: {fmt_cr(rev)}")

            with gc2:
                st.markdown("**💰 Profit Growth**")
                pqoq = stock.get("net_profit_qoq_growth")
                pyoy = stock.get("net_profit_yoy_growth")
                st.markdown(f"QoQ: **{fmt_growth(pqoq)}**" if pqoq else "QoQ: N/A")
                st.markdown(f"YoY: **{fmt_growth(pyoy)}**" if pyoy else "YoY: N/A")
                npm = stock.get("net_margin")
                st.markdown(f"Net Margin: {npm:.1f}%" if npm else "Net Margin: N/A")

            with gc3:
                st.markdown("**📊 EBITDA & Margins**")
                eqoq = stock.get("ebitda_qoq_growth")
                eyoy = stock.get("ebitda_yoy_growth")
                st.markdown(f"EBITDA QoQ: **{fmt_growth(eqoq)}**" if eqoq else "EBITDA QoQ: N/A")
                st.markdown(f"EBITDA YoY: **{fmt_growth(eyoy)}**" if eyoy else "EBITDA YoY: N/A")
                em = stock.get("ebitda_margin")
                om = stock.get("operating_margin")
                st.markdown(f"EBITDA Margin: {em:.1f}%" if em else "EBITDA Margin: N/A")
                st.markdown(f"Oper Margin: {om:.1f}%" if om else "")

            with gc4:
                st.markdown("**🔧 Technicals**")
                rsi = tech.get("rsi")
                st.markdown(f"RSI: {rsi:.0f} ({tech.get('rsi_signal', '')})" if rsi else "RSI: N/A")
                st.markdown(f"MACD: {'Bullish' if tech.get('macd_bullish') else 'Bearish'}" if tech.get("macd_bullish") is not None else "MACD: N/A")
                st.markdown(f"ADX: {tech.get('adx', 'N/A')} ({tech.get('trend_strength', '')})")
                vr = tech.get("volume_ratio")
                st.markdown(f"Volume: {vr:.1f}x avg" if vr else "Volume: N/A")
                r5 = tech.get("return_5d")
                r20 = tech.get("return_20d")
                r3m = tech.get("return_3m")
                st.markdown(f"5D: {r5:+.1f}% | 20D: {r20:+.1f}% | 3M: {r3m:+.1f}%" if r5 and r20 and r3m else "")

            # Revenue trend chart
            rev_trend = stock.get("revenue_trend", [])
            profit_trend = stock.get("profit_trend", [])

            if rev_trend and len(rev_trend) >= 2:
                tc1, tc2 = st.columns(2)

                with tc1:
                    fig_rev = go.Figure()
                    fig_rev.add_trace(go.Bar(
                        x=[r["quarter"] for r in rev_trend],
                        y=[r["revenue"] / 10000000 for r in rev_trend],
                        marker_color="#2979FF",
                        text=[f"₹{r['revenue']/10000000:,.0f} Cr" for r in rev_trend],
                        textposition="outside",
                    ))
                    fig_rev.update_layout(
                        title=f"{symbol} Revenue Trend (₹ Cr)", height=280,
                        template="plotly_dark", margin=dict(l=40, r=40, t=40, b=40),
                        yaxis_title="₹ Crores",
                    )
                    st.plotly_chart(fig_rev, use_container_width=True)

                with tc2:
                    if profit_trend and len(profit_trend) >= 2:
                        fig_profit = go.Figure()
                        colors = ["#00E676" if p["net_income"] > 0 else "#FF1744" for p in profit_trend]
                        fig_profit.add_trace(go.Bar(
                            x=[p["quarter"] for p in profit_trend],
                            y=[p["net_income"] / 10000000 for p in profit_trend],
                            marker_color=colors,
                            text=[f"₹{p['net_income']/10000000:,.0f} Cr" for p in profit_trend],
                            textposition="outside",
                        ))
                        fig_profit.update_layout(
                            title=f"{symbol} Net Profit Trend (₹ Cr)", height=280,
                            template="plotly_dark", margin=dict(l=40, r=40, t=40, b=40),
                            yaxis_title="₹ Crores",
                        )
                        st.plotly_chart(fig_profit, use_container_width=True)

        st.divider()
