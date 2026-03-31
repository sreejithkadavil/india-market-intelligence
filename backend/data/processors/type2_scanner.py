"""
Type 2 Discovery Scanner — Pre-PEAD opportunity finder.

Identifies small/mid-cap equities with structural changes not yet priced in,
by detecting capital shifts, structural tailwinds, insider actions, consensus
gaps, and upcoming catalysts — before Twitter/analyst consensus discovers them.

Scoring framework (0–100):
  Structural Clarity     0–25  (revenue consistency, margin expansion, capex)
  Capital Shift Evidence 0–25  (debt reduction, FCF growth, institutional flow)
  Insider Action         0–15  (promoter/insider holding & buying signals)
  Consensus Gap          0–15  (low analyst count, PE discount to peers)
  Catalyst Visibility    0–20  (days to next earnings, guidance history)
"""
import time
import json
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import yfinance as yf

from backend.ai.claude_client import claude
from backend.ai.prompts.type2 import get_thesis_narrative_prompt, get_sector_tailwind_prompt
from backend.data.cache.memory_cache import cache
from backend.data.sources.nse import (
    ALL_NSE_STOCKS,
    MIDCAP_150,
    NIFTY_50,
    NIFTY_NEXT_50,
    SECTOR_MAP,
    SMALLCAP_250,
)
from backend.utils.logger import logger

# Structural pattern labels
PATTERN_CAPEX = "Capex / Asset Reallocation"
PATTERN_REGULATORY = "Regulatory / Policy Tailwind"
PATTERN_SUPPLY_CHAIN = "Supply Chain Disruption"
PATTERN_FCF = "Working Capital / FCF Inflection"
PATTERN_CAPITAL_ALLOC = "Capital Allocation Shift"


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def scan_type2(
    sector: str = "all",
    custom_symbols: Optional[str] = None,
    max_candidates: int = 25,
    ai_narratives: bool = True,
) -> Dict[str, Any]:
    """
    Scan for Type 2 discovery opportunities.

    Args:
        sector: Sector name (e.g. "Cement", "IT") or "all" / "midcap" / "smallcap"
        custom_symbols: Optional comma-separated NSE symbols override
        max_candidates: Max results to return
        ai_narratives: Whether to call Claude for thesis narratives on top picks

    Returns:
        Ranked candidate dict with scores, narratives, and timelines
    """
    cache_key = f"type2:{sector}:{custom_symbols}:{max_candidates}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    symbols = _resolve_symbols(sector, custom_symbols)
    logger.info(f"Type2 scan: {len(symbols)} stocks | sector={sector}")

    results: List[Dict] = []
    errors = 0

    for i, symbol in enumerate(symbols):
        try:
            data = _analyze_stock(symbol)
            if data:
                results.append(data)
        except Exception as e:
            logger.debug(f"Type2 error {symbol}: {e}")
            errors += 1

        if (i + 1) % 5 == 0:
            time.sleep(0.3)

    # Enhance consensus-gap scores using sector PE medians
    _enhance_consensus_gap(results)

    # Sort by thesis score descending
    results.sort(key=lambda x: x.get("thesis_score", 0), reverse=True)

    # Generate AI narratives for high-conviction picks
    sector_context = ""
    if ai_narratives and results:
        top = [r for r in results[:10] if r.get("thesis_score", 0) >= 40]
        if top:
            sector_context = _get_sector_context(sector)
            for candidate in top[:7]:
                try:
                    narrative = _generate_thesis_narrative(candidate, sector_context)
                    candidate["thesis_narrative"] = narrative
                    candidate["catalyst_timeline"] = _parse_catalyst_timeline(narrative)
                except Exception as e:
                    logger.debug(f"Narrative error {candidate.get('symbol')}: {e}")

    output = {
        "sector": sector,
        "total_scanned": len(symbols),
        "total_with_data": len(results),
        "errors": errors,
        "candidates": results[:max_candidates],
        "scan_timestamp": datetime.now().isoformat(),
        "summary": {
            "high_conviction": len([r for r in results if r.get("thesis_score", 0) >= 65]),
            "medium_conviction": len([r for r in results if 40 <= r.get("thesis_score", 0) < 65]),
            "low_conviction": len([r for r in results if r.get("thesis_score", 0) < 40]),
        },
    }

    cache.set(cache_key, output, ttl=1800)  # 30-minute cache
    logger.info(
        f"Type2 scan done: {len(results)} candidates | "
        f"high={output['summary']['high_conviction']} "
        f"mid={output['summary']['medium_conviction']}"
    )
    return output


def analyze_single(symbol: str, ai_narrative: bool = True) -> Dict[str, Any]:
    """Deep-dive analysis for a single stock."""
    cache_key = f"type2:single:{symbol}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    data = _analyze_stock(symbol)
    if not data:
        return {"error": f"Could not fetch data for {symbol}"}

    if ai_narrative and data.get("thesis_score", 0) >= 30:
        sector = data.get("sector", "")
        ctx = _get_sector_context(sector)
        data["thesis_narrative"] = _generate_thesis_narrative(data, ctx)
        data["catalyst_timeline"] = _parse_catalyst_timeline(data.get("thesis_narrative", ""))

    cache.set(cache_key, data, ttl=1800)
    return data


# ---------------------------------------------------------------------------
# Symbol resolution
# ---------------------------------------------------------------------------

def _resolve_symbols(sector: str, custom_symbols: Optional[str]) -> List[str]:
    if custom_symbols:
        return [s.strip().upper() for s in custom_symbols.split(",") if s.strip()]

    sector_lower = sector.lower()
    if sector_lower == "all":
        return ALL_NSE_STOCKS[:100]
    if sector_lower == "midcap":
        return MIDCAP_150
    if sector_lower == "smallcap":
        return SMALLCAP_250[:80]
    if sector_lower == "nifty50":
        return NIFTY_50
    if sector_lower == "nifty100":
        return NIFTY_50 + NIFTY_NEXT_50

    # Named sector
    matched = [s for s, sec in SECTOR_MAP.items() if sec.lower() == sector_lower]
    if matched:
        return matched

    # Fuzzy sector match (e.g. "pharma" matches "Pharma")
    matched = [s for s, sec in SECTOR_MAP.items() if sector_lower in sec.lower()]
    return matched if matched else ALL_NSE_STOCKS[:80]


# ---------------------------------------------------------------------------
# Per-stock analysis
# ---------------------------------------------------------------------------

def _analyze_stock(symbol: str) -> Optional[Dict[str, Any]]:
    """Gather financial data and compute Type 2 thesis score for one stock."""
    yf_sym = f"{symbol}.NS"
    try:
        ticker = yf.Ticker(yf_sym)
        info = ticker.info or {}

        if not info.get("regularMarketPrice") and not info.get("currentPrice"):
            return None

        # ── Quarterly financials ─────────────────────────────────────────
        qfin = ticker.quarterly_financials
        qbal = ticker.quarterly_balance_sheet
        qcf = ticker.quarterly_cashflow

        fin = _extract_financials(qfin, qbal, qcf)
        if not fin:
            return None

        # ── Price & market data ──────────────────────────────────────────
        price = _sf(info.get("regularMarketPrice") or info.get("currentPrice"))
        market_cap = _sf(info.get("marketCap"))
        pe = _sf(info.get("trailingPE"))

        # ── Institutional / analyst data ─────────────────────────────────
        inst_pct = _sf(info.get("heldPercentInstitutions"))
        if inst_pct:
            inst_pct = round(inst_pct * 100, 1)
        insider_pct = _sf(info.get("heldPercentInsiders"))
        if insider_pct:
            insider_pct = round(insider_pct * 100, 1)
        analyst_count = info.get("numberOfAnalystOpinions")
        target_price = _sf(info.get("targetMeanPrice"))
        recommendation = info.get("recommendationKey", "")

        # ── Next earnings ────────────────────────────────────────────────
        days_to_earnings = _get_days_to_next_earnings(ticker)

        # ── Scoring ──────────────────────────────────────────────────────
        score_breakdown = _compute_score(
            fin=fin,
            analyst_count=analyst_count,
            inst_pct=inst_pct,
            insider_pct=insider_pct,
            days_to_earnings=days_to_earnings,
            pe=pe,
        )
        thesis_score = sum(score_breakdown.values())

        # ── Structural pattern ───────────────────────────────────────────
        structural_pattern = _detect_pattern(fin, insider_pct, analyst_count)

        # ── Risk / reward ────────────────────────────────────────────────
        risk_reward = _compute_risk_reward(thesis_score, fin, pe, target_price, price)

        return {
            "symbol": symbol,
            "name": info.get("shortName") or info.get("longName") or symbol,
            "sector": info.get("sector") or SECTOR_MAP.get(symbol, ""),
            "price": price,
            "market_cap": market_cap,
            "pe_ratio": pe,
            "target_price": target_price,
            "recommendation": recommendation,

            # Financials
            "revenue_yoy_growth": fin.get("rev_yoy"),
            "profit_yoy_growth": fin.get("profit_yoy"),
            "ebitda_margin_latest": fin.get("ebitda_margin_latest"),
            "ebitda_margin_4q_ago": fin.get("ebitda_margin_4q"),
            "ebitda_margin_trend": fin.get("margin_trend_label"),
            "debt_trend_label": fin.get("debt_trend_label"),
            "fcf_latest": fin.get("fcf_latest"),
            "fcf_trend": fin.get("fcf_trend"),
            "capex_growth": fin.get("capex_growth"),
            "revenue_trend": fin.get("revenue_trend", []),
            "margin_trend_data": fin.get("margin_trend_data", []),

            # Capital & ownership
            "institutional_pct": inst_pct,
            "insider_pct": insider_pct,
            "analyst_count": analyst_count,

            # Catalyst
            "days_to_next_earnings": days_to_earnings,

            # Scoring
            "thesis_score": min(thesis_score, 100),
            "score_breakdown": score_breakdown,
            "structural_pattern": structural_pattern,
            "risk_reward": risk_reward,

            # Populated later by Claude
            "thesis_narrative": None,
            "catalyst_timeline": [],
        }

    except Exception as e:
        logger.debug(f"_analyze_stock failed {symbol}: {e}")
        return None


# ---------------------------------------------------------------------------
# Financial extraction
# ---------------------------------------------------------------------------

def _extract_financials(qfin, qbal, qcf) -> Optional[Dict]:
    """Extract relevant financial metrics from yfinance DataFrames."""
    if qfin is None or qfin.empty:
        return None

    dates = sorted(qfin.columns, reverse=True)
    if len(dates) < 2:
        return None

    def sv(df, key, col):
        try:
            if df is not None and not df.empty and key in df.index:
                v = df.loc[key, col]
                if pd.notna(v):
                    return float(v)
        except Exception:
            pass
        return None

    # Revenue trend (last 6 quarters)
    revenue_trend = []
    for d in dates[:6]:
        rev = sv(qfin, "Total Revenue", d)
        if rev:
            revenue_trend.append({"date": d.strftime("%Y-%m"), "revenue": rev})
    revenue_trend.reverse()

    # YoY growth (latest vs 4 quarters ago)
    rev_latest = sv(qfin, "Total Revenue", dates[0])
    rev_yoy_base = sv(qfin, "Total Revenue", dates[4]) if len(dates) >= 5 else None
    rev_yoy = _growth(rev_latest, rev_yoy_base)

    profit_latest = sv(qfin, "Net Income", dates[0])
    profit_yoy_base = sv(qfin, "Net Income", dates[4]) if len(dates) >= 5 else None
    profit_yoy = _growth(profit_latest, profit_yoy_base)

    # EBITDA margins (last 4 quarters)
    margin_trend_data = []
    for d in dates[:4]:
        rev = sv(qfin, "Total Revenue", d)
        ebitda = sv(qfin, "EBITDA", d)
        if rev and rev > 0 and ebitda:
            margin_trend_data.append({
                "date": d.strftime("%Y-%m"),
                "margin": round(ebitda / rev * 100, 2),
            })
    margin_trend_data.reverse()

    ebitda_margin_latest = margin_trend_data[-1]["margin"] if margin_trend_data else None
    ebitda_margin_4q = margin_trend_data[0]["margin"] if len(margin_trend_data) >= 4 else None

    margin_trend_label = "N/A"
    if len(margin_trend_data) >= 2:
        delta = margin_trend_data[-1]["margin"] - margin_trend_data[0]["margin"]
        if delta > 1:
            margin_trend_label = f"Expanding (+{delta:.1f}pp)"
        elif delta < -1:
            margin_trend_label = f"Contracting ({delta:.1f}pp)"
        else:
            margin_trend_label = f"Stable ({delta:+.1f}pp)"

    # Debt trend
    debt_latest = None
    debt_yoy = None
    debt_trend_label = "N/A"
    if qbal is not None and not qbal.empty:
        bal_dates = sorted(qbal.columns, reverse=True)
        for key in ("Long Term Debt", "Total Debt", "Long Term Debt And Capital Lease Obligation"):
            v = sv(qbal, key, bal_dates[0]) if bal_dates else None
            if v is not None:
                debt_latest = v
                if len(bal_dates) >= 5:
                    v_old = sv(qbal, key, bal_dates[4])
                    if v_old:
                        debt_yoy = _growth(v, v_old)
                break
        if debt_yoy is not None:
            if debt_yoy < -10:
                debt_trend_label = f"Declining ({debt_yoy:+.1f}% YoY) ✓"
            elif debt_yoy > 20:
                debt_trend_label = f"Rising (+{debt_yoy:.1f}% YoY)"
            else:
                debt_trend_label = f"Stable ({debt_yoy:+.1f}% YoY)"

    # FCF and capex
    fcf_latest = None
    fcf_trend = None
    capex_growth = None
    if qcf is not None and not qcf.empty:
        cf_dates = sorted(qcf.columns, reverse=True)
        ocf = sv(qcf, "Operating Cash Flow", cf_dates[0]) if cf_dates else None
        capex = sv(qcf, "Capital Expenditure", cf_dates[0]) if cf_dates else None
        if ocf is not None and capex is not None:
            fcf_latest = ocf + capex  # capex is negative in yfinance

        if len(cf_dates) >= 5:
            ocf_old = sv(qcf, "Operating Cash Flow", cf_dates[4])
            capex_old = sv(qcf, "Capital Expenditure", cf_dates[4])
            fcf_old = (ocf_old + capex_old) if (ocf_old and capex_old) else None
            fcf_trend = _growth(fcf_latest, fcf_old)

            if capex and capex_old and capex_old != 0:
                capex_growth = _growth(abs(capex), abs(capex_old))

    # Revenue acceleration check (is growth trending up?)
    rev_accel = False
    if len(revenue_trend) >= 4:
        rev_vals = [r["revenue"] for r in revenue_trend]
        # Check if last 2 quarters higher growth than first 2
        early_avg = (rev_vals[1] - rev_vals[0]) / abs(rev_vals[0]) if rev_vals[0] else 0
        late_avg = (rev_vals[-1] - rev_vals[-2]) / abs(rev_vals[-2]) if rev_vals[-2] else 0
        rev_accel = late_avg > early_avg + 0.03  # 3% acceleration threshold

    return {
        "rev_latest": rev_latest,
        "rev_yoy": rev_yoy,
        "profit_latest": profit_latest,
        "profit_yoy": profit_yoy,
        "ebitda_margin_latest": ebitda_margin_latest,
        "ebitda_margin_4q": ebitda_margin_4q,
        "margin_trend_data": margin_trend_data,
        "margin_trend_label": margin_trend_label,
        "debt_yoy": debt_yoy,
        "debt_trend_label": debt_trend_label,
        "fcf_latest": fcf_latest,
        "fcf_trend": fcf_trend,
        "capex_growth": capex_growth,
        "revenue_trend": revenue_trend,
        "rev_accel": rev_accel,
    }


# ---------------------------------------------------------------------------
# Scoring components
# ---------------------------------------------------------------------------

def _compute_score(
    fin: Dict,
    analyst_count,
    inst_pct,
    insider_pct,
    days_to_earnings,
    pe,
) -> Dict[str, int]:
    """Return component scores (values sum to thesis_score)."""
    sc = 0  # structural clarity
    cap = 0  # capital shift
    ins = 0  # insider action
    gap = 0  # consensus gap
    cat = 0  # catalyst visibility

    # ── 1. Structural Clarity (0–25) ────────────────────────────────────
    rev_yoy = fin.get("rev_yoy")
    profit_yoy = fin.get("profit_yoy")
    margin_label = fin.get("margin_trend_label", "")
    capex_growth = fin.get("capex_growth")
    rev_accel = fin.get("rev_accel", False)

    if rev_yoy is not None:
        if rev_yoy >= 25:
            sc += 8
        elif rev_yoy >= 15:
            sc += 6
        elif rev_yoy >= 5:
            sc += 3

    if "Expanding" in margin_label:
        sc += 7
    elif "Stable" in margin_label:
        sc += 2

    if capex_growth is not None and capex_growth > 20:
        sc += 5
    elif capex_growth is not None and capex_growth > 5:
        sc += 2

    if rev_accel:
        sc += 5  # bonus for acceleration

    sc = min(sc, 25)

    # ── 2. Capital Shift Evidence (0–25) ─────────────────────────────────
    debt_yoy = fin.get("debt_yoy")
    fcf_latest = fin.get("fcf_latest")
    fcf_trend = fin.get("fcf_trend")

    if debt_yoy is not None:
        if debt_yoy <= -15:
            cap += 8
        elif debt_yoy <= -5:
            cap += 5
        elif debt_yoy > 30:
            cap -= 3  # Rising leverage penalty

    if fcf_latest is not None and fcf_latest > 0:
        cap += 6
    elif fcf_latest is not None and fcf_latest > -1e8:
        cap += 2

    if fcf_trend is not None:
        if fcf_trend > 30:
            cap += 8
        elif fcf_trend > 10:
            cap += 4

    if inst_pct is not None:
        if inst_pct >= 30:
            cap += 3

    cap = max(0, min(cap, 25))

    # ── 3. Insider Action (0–15) ──────────────────────────────────────────
    if insider_pct is not None:
        # High promoter holding (>50%) typical of quality Indian companies
        if insider_pct >= 60:
            ins += 10
        elif insider_pct >= 50:
            ins += 7
        elif insider_pct >= 35:
            ins += 4

    # Analyst buy recommendation boosts insider confidence signal
    # (We don't have buy/sell breakdown here, so use inst_pct as proxy)
    if inst_pct is not None and inst_pct < 15 and insider_pct and insider_pct >= 50:
        ins += 5  # Low institutional but high promoter = undiscovered gem

    ins = min(ins, 15)

    # ── 4. Consensus Gap (0–15) ───────────────────────────────────────────
    if analyst_count is not None:
        if analyst_count <= 3:
            gap += 15
        elif analyst_count <= 7:
            gap += 10
        elif analyst_count <= 12:
            gap += 5
        else:
            gap += 2

    # PE discount enriched later in _enhance_consensus_gap
    gap = min(gap, 15)

    # ── 5. Catalyst Visibility (0–20) ─────────────────────────────────────
    if days_to_earnings is not None:
        if days_to_earnings <= 14:
            cat += 20
        elif days_to_earnings <= 30:
            cat += 16
        elif days_to_earnings <= 60:
            cat += 12
        elif days_to_earnings <= 90:
            cat += 7

    # FCF inflection is itself a catalyst
    if fcf_trend is not None and fcf_trend > 20:
        cat += 3

    cat = min(cat, 20)

    return {
        "structural_clarity": sc,
        "capital_shift": cap,
        "insider_action": ins,
        "consensus_gap": gap,
        "catalyst_visibility": cat,
    }


def _enhance_consensus_gap(results: List[Dict]) -> None:
    """Add PE-vs-sector-median component to consensus_gap scores."""
    # Build sector PE medians
    sector_pes: Dict[str, List[float]] = {}
    for r in results:
        sec = r.get("sector", "Unknown")
        pe = r.get("pe_ratio")
        if pe and 1 < pe < 200:
            sector_pes.setdefault(sec, []).append(pe)

    sector_median: Dict[str, float] = {
        sec: float(np.median(pes)) for sec, pes in sector_pes.items() if pes
    }

    for r in results:
        sec = r.get("sector", "Unknown")
        pe = r.get("pe_ratio")
        median = sector_median.get(sec)
        if pe and median and median > 0:
            discount = (median - pe) / median * 100
            gap_bonus = 0
            if discount >= 30:
                gap_bonus = 5
            elif discount >= 15:
                gap_bonus = 3
            elif discount <= -30:
                gap_bonus = -2  # Expensive vs peers

            r["score_breakdown"]["consensus_gap"] = min(
                r["score_breakdown"].get("consensus_gap", 0) + gap_bonus, 15
            )
            r["pe_sector_median"] = round(median, 1)
            r["pe_discount_pct"] = round(discount, 1)
            r["thesis_score"] = min(sum(r["score_breakdown"].values()), 100)


# ---------------------------------------------------------------------------
# Pattern detection
# ---------------------------------------------------------------------------

def _detect_pattern(fin: Dict, insider_pct, analyst_count) -> str:
    """Heuristically label the most likely structural change pattern."""
    debt_yoy = fin.get("debt_yoy")
    fcf_latest = fin.get("fcf_latest")
    fcf_trend = fin.get("fcf_trend")
    capex_growth = fin.get("capex_growth")
    margin_label = fin.get("margin_trend_label", "")
    rev_yoy = fin.get("rev_yoy") or 0

    # FCF Inflection: debt declining + FCF improving
    if (debt_yoy is not None and debt_yoy < -10) and (
        (fcf_latest and fcf_latest > 0) or (fcf_trend and fcf_trend > 15)
    ):
        return PATTERN_FCF

    # Capex Cycle: high capex growth + revenue accelerating
    if capex_growth is not None and capex_growth > 25 and rev_yoy > 10:
        return PATTERN_CAPEX

    # Capital Allocation: high insider/promoter + low coverage + undervalued
    if (
        insider_pct and insider_pct >= 55
        and analyst_count is not None and analyst_count <= 5
        and rev_yoy > 5
    ):
        return PATTERN_CAPITAL_ALLOC

    # Regulatory/Policy: high margin expansion with modest revenue growth
    if "Expanding" in margin_label and rev_yoy > 5 and rev_yoy < 20:
        return PATTERN_REGULATORY

    # Supply chain: high revenue growth with margin expansion
    if rev_yoy > 20 and "Expanding" in margin_label:
        return PATTERN_SUPPLY_CHAIN

    # Default to best matching
    if rev_yoy > 15:
        return PATTERN_SUPPLY_CHAIN
    if fcf_latest and fcf_latest > 0:
        return PATTERN_FCF

    return "Undetermined"


# ---------------------------------------------------------------------------
# Risk / reward
# ---------------------------------------------------------------------------

def _compute_risk_reward(
    thesis_score: int,
    fin: Dict,
    pe,
    target_price,
    price,
) -> Dict[str, Any]:
    """Compute base / bull / bear case upside estimates."""
    debt_yoy = fin.get("debt_yoy") or 0
    fcf_latest = fin.get("fcf_latest") or 0

    # Base upside scales with thesis score
    if thesis_score >= 70:
        base_upside = 45
        bull_upside = 90
    elif thesis_score >= 55:
        base_upside = 30
        bull_upside = 60
    elif thesis_score >= 40:
        base_upside = 20
        bull_upside = 40
    else:
        base_upside = 10
        bull_upside = 25

    # Analyst target implies upside
    if price and target_price and price > 0:
        analyst_upside = round((target_price - price) / price * 100, 1)
        base_upside = max(base_upside, analyst_upside)

    # Bear case — downside risks
    bear_downside = -15
    if debt_yoy > 25:
        bear_downside = -25  # High leverage → bigger downside
    if fcf_latest < -5e8:
        bear_downside = -30  # Burning cash → execution risk

    # Time-to-discovery estimate
    if thesis_score >= 70:
        discovery_months = "4–6 months"
    elif thesis_score >= 55:
        discovery_months = "6–9 months"
    else:
        discovery_months = "9–15 months"

    return {
        "base_upside_pct": base_upside,
        "bull_upside_pct": bull_upside,
        "bear_downside_pct": bear_downside,
        "discovery_window": discovery_months,
        "analyst_upside_pct": analyst_upside if price and target_price and price > 0 else None,
    }


# ---------------------------------------------------------------------------
# Next earnings helper
# ---------------------------------------------------------------------------

def _get_days_to_next_earnings(ticker) -> Optional[int]:
    """Return days until next earnings announcement (None if unknown)."""
    try:
        ed = ticker.earnings_dates
        if ed is None or ed.empty:
            return None
        now = datetime.now()
        future = [
            d for d in ed.index
            if pd.Timestamp(d).tz_localize(None) > now
        ]
        if not future:
            return None
        next_date = min(future, key=lambda d: pd.Timestamp(d).tz_localize(None))
        return (pd.Timestamp(next_date).tz_localize(None) - now).days
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Claude integration
# ---------------------------------------------------------------------------

def _get_sector_context(sector: str) -> str:
    if not sector or sector.lower() in ("all", "midcap", "smallcap", "nifty50", "nifty100"):
        return ""
    cache_key = f"type2:sector_ctx:{sector}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    prompt = get_sector_tailwind_prompt(sector)
    ctx = claude.analyze(
        prompt=prompt,
        system="You are a senior Indian equity analyst. Be concise and India-specific.",
        max_tokens=600,
        cache_ttl=86400,  # Cache 24h
    )
    cache.set(cache_key, ctx, ttl=86400)
    return ctx


def _generate_thesis_narrative(candidate: Dict, sector_context: str) -> str:
    prompt = get_thesis_narrative_prompt(candidate, sector_context)
    return claude.analyze(
        prompt=prompt,
        system=(
            "You are a Type 2 stock discovery analyst for Indian small/mid-cap equities. "
            "Be specific, data-driven, and actionable. Focus on what's NOT priced in."
        ),
        max_tokens=500,
        cache_ttl=3600,
    )


def _parse_catalyst_timeline(narrative: str) -> List[Dict]:
    """Extract catalyst timeline items from narrative text (best-effort)."""
    if not narrative:
        return []
    lines = narrative.split("\n")
    timeline = []
    for line in lines:
        line = line.strip()
        if line.startswith("T+") or (
            any(kw in line for kw in ["weeks:", "months:", "T+", "quarter"])
            and ":" in line
        ):
            timeline.append({"text": line.lstrip("-•* "), "raw": line})
    return timeline[:5]


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def _sf(val) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return None if (np.isnan(f) or np.isinf(f)) else round(f, 2)
    except (TypeError, ValueError):
        return None


def _growth(current, previous) -> Optional[float]:
    if current is None or previous is None or previous == 0:
        return None
    try:
        return round((current - previous) / abs(previous) * 100, 2)
    except (TypeError, ZeroDivisionError):
        return None
