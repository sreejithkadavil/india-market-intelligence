"""
Type 2 Discovery Agent — Pre-PEAD opportunity finder.

Identifies small/mid-cap equities with structural changes not yet priced in,
by scoring candidates across five dimensions: structural clarity, capital shift,
insider action, consensus gap, and catalyst visibility.
"""
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(
    page_title="Type 2 Discovery — India Market Intelligence",
    page_icon="🎯",
    layout="wide",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.t2-card {
    background: #0d1117;
    border: 1px solid #21262d;
    border-radius: 12px;
    padding: 1.2rem 1.4rem;
    margin-bottom: 1rem;
}
.t2-card-high   { border-left: 4px solid #00e676; }
.t2-card-medium { border-left: 4px solid #ffab00; }
.t2-card-low    { border-left: 4px solid #2979ff; }
.score-pill {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 20px;
    font-weight: 700;
    font-size: 0.82rem;
}
.score-high   { background: #00e67622; color: #00e676; border: 1px solid #00e67644; }
.score-medium { background: #ffab0022; color: #ffab00; border: 1px solid #ffab0044; }
.score-low    { background: #2979ff22; color: #2979ff; border: 1px solid #2979ff44; }
.pattern-tag {
    display: inline-block;
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 1px 8px;
    font-size: 0.78rem;
    color: #8b949e;
    margin-right: 4px;
}
.alert-confirming { color: #00e676; font-weight: bold; }
.alert-breaking   { color: #ff1744; font-weight: bold; }
.alert-neutral    { color: #ffab00; }
.metric-mini { font-size: 0.82rem; color: #8b949e; }
</style>
""", unsafe_allow_html=True)


# ── Helpers ───────────────────────────────────────────────────────────────────
def api_get(endpoint, params=None, timeout=300):
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to backend. Start the FastAPI server on port 8000.")
        return None
    except requests.exceptions.Timeout:
        st.warning("Scan timed out — try a smaller universe or fewer AI narratives.")
        return None
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


def fmt_cr(val):
    if val is None:
        return "N/A"
    cr = val / 10_000_000
    if abs(cr) >= 1000:
        return f"₹{cr/1000:,.1f}K Cr"
    return f"₹{cr:,.0f} Cr"


def fmt_pct(val, show_sign=True):
    if val is None:
        return "N/A"
    sign = "+" if val > 0 and show_sign else ""
    return f"{sign}{val:.1f}%"


def score_class(score):
    if score >= 65:
        return "high", "score-high", "t2-card-high", "🟢"
    if score >= 40:
        return "medium", "score-medium", "t2-card-medium", "🟡"
    return "low", "score-low", "t2-card-low", "🔵"


def color_val(val, good_positive=True):
    if val is None:
        return "#8b949e"
    if good_positive:
        return "#00e676" if val > 0 else "#ff1744" if val < 0 else "#8b949e"
    return "#ff1744" if val > 0 else "#00e676" if val < 0 else "#8b949e"


# ── Watchlist helpers (session state) ────────────────────────────────────────
def wl_add(candidate: dict):
    wl = st.session_state.setdefault("type2_watchlist", {})
    sym = candidate.get("symbol")
    if sym and sym not in wl:
        wl[sym] = {
            "symbol": sym,
            "name": candidate.get("name", sym),
            "sector": candidate.get("sector", ""),
            "thesis_score": candidate.get("thesis_score", 0),
            "structural_pattern": candidate.get("structural_pattern", ""),
            "catalyst_label": _first_catalyst(candidate),
            "status": "WATCH",
            "alert_type": "",
            "thesis_narrative": candidate.get("thesis_narrative", ""),
            "added_at": pd.Timestamp.now().strftime("%Y-%m-%d"),
        }


def wl_remove(symbol: str):
    wl = st.session_state.get("type2_watchlist", {})
    wl.pop(symbol, None)


def _first_catalyst(c: dict) -> str:
    tl = c.get("catalyst_timeline", [])
    if tl:
        return tl[0].get("text", "")[:60]
    dte = c.get("days_to_next_earnings")
    if dte is not None:
        return f"Earnings in ~{dte} days"
    return "—"


# ── Candidate card ────────────────────────────────────────────────────────────
def render_candidate_card(c: dict, rank: int, in_watchlist: bool):
    score = c.get("thesis_score", 0)
    level, score_css, card_css, dot = score_class(score)
    symbol = c.get("symbol", "?")
    name = c.get("name", symbol)
    sector = c.get("sector", "")
    pattern = c.get("structural_pattern", "")
    breakdown = c.get("score_breakdown", {})
    rr = c.get("risk_reward", {})
    narrative = c.get("thesis_narrative")
    timeline = c.get("catalyst_timeline", [])

    dte = c.get("days_to_next_earnings")
    dte_label = f"{dte}d to earnings" if dte is not None else "earnings TBD"

    with st.container():
        st.markdown(f'<div class="t2-card {card_css}">', unsafe_allow_html=True)

        # ── Header row ────────────────────────────────────────────────────
        hc1, hc2, hc3, hc4 = st.columns([3, 1.5, 1.5, 1.2])
        with hc1:
            st.markdown(
                f"**{rank}. {symbol}** "
                f'<span style="color:#8b949e;font-size:0.88rem">{name} · {sector}</span>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<span class="pattern-tag">{pattern}</span>'
                f'<span class="pattern-tag">📅 {dte_label}</span>',
                unsafe_allow_html=True,
            )
        with hc2:
            price = c.get("price")
            st.metric("Price", f"₹{price:,.1f}" if price else "N/A")
        with hc3:
            st.markdown(
                f'<div style="text-align:center;padding-top:0.3rem">'
                f'<span class="score-pill {score_css}">{score}/100</span><br>'
                f'<span class="metric-mini">{level.upper()} conviction</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with hc4:
            wl_key = f"wl_btn_{symbol}_{rank}"
            if in_watchlist:
                if st.button("✓ Watching", key=wl_key, type="secondary"):
                    wl_remove(symbol)
                    st.rerun()
            else:
                if st.button("+ Watchlist", key=wl_key, type="primary"):
                    wl_add(c)
                    st.rerun()

        # ── Expandable detail ──────────────────────────────────────────────
        with st.expander("View full analysis", expanded=False):
            col_a, col_b, col_c = st.columns(3)

            # ── Score breakdown chart ──────────────────────────────────
            with col_a:
                st.markdown("**Thesis Score Breakdown**")
                labels = {
                    "structural_clarity": "Structural\nClarity",
                    "capital_shift": "Capital\nShift",
                    "insider_action": "Insider\nAction",
                    "consensus_gap": "Consensus\nGap",
                    "catalyst_visibility": "Catalyst\nVisibility",
                }
                maxes = {
                    "structural_clarity": 25,
                    "capital_shift": 25,
                    "insider_action": 15,
                    "consensus_gap": 15,
                    "catalyst_visibility": 20,
                }
                fig = go.Figure()
                for key, label in labels.items():
                    val = breakdown.get(key, 0)
                    mx = maxes[key]
                    pct = val / mx if mx else 0
                    color = "#00e676" if pct >= 0.7 else "#ffab00" if pct >= 0.4 else "#2979ff"
                    fig.add_trace(go.Bar(
                        x=[val], y=[label], orientation="h",
                        marker_color=color,
                        name=label.replace("\n", " "),
                        text=f"{val}/{mx}",
                        textposition="outside",
                        showlegend=False,
                    ))
                fig.update_layout(
                    height=200, margin=dict(l=10, r=40, t=10, b=10),
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                    font_color="#c9d1d9", xaxis=dict(range=[0, 28]),
                    yaxis=dict(tickfont=dict(size=10)),
                )
                st.plotly_chart(fig, use_container_width=True)

            # ── Financials ─────────────────────────────────────────────
            with col_b:
                st.markdown("**Key Financials**")
                metrics = [
                    ("Revenue YoY", fmt_pct(c.get("revenue_yoy_growth")),
                     color_val(c.get("revenue_yoy_growth"))),
                    ("Profit YoY", fmt_pct(c.get("profit_yoy_growth")),
                     color_val(c.get("profit_yoy_growth"))),
                    ("EBITDA Margin", f"{c.get('ebitda_margin_latest'):.1f}%" if c.get("ebitda_margin_latest") else "N/A",
                     "#c9d1d9"),
                    ("Margin Trend (4Q)", c.get("ebitda_margin_trend", "N/A"), "#c9d1d9"),
                    ("Debt Trend", c.get("debt_trend_label", "N/A"),
                     color_val(c.get("debt_yoy"), good_positive=False) if c.get("debt_trend_label") else "#c9d1d9"),
                    ("Institutional %", f"{c.get('institutional_pct'):.1f}%" if c.get("institutional_pct") else "N/A",
                     "#c9d1d9"),
                    ("Promoter %", f"{c.get('insider_pct'):.1f}%" if c.get("insider_pct") else "N/A",
                     "#c9d1d9"),
                    ("Analyst Count", str(c.get("analyst_count")) if c.get("analyst_count") is not None else "N/A",
                     "#c9d1d9"),
                ]
                for label, value, col in metrics:
                    mc1, mc2 = st.columns([1.4, 1])
                    mc1.markdown(f'<span class="metric-mini">{label}</span>', unsafe_allow_html=True)
                    mc2.markdown(f'<span style="color:{col};font-size:0.88rem;font-weight:600">{value}</span>', unsafe_allow_html=True)

            # ── Risk / reward ──────────────────────────────────────────
            with col_c:
                st.markdown("**Risk / Reward**")
                if rr:
                    disc = c.get("pe_discount_pct")
                    med = c.get("pe_sector_median")
                    rr_rows = [
                        ("Bull case", f"+{rr.get('bull_upside_pct', 0):.0f}%", "#00e676"),
                        ("Base case", f"+{rr.get('base_upside_pct', 0):.0f}%", "#ffab00"),
                        ("Bear case", f"{rr.get('bear_downside_pct', 0):.0f}%", "#ff1744"),
                        ("Discovery window", rr.get("discovery_window", "N/A"), "#8b949e"),
                        ("Analyst upside",
                         f"+{rr.get('analyst_upside_pct'):.1f}%" if rr.get("analyst_upside_pct") else "N/A",
                         "#c9d1d9"),
                        ("P/E vs peers",
                         f"{disc:+.1f}% vs ₹{med:.1f}x median" if disc is not None and med else "N/A",
                         "#00e676" if (disc or 0) > 15 else "#ff1744" if (disc or 0) < -15 else "#c9d1d9"),
                    ]
                    for label, value, col in rr_rows:
                        rc1, rc2 = st.columns([1.4, 1])
                        rc1.markdown(f'<span class="metric-mini">{label}</span>', unsafe_allow_html=True)
                        rc2.markdown(f'<span style="color:{col};font-size:0.88rem;font-weight:600">{value}</span>', unsafe_allow_html=True)

            # ── Revenue trend sparkline ────────────────────────────────
            rev_trend = c.get("revenue_trend", [])
            if rev_trend and len(rev_trend) >= 3:
                df_rev = pd.DataFrame(rev_trend)
                df_rev["revenue_cr"] = df_rev["revenue"] / 10_000_000
                fig2 = px.area(
                    df_rev, x="date", y="revenue_cr",
                    title="Revenue Trend (₹ Cr)",
                    color_discrete_sequence=["#2979ff"],
                )
                fig2.update_layout(
                    height=160, margin=dict(l=0, r=0, t=30, b=20),
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                    font_color="#c9d1d9",
                    xaxis_title="", yaxis_title="",
                    showlegend=False,
                )
                fig2.update_traces(fill="tozeroy", fillcolor="rgba(41,121,255,0.15)")
                st.plotly_chart(fig2, use_container_width=True)

            # ── AI thesis narrative ────────────────────────────────────
            if narrative:
                st.markdown("---")
                st.markdown("**🤖 AI Thesis Narrative**")
                st.markdown(narrative)
            elif score >= 40:
                st.info("Enable AI narratives in the scan to get Claude-generated thesis for this candidate.")

            # ── Catalyst timeline ──────────────────────────────────────
            if timeline:
                st.markdown("**📅 Catalyst Timeline**")
                for item in timeline:
                    st.markdown(f"- {item.get('text', '')}")

        st.markdown("</div>", unsafe_allow_html=True)
        st.markdown("")


# ── Monitoring dashboard ──────────────────────────────────────────────────────
def render_watchlist():
    wl = st.session_state.get("type2_watchlist", {})
    if not wl:
        st.info(
            "Your watchlist is empty. Run a scan and click **+ Watchlist** on any candidate."
        )
        return

    st.markdown(f"### 📋 Watchlist — {len(wl)} candidates tracked")

    # Status filter
    all_statuses = sorted({v["status"] for v in wl.values()})
    status_filter = st.multiselect("Filter by status", all_statuses, default=all_statuses)

    rows = [v for v in wl.values() if v["status"] in status_filter]
    if not rows:
        st.info("No items match the filter.")
        return

    # Summary metrics
    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("Total Tracked", len(rows))
    mc2.metric("Live 🟢", sum(1 for r in rows if r["status"] == "LIVE"))
    mc3.metric("Watching 🟡", sum(1 for r in rows if r["status"] == "WATCH"))
    mc4.metric("Invalidated 🔴", sum(1 for r in rows if r["status"] == "INVALIDATED"))
    st.markdown("---")

    # Table
    df = pd.DataFrame(rows)
    display = df[["symbol", "name", "sector", "thesis_score", "structural_pattern", "catalyst_label", "status", "added_at"]].rename(columns={
        "symbol": "Symbol",
        "name": "Name",
        "sector": "Sector",
        "thesis_score": "Score",
        "structural_pattern": "Pattern",
        "catalyst_label": "Next Catalyst",
        "status": "Status",
        "added_at": "Added",
    })
    st.dataframe(display, use_container_width=True, hide_index=True)

    # Per-candidate actions
    st.markdown("---")
    st.markdown("#### Manage Candidates")
    for sym, item in list(wl.items()):
        with st.expander(f"{sym} — {item.get('name', '')}  |  Score: {item['thesis_score']}"):
            c1, c2, c3 = st.columns([2, 2, 1])
            with c1:
                new_status = st.selectbox(
                    "Status",
                    ["WATCH", "LIVE", "INVALIDATED"],
                    index=["WATCH", "LIVE", "INVALIDATED"].index(item["status"]),
                    key=f"status_{sym}",
                )
                if new_status != item["status"]:
                    wl[sym]["status"] = new_status
                    st.rerun()
            with c2:
                notes = st.text_area("Notes", value=item.get("notes", ""), key=f"notes_{sym}", height=70)
                if notes != item.get("notes", ""):
                    wl[sym]["notes"] = notes
            with c3:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.button("🗑 Remove", key=f"rm_{sym}"):
                    wl_remove(sym)
                    st.rerun()

            if item.get("thesis_narrative"):
                st.markdown("**Thesis:**")
                st.markdown(item["thesis_narrative"])


# ── Score guide / methodology ─────────────────────────────────────────────────
def render_methodology():
    st.markdown("### How the Thesis Strength Score Works")
    st.markdown("""
The **Thesis Strength Score (0–100)** ranks candidates across five dimensions.
High scores signal structural changes that are **not yet priced in** by the market.
""")

    guide = api_get("/api/type2/score-guide")
    if not guide:
        return

    framework = guide.get("framework", {})
    components = framework.get("components", {})

    cols = st.columns(2)
    items = list(components.items())
    for i, (key, comp) in enumerate(items):
        with cols[i % 2]:
            st.markdown(f"#### {comp.get('description', key)} (/{comp.get('max', '?')} pts)")
            for sig in comp.get("signals", []):
                st.markdown(f"- {sig}")
            st.markdown("")

    st.markdown("---")
    st.markdown("### Conviction Levels")
    for level, desc in framework.get("conviction_levels", {}).items():
        icon = "🟢" if level == "high" else "🟡" if level == "medium" else "🔵"
        st.markdown(f"{icon} **{level.title()}:** {desc}")

    st.markdown("---")
    st.markdown("""
### Structural Change Patterns

| Pattern | What it looks like | Example signals |
|---|---|---|
| **Capex / Asset Reallocation** | PP&E rising, revenue accelerating | New plant commissioning, capacity expansion |
| **Regulatory / Policy Tailwind** | Margin expansion + compliance-driven demand | Emission norms, PLI scheme beneficiaries |
| **Supply Chain Disruption** | Revenue growing while peers struggle | Competitor shutdown, import substitution |
| **Working Capital / FCF Inflection** | Debt declining, FCF turning positive | Post-capex phase, receivables normalisation |
| **Capital Allocation Shift** | High promoter holding + low analyst count | Promoter buying at multi-year lows |

### Why India-specific PEAD exists

- Small/mid-caps have **3–5 analysts** vs 20+ for large-caps
- Lower institutional ownership → **slower information dissemination**
- Retail investors don't read transcripts; institutions do — but **with a lag**
- Twitter / CNBC-TV18 discovers stories **2–4 quarters after filings**

This agent finds the window *between* filing and discovery.
""")


# ═══════════════════════════════════════════════════════════════════════════════
# Main page
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown("## 🎯 Type 2 Discovery Agent")
st.markdown(
    "Find small/mid-cap opportunities **before PEAD signals** — structural changes, "
    "capital shifts, and catalysts that will force market discovery."
)
st.markdown("---")

tab_scan, tab_watchlist, tab_method = st.tabs([
    "🔍 Discovery Scanner",
    "📋 Watchlist & Monitoring",
    "📖 Methodology",
])

# ── Tab 1: Scanner ─────────────────────────────────────────────────────────────
with tab_scan:
    st.markdown("### Configure Scan")

    col_cfg1, col_cfg2, col_cfg3 = st.columns([2, 2, 1.5])

    with col_cfg1:
        scan_mode = st.radio(
            "Scan mode",
            ["Preset universe", "By sector", "Custom symbols"],
            horizontal=True,
        )

    with col_cfg2:
        if scan_mode == "Preset universe":
            preset = st.selectbox(
                "Universe",
                ["midcap", "smallcap", "nifty100", "nifty50", "all"],
                help="midcap = Nifty Midcap 150 | smallcap = Nifty Smallcap 250 | all = full universe",
            )
            sector_param = preset
            symbols_param = None

        elif scan_mode == "By sector":
            sectors_data = api_get("/api/type2/sectors")
            sector_list = ["IT", "Pharma", "Cement", "Banking", "Capital Goods", "Chemicals",
                           "Power", "NBFC", "Auto", "FMCG", "Healthcare", "Defence",
                           "Electricals", "Realty", "Metal"]
            if sectors_data:
                sector_list = [s["sector"] for s in sectors_data.get("sectors", []) if s["stock_count"] >= 3]
            chosen_sector = st.selectbox("Sector", sector_list)
            sector_param = chosen_sector
            symbols_param = None

        else:
            custom_input = st.text_input(
                "NSE symbols (comma-separated)",
                placeholder="DIXON,CGPOWER,KEI,POLYCAB,HAVELLS",
                help="Up to 30 symbols. No .NS suffix needed.",
            )
            sector_param = "custom"
            symbols_param = custom_input if custom_input.strip() else None

    with col_cfg3:
        max_results = st.slider("Max results", 10, 50, 25)
        ai_on = st.toggle("AI narratives", value=True, help="Generate Claude thesis for top 7 candidates")

    run_scan = st.button("🔍 Run Type 2 Scan", type="primary", use_container_width=True)

    # ── Results ────────────────────────────────────────────────────────────────
    if run_scan or st.session_state.get("last_type2_result"):
        if run_scan:
            with st.spinner("Scanning for Type 2 candidates… this takes 60–120 seconds for large universes."):
                params = {
                    "sector": sector_param,
                    "max_candidates": max_results,
                    "ai_narratives": str(ai_on).lower(),
                }
                if symbols_param:
                    params["symbols"] = symbols_param

                result = api_get("/api/type2/scan", params=params)
                if result:
                    st.session_state["last_type2_result"] = result
        else:
            result = st.session_state.get("last_type2_result")

        if result and not result.get("error"):
            candidates = result.get("candidates", [])
            summary = result.get("summary", {})
            scan_ts = result.get("scan_timestamp", "")[:19].replace("T", " ")

            # ── Summary bar ────────────────────────────────────────────
            st.markdown("---")
            sm1, sm2, sm3, sm4, sm5 = st.columns(5)
            sm1.metric("Scanned", result.get("total_scanned", 0))
            sm2.metric("With Data", result.get("total_with_data", 0))
            sm3.metric("🟢 High (≥65)", summary.get("high_conviction", 0))
            sm4.metric("🟡 Medium (40–64)", summary.get("medium_conviction", 0))
            sm5.metric("🔵 Low (<40)", summary.get("low_conviction", 0))

            if scan_ts:
                st.caption(f"Scan completed: {scan_ts}")

            if not candidates:
                st.warning("No candidates returned. Try a different sector or universe.")
                st.stop()

            # ── Score distribution chart ───────────────────────────────
            scores = [c.get("thesis_score", 0) for c in candidates]
            if scores:
                fig_dist = px.histogram(
                    x=scores, nbins=15,
                    title="Thesis Score Distribution",
                    color_discrete_sequence=["#2979ff"],
                    labels={"x": "Thesis Score", "y": "Count"},
                )
                fig_dist.update_layout(
                    height=200, margin=dict(l=0, r=0, t=40, b=20),
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                    font_color="#c9d1d9",
                )
                fig_dist.add_vline(x=65, line_dash="dash", line_color="#00e676",
                                   annotation_text="High", annotation_font_color="#00e676")
                fig_dist.add_vline(x=40, line_dash="dash", line_color="#ffab00",
                                   annotation_text="Medium", annotation_font_color="#ffab00")
                st.plotly_chart(fig_dist, use_container_width=True)

            # ── Filters ────────────────────────────────────────────────
            st.markdown("---")
            fc1, fc2, fc3 = st.columns(3)
            with fc1:
                min_score = st.slider("Min Thesis Score", 0, 80, 0, step=5)
            with fc2:
                pattern_opts = sorted(set(c.get("structural_pattern", "") for c in candidates if c.get("structural_pattern")))
                sel_patterns = st.multiselect("Pattern filter", pattern_opts, default=pattern_opts)
            with fc3:
                sort_by = st.selectbox("Sort by", ["Thesis Score", "Catalyst (soonest)", "Revenue Growth", "Profit Growth"])

            # Apply filters
            filtered = [
                c for c in candidates
                if c.get("thesis_score", 0) >= min_score
                and c.get("structural_pattern", "") in sel_patterns
            ]
            if sort_by == "Catalyst (soonest)":
                filtered.sort(key=lambda x: x.get("days_to_next_earnings") or 999)
            elif sort_by == "Revenue Growth":
                filtered.sort(key=lambda x: x.get("revenue_yoy_growth") or -999, reverse=True)
            elif sort_by == "Profit Growth":
                filtered.sort(key=lambda x: x.get("profit_yoy_growth") or -999, reverse=True)

            st.markdown(f"**{len(filtered)} candidates** after filters")

            # ── Candidate cards ────────────────────────────────────────
            wl = st.session_state.get("type2_watchlist", {})
            for i, candidate in enumerate(filtered):
                render_candidate_card(candidate, i + 1, candidate.get("symbol") in wl)

        elif result and result.get("error"):
            st.error(f"Scan failed: {result['error']}")

# ── Tab 2: Watchlist ────────────────────────────────────────────────────────────
with tab_watchlist:
    render_watchlist()

    # Alert legend
    st.markdown("---")
    st.markdown("#### Alert Types")
    alert_types = {
        "THESIS_CONFIRMATION": ("🟢", "Earnings surprise + guidance raise — thesis live"),
        "CATALYST_LIVE": ("🟡", "Catalyst window opening — prepare entry"),
        "THESIS_BREAK": ("🔴", "Earnings miss + margin decline — review position"),
        "DISCOVERY_SIGNAL": ("🔵", "Analyst upgrade or FII surge — execution phase"),
    }
    for alert, (icon, desc) in alert_types.items():
        st.markdown(f"{icon} **{alert}**: {desc}")

# ── Tab 3: Methodology ──────────────────────────────────────────────────────────
with tab_method:
    render_methodology()
