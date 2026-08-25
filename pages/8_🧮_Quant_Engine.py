"""Quantitative Investment Engine — full-stack quant research for a single stock."""
import streamlit as st
import requests
import pandas as pd
import plotly.graph_objects as go
import os

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="Quant Engine - India Market Intelligence", page_icon="🧮", layout="wide")


def api_get(endpoint, params=None, timeout=180):
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to backend API. Start FastAPI server first.")
        return None
    except requests.exceptions.Timeout:
        st.warning("Analysis timed out — this stock may have an unusually long history. Try again.")
        return None
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


def fmt_cr(val):
    if val is None:
        return "N/A"
    cr = val / 1e7
    return f"₹{cr/1000:,.1f}K Cr" if abs(cr) >= 1000 else f"₹{cr:,.0f} Cr"


def fmt_pct(val, decimals=1):
    if val is None:
        return "N/A"
    return f"{val:+.{decimals}f}%"


def verdict_color(verdict):
    return {
        "BUY": "#00E676", "ACCUMULATE": "#69F0AE", "HOLD": "#FFC107",
        "WATCHLIST": "#FFAB00", "REDUCE": "#FF6E40", "SELL": "#FF1744",
    }.get(verdict, "#888")


def valuation_color(verdict):
    return {
        "Deeply undervalued": "#00E676", "Undervalued": "#69F0AE", "Fairly valued": "#FFC107",
        "Expensive": "#FF6E40", "Extremely expensive": "#FF1744", "Insufficient data": "#888",
    }.get(verdict, "#888")


# ============ CHART BUILDERS ============

def chart_rebased_performance(perf, symbol):
    rs = perf.get("rebased_series", {})
    fig = go.Figure()
    if rs.get("stock"):
        fig.add_trace(go.Scatter(x=[p["date"] for p in rs["stock"]], y=[p["value"] for p in rs["stock"]],
                                  name=symbol, line=dict(color="#2979FF", width=2.5)))
    if rs.get("nifty"):
        fig.add_trace(go.Scatter(x=[p["date"] for p in rs["nifty"]], y=[p["value"] for p in rs["nifty"]],
                                  name="Nifty 50", line=dict(color="#FFC107", width=1.5, dash="dash")))
    if rs.get("sector_index"):
        fig.add_trace(go.Scatter(x=[p["date"] for p in rs["sector_index"]], y=[p["value"] for p in rs["sector_index"]],
                                  name="Sector Index", line=dict(color="#00E676", width=1.5, dash="dot")))
    for sym, series in rs.get("peers", {}).items():
        if series:
            fig.add_trace(go.Scatter(x=[p["date"] for p in series], y=[p["value"] for p in series],
                                      name=sym, line=dict(width=1), opacity=0.6))
    fig.update_layout(title=f"Normalized Performance (Rebased to 100) — {symbol} vs Peers & Benchmarks",
                       height=450, template="plotly_dark", margin=dict(l=40, r=40, t=50, b=40),
                       yaxis_title="Rebased Value (start = 100)")
    return fig


def chart_drawdown(rebased_stock):
    if not rebased_stock:
        return None
    df = pd.DataFrame(rebased_stock)
    cummax = df["value"].cummax()
    dd = (df["value"] / cummax - 1) * 100
    fig = go.Figure(go.Scatter(x=df["date"], y=dd, fill="tozeroy", line=dict(color="#FF1744"), name="Drawdown"))
    fig.update_layout(title="Drawdown from Peak (%)", height=300, template="plotly_dark",
                       margin=dict(l=40, r=40, t=50, b=40), yaxis_title="Drawdown %")
    return fig


def chart_quarterly_series(series_dict, title, y_title="₹ Cr", divisor=1e7):
    fig = go.Figure()
    colors = ["#2979FF", "#00E676", "#FFC107", "#FF6E40"]
    for i, (label, series) in enumerate(series_dict.items()):
        if not series:
            continue
        vals = [s["value"] / divisor if s.get("value") is not None else None for s in series]
        fig.add_trace(go.Bar(x=[s["quarter"] for s in series], y=vals, name=label,
                              marker_color=colors[i % len(colors)]))
    fig.update_layout(title=title, height=350, template="plotly_dark", barmode="group",
                       margin=dict(l=40, r=40, t=50, b=40), yaxis_title=y_title)
    return fig


def chart_ratio_series(series_dict, title, y_title="%", multiply=100):
    fig = go.Figure()
    colors = ["#2979FF", "#00E676"]
    for i, (label, series) in enumerate(series_dict.items()):
        if not series:
            continue
        vals = [s["value"] * multiply if s.get("value") is not None else None for s in series]
        fig.add_trace(go.Scatter(x=[s["quarter"] for s in series], y=vals, name=label,
                                  mode="lines+markers", line=dict(color=colors[i % len(colors)])))
    fig.update_layout(title=title, height=320, template="plotly_dark",
                       margin=dict(l=40, r=40, t=50, b=40), yaxis_title=y_title)
    return fig


def chart_valuation_band(val_block, title):
    if not val_block.get("available"):
        return None
    series = val_block["series"]
    df = pd.DataFrame(series)
    p = val_block["percentiles"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["date"], y=df["value"], name=title, line=dict(color="#2979FF")))
    for label, key, color in [("90th pct", 90, "#FF1744"), ("75th pct", 75, "#FF6E40"),
                               ("Median", 50, "#FFC107"), ("25th pct", 25, "#69F0AE"), ("10th pct", 10, "#00E676")]:
        fig.add_hline(y=p[key], line_dash="dash", line_color=color, opacity=0.6,
                       annotation_text=label, annotation_position="right")
    fig.update_layout(title=f"{title} History vs Percentile Bands (n={val_block['n']} quarters)",
                       height=350, template="plotly_dark", margin=dict(l=40, r=40, t=50, b=40))
    return fig


def chart_prediction_distribution(horizon_data, label):
    if not horizon_data.get("available"):
        return None
    probs = horizon_data["probabilities"]
    labels = list(probs.keys())
    values = [probs[k] * 100 for k in labels]
    colors = ["#FF1744", "#FF6E40", "#FFC107", "#69F0AE", "#00E676"]
    fig = go.Figure(go.Bar(x=labels, y=values, marker_color=colors,
                            text=[f"{v:.0f}%" for v in values], textposition="outside"))
    fig.update_layout(title=f"{label} Forward Outcome Probability Distribution",
                       height=320, template="plotly_dark", margin=dict(l=40, r=40, t=50, b=40),
                       yaxis_title="Probability %", yaxis_range=[0, max(values) * 1.3 if values else 100])
    return fig


# ============ PAGE ============

st.title("🧮 Quantitative Investment Engine")
st.markdown("""
*Peer identification, normalized performance & risk, fundamental-vs-price decomposition, valuation history,
technicals combined with fundamentals, multi-horizon momentum, factor exposures, market regime, event study,
and a walk-forward-validated prediction ensemble — all in one pipeline. Every number is computed, not guessed;
where data isn't reliably available it's labeled as unavailable rather than faked.*
""")
st.markdown("---")

col1, col2, col3 = st.columns([2, 1, 1])
with col1:
    symbol = st.text_input("Stock Symbol", value="RELIANCE", placeholder="e.g., RELIANCE, TCS, INFY", key="qe_symbol")
with col2:
    exchange = st.selectbox("Exchange", ["NSE", "BSE"], key="qe_exchange")
with col3:
    st.markdown("##")
    run_btn = st.button("🔬 Run Full Analysis", type="primary", use_container_width=True)

st.caption("⏳ This runs peer discovery, valuation reconstruction, and a walk-forward ML ensemble — it can take "
           "up to a couple of minutes on a cold cache, faster on repeat runs (results are cached for 6 hours).")

if run_btn and symbol:
    symbol = symbol.upper().strip()
    with st.spinner(f"Running full quantitative analysis for {symbol}... this can take a while"):
        data = api_get(f"/api/quant/analyze/{symbol}", params={"exchange": exchange})
    if data:
        st.session_state["qe_data"] = data
        st.session_state["qe_symbol_loaded"] = symbol

data = st.session_state.get("qe_data")

if data and data.get("error"):
    st.error(data["error"])

elif data:
    sym = data["symbol"]
    current = data["current"]
    dq = data["data_quality"]
    scores = data["scores"]
    final = data["final_output"]

    # ============ HEADER ============
    st.markdown(f"## {sym} — {data.get('name', sym)}")
    st.caption(f"{data.get('sector', '')} | {data.get('industry', '')} | "
               f"History: {dq['history_years']} years ({dq['history_days']} trading days, from {dq['history_start']}) | "
               f"{dq['quarters_available']} quarters of fundamentals available")
    if dq.get("notes"):
        for n in dq["notes"]:
            st.info(f"ℹ️ {n}")

    h1, h2, h3, h4, h5 = st.columns(5)
    with h1:
        st.metric("Current Price", f"₹{current['price']:,.2f}" if current.get("price") else "N/A")
    with h2:
        st.metric("Market Cap", fmt_cr(current.get("market_cap")))
    with h3:
        st.metric("P/E (TTM)", f"{current['pe_ratio']:.1f}" if current.get("pe_ratio") else "N/A")
    with h4:
        st.metric("Beta", f"{current['beta']:.2f}" if current.get("beta") else "N/A")
    with h5:
        v = final["verdict"]
        st.markdown(f'<div style="text-align:center; padding:8px; border-radius:8px; background:{verdict_color(v)}22; '
                    f'border:2px solid {verdict_color(v)};"><span style="font-size:1.1rem; font-weight:bold; '
                    f'color:{verdict_color(v)};">{v}</span><br><span style="font-size:0.7rem;">Verdict</span></div>',
                    unsafe_allow_html=True)

    st.markdown("---")

    tabs = st.tabs([
        "📊 Overview & Scores", "👥 Peers", "📈 Performance & Risk", "💰 Fundamentals",
        "💹 Valuation", "🔧 Technicals & Momentum", "🌐 Factors & Regime",
        "📰 Event Study", "🔮 Prediction Engine", "🤖 AI Narrative",
    ])

    # ---- TAB: Overview & Scores ----
    with tabs[0]:
        st.markdown("### Investment Attractiveness")
        sc1, sc2, sc3, sc4, sc5 = st.columns(5)
        with sc1:
            st.metric("Fundamental Score", f"{scores['fundamental_score']:.0f}/100")
        with sc2:
            st.metric("Quant Score", f"{scores['quant_score']:.0f}/100")
        with sc3:
            st.metric("Valuation Score", f"{scores['valuation_score']:.0f}/100")
        with sc4:
            st.metric("Risk Score", f"{scores['risk_score']:.0f}/100", help="Higher = lower risk")
        with sc5:
            st.metric("Investment Attractiveness", f"{scores['investment_attractiveness_score']:.0f}/100")
        st.caption(scores.get("note", ""))

        st.markdown("### Final Output")
        f1, f2, f3 = st.columns(3)
        with f1:
            st.markdown("**Fair Value Range**")
            fv = final["fair_value_range"]
            if fv.get("mid"):
                st.markdown(f"₹{fv['low']:,.0f} — **₹{fv['mid']:,.0f}** — ₹{fv['high']:,.0f}")
            else:
                st.markdown("Insufficient EPS/valuation history")
            st.markdown(f"Bear: ₹{final['bear_case']:,.0f} | Base: ₹{final['base_case']:,.0f} | Bull: ₹{final['bull_case']:,.0f}")
        with f2:
            st.markdown("**Expected Returns**")
            st.markdown(f"12M expected: {fmt_pct(final['expected_return_12m_pct'])}")
            st.markdown(f"3Y expected CAGR: {fmt_pct(final['expected_cagr_3y_pct'])}")
            st.markdown(f"Downside risk (max historical DD): {fmt_pct(final.get('downside_risk_pct'))}")
        with f3:
            st.markdown("**Confidence**")
            st.markdown(f"Confidence level: **{final['confidence_level']}**")
            if final.get("model_edge_disclosure"):
                st.warning(final["model_edge_disclosure"])
        st.caption(final.get("disclaimer", ""))

    # ---- TAB: Peers ----
    with tabs[1]:
        peers = data["peers"]
        st.markdown(f"### Peer Set (method: {peers['method']}, {peers['candidates_considered']} candidates considered)")
        if not peers["selected"]:
            st.info(peers.get("note", "No peers identified."))
        for p in peers["selected"]:
            st.markdown(f"**{p['symbol']}** ({p.get('name', '')}) — {fmt_cr(p.get('market_cap'))}")
            st.caption(p.get("rationale", ""))

    # ---- TAB: Performance & Risk ----
    with tabs[2]:
        perf = data["performance"]
        st.plotly_chart(chart_rebased_performance(perf, sym), use_container_width=True)
        dd_chart = chart_drawdown(perf.get("rebased_series", {}).get("stock"))
        if dd_chart:
            st.plotly_chart(dd_chart, use_container_width=True)

        st.markdown("### Risk Metrics")
        rows = [{"Entity": sym, **perf["stock"]}]
        for pname, pm in perf.get("peers", {}).items():
            rows.append({"Entity": pname, **pm})
        if perf.get("benchmark"):
            rows.append({"Entity": "Nifty 50", **perf["benchmark"]})
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # ---- TAB: Fundamentals ----
    with tabs[3]:
        fnd = data["fundamentals"]
        if not fnd.get("quarters"):
            st.info("Quarterly fundamental history is not available from the data source for this ticker.")
        else:
            st.plotly_chart(chart_quarterly_series(
                {"Revenue": fnd["revenue_series"], "EBITDA": fnd["ebitda_series"], "Net Income": fnd["net_income_series"]},
                f"{sym} Revenue / EBITDA / PAT Trend"), use_container_width=True)
            st.plotly_chart(chart_ratio_series(
                {"ROCE": fnd["roce_series"], "ROE": fnd["roe_series"]}, f"{sym} ROCE / ROE Trend (%)"),
                use_container_width=True)
            c1, c2 = st.columns(2)
            with c1:
                st.plotly_chart(chart_quarterly_series({"Total Debt": fnd["debt_series"]}, "Debt Trend"),
                                 use_container_width=True)
            with c2:
                st.plotly_chart(chart_quarterly_series({"FCF": fnd["fcf_series"]}, "Free Cash Flow Trend"),
                                 use_container_width=True)

        decomp = data["return_decomposition"]
        st.markdown("### Return Decomposition — Earnings Growth vs P/E Re-rating")
        if decomp.get("available"):
            d1, d2, d3 = st.columns(3)
            with d1:
                st.metric("Price Return", fmt_pct(decomp["price_return_pct"]))
            with d2:
                st.metric("From Earnings Growth", fmt_pct(decomp["earnings_growth_contribution_pct"]))
            with d3:
                st.metric("From P/E Re-rating", fmt_pct(decomp.get("pe_rerating_contribution_pct")))
            st.caption(f"Period: {decomp['period']} | P/E: {decomp['pe_start']} → {decomp.get('pe_end', 'N/A')}")
            st.caption(decomp.get("method", ""))
        else:
            st.info(decomp.get("note", "Not enough data to decompose returns."))

    # ---- TAB: Valuation ----
    with tabs[4]:
        val = data["valuation"]
        st.markdown(f"### Valuation Verdict: **{val['verdict']}** (composite percentile: {val.get('composite_percentile', 'N/A')})")
        st.caption(val.get("note", ""))
        vcols = st.columns(2)
        charts = [("pe", "P/E"), ("ev_ebitda", "EV/EBITDA"), ("pb", "P/B"), ("price_fcf", "Price/FCF")]
        for i, (key, label) in enumerate(charts):
            block = val.get(key, {})
            with vcols[i % 2]:
                if block.get("available"):
                    st.plotly_chart(chart_valuation_band(block, label), use_container_width=True)
                    st.caption(f"Current: {block['current']} | Percentile rank: {block['current_percentile_rank']}%")
                else:
                    st.info(f"{label}: insufficient history to build a percentile band.")

    # ---- TAB: Technicals & Momentum ----
    with tabs[5]:
        tech = data["technicals"]
        st.markdown(f"### Technical Read: **{tech.get('trend', 'N/A')}** ({tech.get('signal_count', 0)}/5 bullish signals)")
        t1, t2, t3, t4 = st.columns(4)
        with t1:
            st.metric("RSI (14)", f"{tech.get('rsi_14', 'N/A')}")
        with t2:
            st.metric("SMA 50 / 200", f"₹{tech.get('sma_50', 0):,.0f} / ₹{tech.get('sma_200', 0):,.0f}" if tech.get("sma_200") else "N/A")
        with t3:
            st.metric("ATR % of Price", f"{tech.get('atr_pct_of_price', 'N/A')}%")
        with t4:
            st.metric("Volume vs 20D Avg", f"{tech.get('volume_ratio', 'N/A')}x")
        st.caption(f"Relative strength vs Nifty: {tech.get('relative_strength_vs_nifty', 'N/A')} "
                   f"({tech.get('relative_strength_trend_20d', 'N/A')}) — combine with fundamentals/regime, never read alone.")
        st.caption(tech.get("note", ""))

        st.markdown("### Momentum vs Benchmarks")
        mom = data["momentum"]
        mom_rows = []
        for label, m in mom.items():
            mom_rows.append({"Horizon": label, "Stock": fmt_pct(m.get("stock")), "Nifty 500": fmt_pct(m.get("nifty500")),
                              "Sector Index": fmt_pct(m.get("sector_index")), "Peer Basket": fmt_pct(m.get("peer_basket_avg"))})
        st.dataframe(pd.DataFrame(mom_rows), use_container_width=True, hide_index=True)

    # ---- TAB: Factors & Regime ----
    with tabs[6]:
        factors = data["factors"]
        st.markdown("### Factor Exposures (0-10 scale, percentile vs peer set)")
        frows = []
        for fname, fdata in factors.items():
            if isinstance(fdata, dict) and "score" in fdata:
                frows.append({"Factor": fname.title(), "Score": fdata.get("score", "N/A")})
        st.dataframe(pd.DataFrame(frows), use_container_width=True, hide_index=True)
        st.caption(factors.get("note", ""))

        st.markdown("### Market Regime")
        regime = data["regime"]
        if regime.get("available"):
            cur = regime["current"]
            r1, r2, r3, r4 = st.columns(4)
            with r1:
                st.metric("Nifty Trend", cur["nifty_trend"])
            with r2:
                st.metric("India VIX", f"{cur.get('india_vix', 'N/A')}", help=f"Percentile: {cur.get('india_vix_percentile', 'N/A')}%")
            with r3:
                st.metric("USD/INR Trend (1M)", cur.get("usdinr_trend_1m", "N/A"))
            with r4:
                st.metric("Crude Trend (1M)", cur.get("crude_trend_1m", "N/A"))
            st.caption(cur.get("interest_rate_context", ""))

            analog = regime.get("analog", {})
            if analog.get("available"):
                st.info(f"**Regime analog**: In the {analog['n_historical_episodes']} historical episodes of "
                        f"'{analog['bucket']}', this stock's average forward 20-day return was "
                        f"{fmt_pct(analog['avg_forward_20d_return_pct'])} with a {analog['win_rate_pct']}% win rate. "
                        f"{analog.get('note', '')}")
        else:
            st.info(regime.get("note", "Insufficient data for regime analysis."))

    # ---- TAB: Event Study ----
    with tabs[7]:
        es = data["event_study"]
        st.markdown(f"### Event Study ({es['n_events']} events found)")
        st.caption(es.get("note", ""))
        if es.get("average_excess_return_pct"):
            st.markdown("**Average excess return vs Nifty after events:**")
            st.dataframe(pd.DataFrame([es["average_excess_return_pct"]]), use_container_width=True, hide_index=True)
        for ev in es.get("events", [])[:10]:
            with st.expander(f"{ev['date']} — {ev['type']}: {ev['description']}"):
                st.dataframe(pd.DataFrame([ev["returns"]]).rename(index={0: "Stock %"}).T, use_container_width=True)
                if ev.get("excess_returns"):
                    st.dataframe(pd.DataFrame([ev["excess_returns"]]).rename(index={0: "Excess vs Nifty %"}).T, use_container_width=True)

    # ---- TAB: Prediction Engine ----
    with tabs[8]:
        pred = data["prediction"]
        if not pred.get("available"):
            st.warning(pred.get("note", "THE MODEL DOES NOT HAVE A RELIABLE EDGE."))
        else:
            if not pred.get("overall_reliable_edge"):
                st.warning("⚠️ **THE MODEL DOES NOT HAVE A RELIABLE EDGE.** No horizon below beat its naive baseline "
                           "and buy-and-hold Sharpe with statistical convincingness. Treat probabilities as context, not signal.")
            for label, h in pred.get("horizons", {}).items():
                st.markdown(f"#### {label.upper()} Horizon")
                if not h.get("available"):
                    st.info(h.get("note", "Not available."))
                    continue
                fig = chart_prediction_distribution(h, label.upper())
                if fig:
                    st.plotly_chart(fig, use_container_width=True)
                v = h["validation"]
                pcol1, pcol2, pcol3, pcol4 = st.columns(4)
                with pcol1:
                    st.metric("Accuracy", f"{v['accuracy']:.0%}", help=f"Naive baseline: {v['naive_baseline_accuracy']:.0%}")
                with pcol2:
                    st.metric("ROC-AUC (OvR)", f"{v.get('roc_auc_ovr', 'N/A')}")
                with pcol3:
                    st.metric("Hit Rate (directional)", f"{v['hit_rate_directional']:.0%}")
                with pcol4:
                    st.metric("Sample Size", h["sample_size"])

                st.markdown("**Strategy backtest vs benchmarks (out-of-sample, walk-forward):**")
                bt_rows = [{"Strategy": "Model-driven", **h["strategy_backtest"]},
                           {"Strategy": "Buy & Hold", **h["benchmark_backtest"]["buy_and_hold"]},
                           {"Strategy": "SMA 50/200 Crossover", **h["benchmark_backtest"]["sma_50_200_crossover"]}]
                st.dataframe(pd.DataFrame(bt_rows), use_container_width=True, hide_index=True)

                if h.get("reliable_edge"):
                    st.success("This horizon's model beat its naive baseline and buy-and-hold on a risk-adjusted basis in walk-forward testing.")
                else:
                    st.warning("THE MODEL DOES NOT HAVE A RELIABLE EDGE for this horizon.")

                with st.expander("Assumptions & failure modes"):
                    st.markdown("**Assumptions:**")
                    for a in h.get("assumptions", []):
                        st.markdown(f"- {a}")
                    st.markdown("**Failure modes:**")
                    for fmode in h.get("failure_modes", []):
                        st.markdown(f"- {fmode}")
                st.markdown("---")

    # ---- TAB: AI Narrative ----
    with tabs[9]:
        st.markdown(data.get("ai_narrative", "No narrative available."))

    st.markdown("---")
    with st.expander("⚠️ Data not available from this app's data source"):
        for k, v in data.get("unavailable_data", {}).items():
            st.markdown(f"- **{k.replace('_', ' ').title()}**: {v}")
    st.caption("Educational/informational output only — not investment advice. Consult a SEBI-registered advisor before acting.")

else:
    st.markdown("### 📖 What This Engine Does")
    st.markdown("""
    Enter a stock symbol and run the full pipeline:
    1. **Longest available history** — daily OHLC, adjusted price, volume, corporate actions
    2. **Automatic peer identification** — genuinely comparable companies, not just same-sector names
    3. **Normalized performance & risk** — CAGR, alpha, drawdown, Sharpe/Sortino, beta
    4. **Fundamental-vs-price decomposition** — how much of the return was earnings growth vs P/E re-rating
    5. **Valuation history & percentile bands** — P/E, EV/EBITDA, P/B, Price/FCF
    6. **Technicals combined with fundamentals & regime** — never read in isolation
    7. **Multi-horizon momentum** vs Nifty 500, sector index, and peer basket
    8. **Factor exposures** — momentum, value, quality, growth, size, volatility, profitability, leverage
    9. **Market regime detection** with historical analogs
    10. **Event study** around earnings and corporate actions
    11. **Ensemble prediction engine** (Logistic Regression + Gradient Boosting) with walk-forward validation,
        benchmarked against buy-and-hold and SMA crossover — explicitly flags when it has no reliable edge
    12. **Weighted investment-attractiveness score** and a final BUY→SELL verdict with bear/base/bull cases
    """)
    st.info("👆 Enter a symbol and click **Run Full Analysis** to begin.")
