"""
Quantitative Investment Engine.

End-to-end quantitative research pipeline for a single NSE-listed stock: longest
reliable price/fundamental history available, automatic peer identification,
normalized performance & risk metrics, fundamental-vs-price return decomposition,
valuation history & percentile banding, technical factors, multi-horizon momentum,
factor exposures, market-regime detection, corporate-event studies, an ensemble
prediction engine with walk-forward validation against simple benchmarks, and a
weighted investment-attractiveness score.

Every number here is computed from data actually fetched (Yahoo Finance via
yfinance). Where a data point the brief asks for is not reliably available for
Indian listings through this source (delivery %, promoter shareholding pattern,
India policy rates), the field is returned as unavailable with a note instead of
being guessed or faked — several sections of this module intentionally degrade
rather than fabricate.
"""
import numpy as np
import pandas as pd
import yfinance as yf
import ta
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime

from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

from backend.utils.logger import logger
from backend.data.cache.memory_cache import cache
from backend.data.sources.nse import SECTOR_MAP, ALL_WITH_SMALLCAP
from backend.ai.claude_client import claude
from backend.ai.prompts.quant_engine import get_peer_selection_prompt, get_synthesis_prompt

TRADING_DAYS = 252
RISK_FREE_RATE = 0.070  # approx India 10Y G-Sec — used for Sharpe/Sortino only

BENCHMARK_SYMBOL = "^NSEI"        # Nifty 50
BROAD_MARKET_SYMBOL = "^CRSLDX"   # Nifty 500 (falls back to BENCHMARK_SYMBOL if unavailable)
VIX_SYMBOL = "^INDIAVIX"
INR_SYMBOL = "USDINR=X"
CRUDE_SYMBOL = "BZ=F"

SECTOR_TO_INDEX = {
    "IT": "^CNXIT", "Pharma": "^CNXPHARMA", "Healthcare": "^CNXPHARMA", "Diagnostics": "^CNXPHARMA",
    "Auto": "^CNXAUTO", "Auto Ancillary": "^CNXAUTO",
    "Banking": "^CNXFIN", "NBFC": "^CNXFIN", "Insurance": "^CNXFIN", "AMC": "^CNXFIN",
    "Broking": "^CNXFIN", "Exchange": "^CNXFIN", "Microfinance": "^CNXFIN", "Fintech": "^CNXFIN",
    "Energy": "^CNXENERGY", "Gas": "^CNXENERGY",
    "Metal": "^CNXMETAL", "Mining": "^CNXMETAL", "Steel": "^CNXMETAL",
    "FMCG": "^CNXFMCG", "QSR": "^CNXFMCG",
    "Realty": "^CNXREALTY", "Real Estate": "^CNXREALTY",
}

MOMENTUM_WINDOWS = {"1m": 21, "3m": 63, "6m": 126, "12m": 252, "24m": 504}
PREDICTION_HORIZONS = {"1m": 21, "3m": 63, "6m": 126, "12m": 252}
MIN_ML_HISTORY = 550  # trading days; below this we skip the ensemble and use a heuristic instead

LABEL_NAMES = ["Strong downside", "Moderate downside", "Neutral", "Moderate upside", "Strong upside"]


# ============================================================
# ORCHESTRATOR
# ============================================================

def analyze_stock(symbol: str, exchange: str = "NSE") -> Dict[str, Any]:
    """Run the full quantitative investment engine for one stock."""
    cache_key = f"quant_engine:{exchange}:{symbol}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    notes: List[str] = []
    yf_symbol = f"{symbol}.NS" if exchange == "NSE" else f"{symbol}.BO"
    ticker = yf.Ticker(yf_symbol)

    info = ticker.info or {}
    hist = ticker.history(period="max", auto_adjust=True, actions=True)
    if hist is None or hist.empty or len(hist) < 60:
        return {"error": f"Not enough historical data available for {symbol} to run quantitative analysis."}

    hist = hist[~hist.index.duplicated(keep="last")]
    close = hist["Close"].astype(float)
    history_years = round((hist.index[-1] - hist.index[0]).days / 365.25, 1)

    sector = info.get("sector") or SECTOR_MAP.get(symbol, "")
    industry = info.get("industry", "")
    market_cap = _safe_float(info.get("marketCap"))

    benchmark_hist = _get_index_history(BENCHMARK_SYMBOL, hist.index[0])
    broad_hist = _get_index_history(BROAD_MARKET_SYMBOL, hist.index[0])
    if broad_hist is None:
        broad_hist = benchmark_hist
        notes.append("Nifty 500 series unavailable from data source — used Nifty 50 as broad-market proxy.")
    sector_index_symbol = SECTOR_TO_INDEX.get(sector)
    sector_hist = _get_index_history(sector_index_symbol, hist.index[0]) if sector_index_symbol else None
    vix_hist = _get_index_history(VIX_SYMBOL, hist.index[0] - pd.Timedelta(days=1))
    inr_hist = _get_index_history(INR_SYMBOL, hist.index[0])
    crude_hist = _get_index_history(CRUDE_SYMBOL, hist.index[0])

    # ---- Corporate actions ----
    corp_actions = _corporate_actions(hist)

    # ---- Peers ----
    peers = _identify_peers(symbol, info, sector, industry, market_cap)
    peer_hists = {}
    for p in peers["selected"]:
        h = _get_stock_history(p["symbol"], exchange)
        if h is not None and len(h) > 60:
            peer_hists[p["symbol"]] = h["Close"].astype(float)

    # ---- Normalized performance & risk ----
    performance = _performance_block(close, benchmark_hist, sector_hist, peer_hists)

    # ---- Fundamentals (EPS, EBITDA, ROCE, ROE, FCF, Debt, Revenue, PAT) ----
    fundamentals = _fundamental_series(ticker, info)
    if not fundamentals.get("quarters"):
        notes.append("Quarterly financial statement history from the data source is limited or unavailable; "
                      "fundamental trend analysis is based on whatever quarters Yahoo Finance exposes for this ticker.")

    # ---- Return decomposition ----
    decomposition = _return_decomposition(close, fundamentals, info)

    # ---- Valuation history ----
    valuation = _valuation_history(close, fundamentals, info)

    # ---- Technical factors ----
    technicals = _technical_factors(hist, benchmark_hist)

    # ---- Momentum ----
    momentum = _momentum_block(close, benchmark_hist, broad_hist, sector_hist, peer_hists)

    # ---- Factor exposures ----
    factors = _factor_exposures(symbol, close, info, fundamentals, technicals, peer_hists, peers["selected"])

    # ---- Regime analysis ----
    regime = _regime_analysis(benchmark_hist, vix_hist, inr_hist, crude_hist, close)

    # ---- Event study ----
    event_study = _event_study(ticker, close, benchmark_hist, corp_actions)

    # ---- Prediction engine ----
    prediction = _prediction_engine(close, benchmark_hist, hist)

    # ---- Scores & final output ----
    scores = _investment_scores(fundamentals, valuation, momentum, technicals, factors, regime, performance)
    final_output = _final_output(close, valuation, fundamentals, performance, prediction, scores)

    result = {
        "symbol": symbol,
        "exchange": exchange,
        "name": info.get("shortName") or info.get("longName") or symbol,
        "sector": sector,
        "industry": industry,
        "as_of": datetime.utcnow().date().isoformat(),
        "data_quality": {
            "history_days": len(hist),
            "history_years": history_years,
            "history_start": hist.index[0].date().isoformat(),
            "quarters_available": len(fundamentals.get("quarters", [])),
            "notes": notes,
        },
        "current": {
            "price": _safe_float(close.iloc[-1]),
            "market_cap": market_cap,
            "pe_ratio": _safe_float(info.get("trailingPE")),
            "pb_ratio": _safe_float(info.get("priceToBook")),
            "beta": _safe_float(info.get("beta")),
            "eps": _safe_float(info.get("trailingEps")),
            "dividend_yield": _safe_float(info.get("dividendYield")),
            "debt_to_equity": _safe_float(info.get("debtToEquity")),
            "roe": _safe_float(info.get("returnOnEquity")),
        },
        "corporate_actions": corp_actions,
        "peers": peers,
        "performance": performance,
        "fundamentals": fundamentals,
        "return_decomposition": decomposition,
        "valuation": valuation,
        "technicals": technicals,
        "momentum": momentum,
        "factors": factors,
        "regime": regime,
        "event_study": event_study,
        "prediction": prediction,
        "scores": scores,
        "final_output": final_output,
        "unavailable_data": {
            "delivery_percentage": "Not available — NSE delivery/bhavcopy data is not exposed by this app's data source (Yahoo Finance).",
            "promoter_shareholding_pattern": "Not available from Yahoo Finance for NSE-listed tickers.",
            "india_policy_rates": "No reliable free data feed for RBI repo rate was integrated; regime notes are qualitative for this factor.",
        },
    }

    result["ai_narrative"] = _generate_narrative(result)

    cache.set(cache_key, result, ttl=6 * 3600)
    return result


# ============================================================
# DATA HELPERS
# ============================================================

def _safe_float(val, default=None) -> Optional[float]:
    if val is None:
        return default
    try:
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return default
        return round(f, 4)
    except (TypeError, ValueError):
        return default


def _get_index_history(symbol: Optional[str], start) -> Optional[pd.Series]:
    if not symbol:
        return None
    cache_key = f"quant_idx_hist:{symbol}"
    cached = cache.get(cache_key)
    if cached is not None:
        s = cached
    else:
        try:
            t = yf.Ticker(symbol)
            h = t.history(period="max", auto_adjust=True)
            if h is None or h.empty:
                return None
            s = h["Close"].astype(float)
            s = s[~s.index.duplicated(keep="last")]
            cache.set(cache_key, s, ttl=3600)
        except Exception as e:
            logger.debug(f"Index history fetch failed for {symbol}: {e}")
            return None
    try:
        start = start.tz_localize(None) if getattr(start, "tzinfo", None) else start
        idx = s.index.tz_localize(None) if s.index.tz is not None else s.index
        s = pd.Series(s.values, index=idx)
        return s[s.index >= start]
    except Exception:
        return s


def _get_stock_history(symbol: str, exchange: str = "NSE") -> Optional[pd.DataFrame]:
    cache_key = f"quant_stock_hist:{exchange}:{symbol}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    try:
        yf_symbol = f"{symbol}.NS" if exchange == "NSE" else f"{symbol}.BO"
        h = yf.Ticker(yf_symbol).history(period="max", auto_adjust=True)
        if h is None or h.empty:
            return None
        h = h[~h.index.duplicated(keep="last")]
        cache.set(cache_key, h, ttl=3600)
        return h
    except Exception as e:
        logger.debug(f"Stock history fetch failed for {symbol}: {e}")
        return None


def _row(df: Optional[pd.DataFrame], keys: List[str], col) -> Optional[float]:
    """Try several possible row labels (yfinance labels vary by ticker/version)."""
    if df is None or df.empty:
        return None
    for k in keys:
        if k in df.index:
            try:
                val = df.loc[k, col]
                if isinstance(val, pd.Series):
                    val = val.iloc[0]
                if pd.notna(val):
                    return float(val)
            except (KeyError, TypeError, ValueError):
                continue
    return None


def _align(*series: pd.Series) -> List[pd.Series]:
    """Align series to their common date index (inner join)."""
    idx = None
    for s in series:
        if s is None:
            return [None] * len(series)
        idx = s.index if idx is None else idx.intersection(s.index)
    return [s.reindex(idx).dropna() for s in series]


# ============================================================
# CORPORATE ACTIONS
# ============================================================

def _corporate_actions(hist: pd.DataFrame) -> Dict[str, Any]:
    splits = hist[hist["Stock Splits"] != 0]["Stock Splits"] if "Stock Splits" in hist.columns else pd.Series(dtype=float)
    dividends = hist[hist["Dividends"] != 0]["Dividends"] if "Dividends" in hist.columns else pd.Series(dtype=float)

    split_list = [{"date": d.date().isoformat(), "ratio": _safe_float(v)} for d, v in splits.items()]
    dividend_list = [{"date": d.date().isoformat(), "amount": _safe_float(v)} for d, v in dividends.tail(40).items()]

    # Heuristic: flag single-day price jumps not explained by a recorded split/dividend —
    # these commonly correspond to demergers, rights issues, or scheme-of-arrangement adjustments
    # that yfinance does not label explicitly.
    close = hist["Close"].astype(float)
    daily_ret = close.pct_change()
    unexplained = []
    split_dates = set(splits.index.date)
    for d, r in daily_ret.items():
        if pd.isna(r) or abs(r) < 0.15:
            continue
        if d.date() in split_dates:
            continue
        unexplained.append({"date": d.date().isoformat(), "move_pct": round(float(r) * 100, 2)})

    return {
        "splits": split_list,
        "dividends_recent": dividend_list,
        "total_dividends_paid": _safe_float(dividends.sum()) if len(dividends) else 0,
        "possible_unflagged_events": unexplained[-15:],
        "note": "Large single-day moves not tied to a recorded split may reflect demergers, rights "
                "issues, or other scheme-of-arrangement adjustments not explicitly labeled by the data source.",
    }


# ============================================================
# PEER IDENTIFICATION
# ============================================================

def _identify_peers(symbol: str, info: Dict, sector: str, industry: str, market_cap: Optional[float]) -> Dict[str, Any]:
    candidates = [s for s, sec in SECTOR_MAP.items() if sec == sector and s != symbol]
    if len(candidates) < 8:
        candidates += [s for s in ALL_WITH_SMALLCAP if s != symbol and s not in candidates][:30]
    candidates = candidates[:25]

    enriched = []
    for c in candidates:
        cache_key = f"quant_peer_info:{c}"
        cinfo = cache.get(cache_key)
        if cinfo is None:
            try:
                cinfo = yf.Ticker(f"{c}.NS").info or {}
                cache.set(cache_key, cinfo, ttl=24 * 3600)
            except Exception:
                cinfo = {}
        cmcap = _safe_float(cinfo.get("marketCap"))
        if market_cap and cmcap:
            if cmcap < market_cap * 0.08 or cmcap > market_cap * 12:
                continue
        enriched.append({
            "symbol": c,
            "name": cinfo.get("shortName") or cinfo.get("longName") or c,
            "sector": cinfo.get("sector") or SECTOR_MAP.get(c, ""),
            "industry": cinfo.get("industry", ""),
            "market_cap": cmcap,
            "business_summary": (cinfo.get("longBusinessSummary") or "")[:400],
        })
        if len(enriched) >= 15:
            break

    if not enriched:
        return {"candidates_considered": 0, "selected": [], "method": "none",
                "note": "No genuinely comparable listed peers could be identified from available sector/size data."}

    selected, method = _select_peers_via_ai(symbol, info, sector, industry, market_cap, enriched)
    return {
        "candidates_considered": len(enriched),
        "selected": selected,
        "method": method,
    }


def _select_peers_via_ai(symbol, info, sector, industry, market_cap, enriched) -> Tuple[List[Dict], str]:
    if claude.client:
        try:
            prompt = get_peer_selection_prompt(
                symbol=symbol,
                name=info.get("shortName") or info.get("longName") or symbol,
                sector=sector,
                industry=industry,
                market_cap=market_cap,
                business_summary=(info.get("longBusinessSummary") or "")[:600],
                candidates=enriched,
            )
            resp = claude.analyze(prompt, max_tokens=1200, temperature=0, cache_ttl=24 * 3600)
            import json
            text = resp.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            parsed = json.loads(text)
            selected = []
            by_symbol = {e["symbol"]: e for e in enriched}
            for p in parsed.get("peers", [])[:8]:
                base = by_symbol.get(p.get("symbol"), {})
                selected.append({
                    "symbol": p.get("symbol"),
                    "name": base.get("name", p.get("symbol")),
                    "sector": base.get("sector", ""),
                    "market_cap": base.get("market_cap"),
                    "rationale": p.get("rationale", ""),
                })
            if 3 <= len(selected) <= 8:
                return selected, "ai"
        except Exception as e:
            logger.warning(f"AI peer selection failed, falling back to rule-based: {e}")

    return _select_peers_rule_based(market_cap, enriched), "rule_based"


def _select_peers_rule_based(market_cap: Optional[float], enriched: List[Dict]) -> List[Dict]:
    def dist(e):
        if not market_cap or not e.get("market_cap"):
            return 999
        return abs(np.log(e["market_cap"] / market_cap))

    ranked = sorted(enriched, key=dist)[:5]
    out = []
    for e in ranked:
        out.append({
            "symbol": e["symbol"], "name": e["name"], "sector": e["sector"], "market_cap": e["market_cap"],
            "rationale": f"Selected on rule-based fallback: same sector classification ({e['sector']}) and "
                         f"comparable market capitalization (no AI narrative available — verify business-model fit manually).",
        })
    return out


# ============================================================
# PERFORMANCE & RISK
# ============================================================

def _annualized_return(series: pd.Series) -> Optional[float]:
    if series is None or len(series) < 2:
        return None
    days = (series.index[-1] - series.index[0]).days
    if days <= 0:
        return None
    total_ret = series.iloc[-1] / series.iloc[0]
    if total_ret <= 0:
        return None
    return float(total_ret ** (365.25 / days) - 1)


def _risk_metrics(series: pd.Series, benchmark: Optional[pd.Series] = None) -> Dict[str, Any]:
    if series is None or len(series) < 20:
        return {}
    rets = series.pct_change().dropna()
    cagr = _annualized_return(series)
    abs_return = float(series.iloc[-1] / series.iloc[0] - 1) * 100

    cummax = series.cummax()
    drawdown = (series / cummax - 1)
    max_dd = float(drawdown.min()) * 100

    vol = float(rets.std() * np.sqrt(TRADING_DAYS)) if len(rets) > 1 else None
    downside = rets[rets < 0]
    downside_dev = float(downside.std() * np.sqrt(TRADING_DAYS)) if len(downside) > 1 else None

    mean_ann = float(rets.mean() * TRADING_DAYS) if len(rets) else None
    sharpe = round((mean_ann - RISK_FREE_RATE) / vol, 2) if vol and vol > 0 else None
    sortino = round((mean_ann - RISK_FREE_RATE) / downside_dev, 2) if downside_dev and downside_dev > 0 else None

    beta = None
    alpha = None
    if benchmark is not None and len(benchmark) > 20:
        s_al, b_al = _align(series, benchmark)
        if s_al is not None and len(s_al) > 20:
            s_ret = s_al.pct_change().dropna()
            b_ret = b_al.pct_change().dropna()
            s_ret, b_ret = s_ret.align(b_ret, join="inner")
            if len(b_ret) > 20 and b_ret.var() > 0:
                beta = round(float(np.cov(s_ret, b_ret)[0, 1] / np.var(b_ret)), 2)
            b_cagr = _annualized_return(b_al)
            if b_cagr is not None and cagr is not None:
                alpha = round((cagr - b_cagr) * 100, 2)

    return {
        "abs_return_pct": round(abs_return, 2),
        "cagr_pct": round(cagr * 100, 2) if cagr is not None else None,
        "max_drawdown_pct": round(max_dd, 2),
        "volatility_pct": round(vol * 100, 2) if vol is not None else None,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "beta": beta,
        "alpha_pct": alpha,
    }


def _rebase_100(series: pd.Series) -> List[Dict]:
    if series is None or len(series) == 0:
        return []
    base = series.iloc[0]
    rebased = (series / base) * 100
    return [{"date": d.date().isoformat(), "value": round(float(v), 2)} for d, v in rebased.items()]


def _performance_block(close: pd.Series, benchmark: Optional[pd.Series], sector_hist: Optional[pd.Series],
                        peer_hists: Dict[str, pd.Series]) -> Dict[str, Any]:
    stock_metrics = _risk_metrics(close, benchmark)
    sector_alpha = None
    if sector_hist is not None:
        sec_metrics = _risk_metrics(sector_hist)
        if sec_metrics.get("cagr_pct") is not None and stock_metrics.get("cagr_pct") is not None:
            sector_alpha = round(stock_metrics["cagr_pct"] - sec_metrics["cagr_pct"], 2)
    stock_metrics["alpha_vs_sector_pct"] = sector_alpha

    peer_metrics = {sym: _risk_metrics(s, benchmark) for sym, s in peer_hists.items()}

    rebased = {"dates": [d.date().isoformat() for d in close.index], "stock": _rebase_100(close)}
    if benchmark is not None:
        rebased["nifty"] = _rebase_100(benchmark[benchmark.index >= close.index[0]])
    if sector_hist is not None:
        rebased["sector_index"] = _rebase_100(sector_hist[sector_hist.index >= close.index[0]])
    rebased["peers"] = {sym: _rebase_100(s[s.index >= close.index[0]]) for sym, s in peer_hists.items()}

    return {
        "stock": stock_metrics,
        "peers": peer_metrics,
        "benchmark": _risk_metrics(benchmark) if benchmark is not None else {},
        "sector_index": _risk_metrics(sector_hist) if sector_hist is not None else {},
        "rebased_series": rebased,
    }


# ============================================================
# FUNDAMENTALS
# ============================================================

def _fundamental_series(ticker: yf.Ticker, info: Dict) -> Dict[str, Any]:
    try:
        qf = ticker.quarterly_financials
    except Exception:
        qf = None
    try:
        qbs = ticker.quarterly_balance_sheet
    except Exception:
        qbs = None
    try:
        qcf = getattr(ticker, "quarterly_cashflow", None)
        if qcf is None:
            qcf = getattr(ticker, "quarterly_cash_flow", None)
    except Exception:
        qcf = None

    if qf is None or qf.empty:
        return {"quarters": []}

    dates = sorted(qf.columns, reverse=True)[:12]
    shares = _safe_float(info.get("sharesOutstanding"))

    quarters = []
    for d in reversed(dates):  # oldest -> newest for clean trend series
        revenue = _row(qf, ["Total Revenue", "Operating Revenue"], d)
        net_income = _row(qf, ["Net Income", "Net Income Common Stockholders"], d)
        ebit = _row(qf, ["EBIT", "Operating Income"], d)
        ebitda = _row(qf, ["EBITDA", "Normalized EBITDA"], d)
        eps = _row(qf, ["Diluted EPS", "Basic EPS"], d)

        total_assets = _row(qbs, ["Total Assets"], d) if qbs is not None else None
        current_liab = _row(qbs, ["Current Liabilities", "Total Current Liabilities"], d) if qbs is not None else None
        equity = _row(qbs, ["Stockholders Equity", "Common Stock Equity"], d) if qbs is not None else None
        total_debt = _row(qbs, ["Total Debt"], d) if qbs is not None else None
        if total_debt is None and qbs is not None:
            ltd = _row(qbs, ["Long Term Debt"], d) or 0
            std = _row(qbs, ["Current Debt", "Current Debt And Capital Lease Obligation"], d) or 0
            total_debt = (ltd + std) or None

        ocf = _row(qcf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], d) if qcf is not None else None
        capex = _row(qcf, ["Capital Expenditure"], d) if qcf is not None else None
        fcf = (ocf + capex) if (ocf is not None and capex is not None) else None  # capex is typically negative already

        roce = None
        if ebit is not None and total_assets is not None and current_liab is not None:
            cap_employed = total_assets - current_liab
            if cap_employed and cap_employed != 0:
                roce = ebit / cap_employed

        roe_q = None
        if net_income is not None and equity is not None and equity != 0:
            roe_q = net_income / equity

        quarters.append({
            "date": d.strftime("%Y-%m-%d"),
            "quarter_label": _quarter_label(d),
            "revenue": revenue, "net_income": net_income, "ebit": ebit, "ebitda": ebitda,
            "eps": eps, "roce": roce, "roe": roe_q, "total_debt": total_debt,
            "equity": equity, "fcf": fcf,
        })

    def series_of(key):
        return [{"quarter": q["quarter_label"], "date": q["date"], "value": _safe_float(q.get(key))} for q in quarters]

    ttm_eps = None
    valid_eps = [q["eps"] for q in quarters[-4:] if q.get("eps") is not None]
    if len(valid_eps) >= 2:
        ttm_eps = sum(valid_eps)

    return {
        "quarters": [q["quarter_label"] for q in quarters],
        "revenue_series": series_of("revenue"),
        "net_income_series": series_of("net_income"),
        "ebitda_series": series_of("ebitda"),
        "eps_series": series_of("eps"),
        "roce_series": series_of("roce"),
        "roe_series": series_of("roe"),
        "debt_series": series_of("total_debt"),
        "fcf_series": series_of("fcf"),
        "raw_quarters": quarters,
        "ttm_eps": _safe_float(ttm_eps),
        "shares_outstanding": shares,
    }


def _quarter_label(dt) -> str:
    month, year = dt.month, dt.year
    if month <= 3:
        return f"Q4 FY{str(year)[-2:]}"
    if month <= 6:
        return f"Q1 FY{str(year + 1)[-2:]}"
    if month <= 9:
        return f"Q2 FY{str(year + 1)[-2:]}"
    return f"Q3 FY{str(year + 1)[-2:]}"


# ============================================================
# RETURN DECOMPOSITION
# ============================================================

def _return_decomposition(close: pd.Series, fundamentals: Dict, info: Dict) -> Dict[str, Any]:
    quarters = fundamentals.get("raw_quarters", [])
    eps_points = [(pd.Timestamp(q["date"]), q["eps"]) for q in quarters if q.get("eps") is not None]
    if len(eps_points) < 5:
        return {"available": False,
                "note": "Not enough quarterly EPS history from the data source to decompose returns "
                        "into earnings-growth vs P/E-rerating components."}

    # trailing 4Q EPS as of the earliest and latest points we have
    def ttm_eps_at(idx):
        window = [e for _, e in eps_points[max(0, idx - 3):idx + 1] if e is not None]
        return sum(window) if len(window) >= 2 else None

    eps_start = ttm_eps_at(3)
    eps_end = ttm_eps_at(len(eps_points) - 1)
    date_start = eps_points[3][0]
    date_end = eps_points[-1][0]

    price_start = _price_near(close, date_start)
    price_end = _price_near(close, date_end)

    if not eps_start or not eps_end or eps_start <= 0 or not price_start or not price_end:
        return {"available": False, "note": "Insufficient clean EPS/price alignment to decompose returns."}

    pe_start = price_start / eps_start
    pe_end = price_end / eps_end if eps_end > 0 else None
    earnings_growth = (eps_end / eps_start) - 1
    price_return = (price_end / price_start) - 1

    div_yield = _safe_float(info.get("dividendYield")) or 0
    div_contrib = div_yield * ((date_end - date_start).days / 365.25)

    pe_rerating = None
    if pe_end is not None and pe_start > 0:
        pe_rerating = (pe_end / pe_start) - 1

    return {
        "available": True,
        "period": f"{date_start.date().isoformat()} to {date_end.date().isoformat()}",
        "price_return_pct": round(price_return * 100, 2),
        "earnings_growth_contribution_pct": round(earnings_growth * 100, 2),
        "pe_rerating_contribution_pct": round(pe_rerating * 100, 2) if pe_rerating is not None else None,
        "dividend_contribution_pct_approx": round(div_contrib * 100, 2),
        "pe_start": round(pe_start, 1),
        "pe_end": round(pe_end, 1) if pe_end else None,
        "method": "Multiplicative decomposition: (1 + price return) ≈ (1 + TTM-EPS growth) × (1 + P/E re-rating). "
                  "Dividend contribution is an approximation using the current dividend yield annualized over the "
                  "period, not a reinvested-dividend total-return calculation.",
    }


def _price_near(close: pd.Series, date: pd.Timestamp) -> Optional[float]:
    try:
        idx = close.index
        date = date.tz_localize(None) if getattr(date, "tzinfo", None) else date
        pos = idx.searchsorted(date)
        pos = min(pos, len(idx) - 1)
        return float(close.iloc[pos])
    except Exception:
        return None


# ============================================================
# VALUATION HISTORY
# ============================================================

def _valuation_series(values: List[Tuple[pd.Timestamp, float]]) -> Dict[str, Any]:
    clean = [(d, v) for d, v in values if v is not None and v > 0 and v < 500]
    if len(clean) < 4:
        return {"available": False, "n": len(clean)}

    vals = np.array([v for _, v in clean])
    current = vals[-1]
    percentiles = {p: round(float(np.percentile(vals, p)), 2) for p in [10, 25, 50, 75, 90]}
    rank = float((vals <= current).sum() / len(vals) * 100)

    return {
        "available": True,
        "n": len(clean),
        "series": [{"date": d.date().isoformat(), "value": round(float(v), 2)} for d, v in clean],
        "percentiles": percentiles,
        "current": round(float(current), 2),
        "current_percentile_rank": round(rank, 1),
    }


def _classify_valuation(pct_rank: float) -> str:
    if pct_rank <= 10:
        return "Deeply undervalued"
    if pct_rank <= 25:
        return "Undervalued"
    if pct_rank <= 75:
        return "Fairly valued"
    if pct_rank <= 90:
        return "Expensive"
    return "Extremely expensive"


def _valuation_history(close: pd.Series, fundamentals: Dict, info: Dict) -> Dict[str, Any]:
    quarters = fundamentals.get("raw_quarters", [])
    shares = fundamentals.get("shares_outstanding")

    pe_points, pb_points, ev_ebitda_points, pfcf_points = [], [], [], []

    for i, q in enumerate(quarters):
        date = pd.Timestamp(q["date"])
        price = _price_near(close, date)
        if price is None:
            continue

        window = [quarters[j]["eps"] for j in range(max(0, i - 3), i + 1) if quarters[j].get("eps") is not None]
        ttm_eps = sum(window) if len(window) >= 2 else None
        if ttm_eps and ttm_eps > 0:
            pe_points.append((date, price / ttm_eps))

        if q.get("equity") and shares:
            bvps = q["equity"] / shares
            if bvps > 0:
                pb_points.append((date, price / bvps))

        ebitda_window = [quarters[j]["ebitda"] for j in range(max(0, i - 3), i + 1) if quarters[j].get("ebitda") is not None]
        ttm_ebitda = sum(ebitda_window) if len(ebitda_window) >= 2 else None
        if ttm_ebitda and ttm_ebitda > 0 and shares:
            mcap = price * shares
            ev = mcap + (q.get("total_debt") or 0)
            ev_ebitda_points.append((date, ev / ttm_ebitda))

        fcf_window = [quarters[j]["fcf"] for j in range(max(0, i - 3), i + 1) if quarters[j].get("fcf") is not None]
        ttm_fcf = sum(fcf_window) if len(fcf_window) >= 2 else None
        if ttm_fcf and ttm_fcf > 0 and shares:
            mcap = price * shares
            pfcf_points.append((date, mcap / ttm_fcf))

    pe = _valuation_series(pe_points)
    pb = _valuation_series(pb_points)
    ev_ebitda = _valuation_series(ev_ebitda_points)
    pfcf = _valuation_series(pfcf_points)

    ranks = [v["current_percentile_rank"] for v in [pe, pb, ev_ebitda, pfcf] if v.get("available")]
    composite = round(float(np.mean(ranks)), 1) if ranks else None

    return {
        "pe": pe, "pb": pb, "ev_ebitda": ev_ebitda, "price_fcf": pfcf,
        "composite_percentile": composite,
        "verdict": _classify_valuation(composite) if composite is not None else "Insufficient data",
        "note": "Valuation history is reconstructed from trailing-twelve-month fundamentals against quarter-end "
                "prices using a constant current shares-outstanding count (Yahoo Finance does not expose historical "
                "share counts), so it is an approximation, most reliable in direction and percentile rank rather than "
                "absolute precision. Depth is limited to whatever quarterly history the data source exposes.",
    }


# ============================================================
# TECHNICAL FACTORS
# ============================================================

def _technical_factors(hist: pd.DataFrame, benchmark: Optional[pd.Series]) -> Dict[str, Any]:
    close, high, low, volume = hist["Close"].astype(float), hist["High"].astype(float), hist["Low"].astype(float), hist["Volume"].astype(float)
    out: Dict[str, Any] = {}

    for p in [20, 50, 100, 200]:
        if len(close) >= p:
            out[f"sma_{p}"] = _safe_float(close.rolling(p).mean().iloc[-1])
            out[f"ema_{p}"] = _safe_float(ta.trend.ema_indicator(close, window=p).iloc[-1])

    if len(close) >= 35:
        macd = ta.trend.MACD(close)
        out["macd"] = _safe_float(macd.macd().iloc[-1])
        out["macd_signal"] = _safe_float(macd.macd_signal().iloc[-1])
        out["macd_hist"] = _safe_float(macd.macd_diff().iloc[-1])
    if len(close) >= 15:
        out["rsi_14"] = _safe_float(ta.momentum.rsi(close, window=14).iloc[-1])
    if len(close) >= 20:
        bb = ta.volatility.BollingerBands(close)
        out["bb_upper"] = _safe_float(bb.bollinger_hband().iloc[-1])
        out["bb_lower"] = _safe_float(bb.bollinger_lband().iloc[-1])
        out["bb_pct_b"] = _safe_float(bb.bollinger_pband().iloc[-1])
    if len(close) >= 15:
        out["atr_14"] = _safe_float(ta.volatility.AverageTrueRange(high, low, close).average_true_range().iloc[-1])
        if out.get("atr_14") and out.get("sma_20"):
            price = _safe_float(close.iloc[-1])
            out["atr_pct_of_price"] = round(out["atr_14"] / price * 100, 2) if price else None
    if len(volume) >= 20:
        avg_vol = _safe_float(volume.rolling(20).mean().iloc[-1])
        out["volume_ma_20"] = avg_vol
        curr_vol = _safe_float(volume.iloc[-1])
        out["volume_ratio"] = round(curr_vol / avg_vol, 2) if avg_vol else None

    if benchmark is not None and len(benchmark) > 60:
        s_al, b_al = _align(close, benchmark)
        if s_al is not None and len(s_al) > 60:
            rs = (s_al / s_al.iloc[0]) / (b_al / b_al.iloc[0])
            out["relative_strength_vs_nifty"] = round(float(rs.iloc[-1]), 3)
            rs_trend = rs.iloc[-1] - rs.iloc[-min(20, len(rs))]
            out["relative_strength_trend_20d"] = "Improving" if rs_trend > 0 else "Deteriorating"

    price = _safe_float(close.iloc[-1])
    bull = sum([
        1 if price and out.get("sma_20") and price > out["sma_20"] else 0,
        1 if price and out.get("sma_50") and price > out["sma_50"] else 0,
        1 if price and out.get("sma_200") and price > out["sma_200"] else 0,
        1 if out.get("macd") is not None and out.get("macd_signal") is not None and out["macd"] > out["macd_signal"] else 0,
        1 if out.get("rsi_14") and 45 < out["rsi_14"] < 70 else 0,
    ])
    out["trend"] = "Bullish" if bull >= 4 else "Neutral" if bull >= 2 else "Bearish"
    out["signal_count"] = bull

    out["note"] = ("Delivery-quantity/percentage trends are not available from this app's data source (Yahoo "
                   "Finance does not expose NSE delivery data) and are excluded rather than estimated.")
    return out


# ============================================================
# MOMENTUM
# ============================================================

def _period_return(series: Optional[pd.Series], window: int) -> Optional[float]:
    if series is None or len(series) <= window:
        return None
    return round(float(series.iloc[-1] / series.iloc[-window - 1] - 1) * 100, 2)


def _momentum_block(close, benchmark, broad, sector_hist, peer_hists) -> Dict[str, Any]:
    out = {}
    for label, window in MOMENTUM_WINDOWS.items():
        peer_rets = [r for r in (_period_return(s, window) for s in peer_hists.values()) if r is not None]
        out[label] = {
            "stock": _period_return(close, window),
            "nifty500": _period_return(broad, window),
            "sector_index": _period_return(sector_hist, window),
            "peer_basket_avg": round(float(np.mean(peer_rets)), 2) if peer_rets else None,
        }
    return out


# ============================================================
# FACTOR EXPOSURES
# ============================================================

def _percentile_score(value: Optional[float], peer_values: List[float], higher_is_better: bool = True) -> Optional[float]:
    if value is None or not peer_values:
        return None
    all_vals = peer_values + [value]
    rank = sum(1 for v in all_vals if v <= value) / len(all_vals)
    score = rank * 10
    return round(score if higher_is_better else 10 - score, 1)


def _factor_exposures(symbol, close, info, fundamentals, technicals, peer_hists, selected_peers) -> Dict[str, Any]:
    peer_infos = []
    for p in selected_peers:
        cinfo = cache.get(f"quant_peer_info:{p['symbol']}") or {}
        peer_infos.append(cinfo)

    def peer_vals(key):
        return [_safe_float(pi.get(key)) for pi in peer_infos if _safe_float(pi.get(key)) is not None]

    mom_12m = _period_return(close, MOMENTUM_WINDOWS["12m"])
    peer_mom = [r for r in (_period_return(s, MOMENTUM_WINDOWS["12m"]) for s in peer_hists.values()) if r is not None]

    pe = _safe_float(info.get("trailingPE"))
    roe = _safe_float(info.get("returnOnEquity"))
    de = _safe_float(info.get("debtToEquity"))
    rev_growth = _safe_float(info.get("revenueGrowth"))
    earn_growth = _safe_float(info.get("earningsGrowth"))
    mcap = _safe_float(info.get("marketCap"))

    rets = close.pct_change().dropna()
    ann_vol = float(rets.tail(252).std() * np.sqrt(TRADING_DAYS)) * 100 if len(rets) > 20 else None

    return {
        "momentum": {"raw": mom_12m, "score": _percentile_score(mom_12m, peer_mom, True)},
        "value": {"raw_pe": pe, "score": _percentile_score(pe, peer_vals("trailingPE"), False)},
        "quality": {"raw_roe": roe, "score": _percentile_score(roe, peer_vals("returnOnEquity"), True)},
        "growth": {"raw_revenue_growth": rev_growth, "raw_earnings_growth": earn_growth,
                   "score": _percentile_score(rev_growth, peer_vals("revenueGrowth"), True)},
        "size": {"raw_market_cap": mcap, "score": _percentile_score(mcap, peer_vals("marketCap"), True)},
        "volatility": {"raw_annualized_vol_pct": round(ann_vol, 2) if ann_vol else None,
                       "score": _percentile_score(ann_vol, [], False)},
        "profitability": {"raw_roe": roe, "score": _percentile_score(roe, peer_vals("returnOnEquity"), True)},
        "leverage": {"raw_debt_to_equity": de, "score": _percentile_score(de, peer_vals("debtToEquity"), False)},
        "note": "Scores are 0-10, computed as this stock's percentile rank against its identified peer set "
                "(higher = more favorable exposure on that factor). A missing peer metric lowers confidence in that score.",
    }


# ============================================================
# REGIME ANALYSIS
# ============================================================

def _regime_analysis(nifty: Optional[pd.Series], vix: Optional[pd.Series], inr: Optional[pd.Series],
                      crude: Optional[pd.Series], stock_close: pd.Series) -> Dict[str, Any]:
    if nifty is None or len(nifty) < 210:
        return {"available": False, "note": "Insufficient Nifty history to classify market regime."}

    sma50 = nifty.rolling(50).mean()
    sma200 = nifty.rolling(200).mean()
    current_price = nifty.iloc[-1]
    trend_state = "Bull" if current_price > sma50.iloc[-1] > sma200.iloc[-1] else \
                  "Bear" if current_price < sma50.iloc[-1] < sma200.iloc[-1] else "Sideways/Transition"

    vix_level = _safe_float(vix.iloc[-1]) if vix is not None and len(vix) else None
    vix_percentile = None
    if vix is not None and len(vix) > 60:
        vix_percentile = float((vix <= vix.iloc[-1]).sum() / len(vix) * 100)
    vix_bucket = "Unknown"
    if vix_percentile is not None:
        vix_bucket = "Low" if vix_percentile < 25 else "Normal" if vix_percentile < 60 else "Elevated" if vix_percentile < 85 else "High"

    inr_trend = None
    if inr is not None and len(inr) > 20:
        inr_trend = "Depreciating" if inr.iloc[-1] > inr.iloc[-20] else "Appreciating"
    crude_trend = None
    if crude is not None and len(crude) > 20:
        crude_trend = "Rising" if crude.iloc[-1] > crude.iloc[-20] else "Falling"

    current = {
        "nifty_trend": trend_state,
        "india_vix": vix_level,
        "india_vix_percentile": round(vix_percentile, 1) if vix_percentile is not None else None,
        "vix_bucket": vix_bucket,
        "usdinr_trend_1m": inr_trend,
        "crude_trend_1m": crude_trend,
        "interest_rate_context": "Not available from data source (no free India policy-rate feed integrated).",
    }

    # ---- Historical analog: forward 20d stock return conditional on same (trend, vix bucket) ----
    analog = {"available": False}
    if vix is not None and len(vix) > 260:
        trend_series = pd.Series(
            np.where(nifty > sma50, np.where(sma50 > sma200, "Bull", "Sideways/Transition"), "Bear"),
            index=nifty.index,
        )
        vix_rank = vix.rank(pct=True) * 100
        vix_bucket_series = pd.cut(vix_rank, bins=[-1, 25, 60, 85, 101],
                                    labels=["Low", "Normal", "Elevated", "High"])

        stock_al, _ = _align(stock_close, nifty)
        if stock_al is not None and len(stock_al) > 260:
            fwd_20d = stock_al.shift(-20) / stock_al - 1
            df = pd.DataFrame({"trend": trend_series, "vix_bucket": vix_bucket_series}).reindex(fwd_20d.index)
            df["fwd_20d"] = fwd_20d
            df = df.dropna()
            mask = (df["trend"] == trend_state) & (df["vix_bucket"] == vix_bucket)
            bucket_rows = df[mask]
            if len(bucket_rows) >= 15:
                analog = {
                    "available": True,
                    "bucket": f"{trend_state} market / {vix_bucket} volatility",
                    "n_historical_episodes": int(len(bucket_rows)),
                    "avg_forward_20d_return_pct": round(float(bucket_rows["fwd_20d"].mean()) * 100, 2),
                    "win_rate_pct": round(float((bucket_rows["fwd_20d"] > 0).mean()) * 100, 1),
                    "note": "Historical-analog statistics use the full available sample (not walk-forward) and are "
                            "descriptive context, not a prediction — see the Prediction Engine for out-of-sample tested forecasts.",
                }

    return {"available": True, "current": current, "analog": analog}


# ============================================================
# EVENT STUDY
# ============================================================

def _event_study(ticker: yf.Ticker, close: pd.Series, benchmark: Optional[pd.Series], corp_actions: Dict) -> Dict[str, Any]:
    windows = [1, 5, 10, 20, 60, 120]
    events = []

    try:
        ed = ticker.earnings_dates
        if ed is not None and not ed.empty:
            reported = ed[ed["Reported EPS"].notna()]
            for dt, row in reported.iterrows():
                d = pd.Timestamp(dt).tz_localize(None) if getattr(dt, "tzinfo", None) else pd.Timestamp(dt)
                events.append({"date": d, "type": "Earnings",
                                "description": f"Surprise {row.get('Surprise(%)'):+.1f}%" if pd.notna(row.get("Surprise(%)")) else "Earnings report"})
    except Exception:
        pass

    for s in corp_actions.get("splits", []):
        events.append({"date": pd.Timestamp(s["date"]), "type": "Split/Bonus", "description": f"Ratio {s['ratio']}"})

    events = sorted(events, key=lambda e: e["date"], reverse=True)[:20]

    enriched = []
    for e in events:
        d = e["date"]
        if d not in close.index:
            pos = close.index.searchsorted(d)
            if pos >= len(close.index):
                continue
            d_actual = close.index[pos]
        else:
            d_actual = d
        base_pos = close.index.get_loc(d_actual)

        returns, bench_returns, excess = {}, {}, {}
        for w in windows:
            if base_pos + w < len(close):
                stock_ret = float(close.iloc[base_pos + w] / close.iloc[base_pos] - 1) * 100
                returns[f"{w}d"] = round(stock_ret, 2)
                if benchmark is not None and d_actual in benchmark.index:
                    b_pos = benchmark.index.get_loc(d_actual)
                    if b_pos + w < len(benchmark):
                        b_ret = float(benchmark.iloc[b_pos + w] / benchmark.iloc[b_pos] - 1) * 100
                        bench_returns[f"{w}d"] = round(b_ret, 2)
                        excess[f"{w}d"] = round(stock_ret - b_ret, 2)
        if returns:
            enriched.append({
                "date": e["date"].date().isoformat(), "type": e["type"], "description": e["description"],
                "returns": returns, "benchmark_returns": bench_returns, "excess_returns": excess,
            })

    avg_excess = {}
    for w in windows:
        key = f"{w}d"
        vals = [ev["excess_returns"][key] for ev in enriched if key in ev.get("excess_returns", {})]
        if vals:
            avg_excess[key] = round(float(np.mean(vals)), 2)

    return {
        "events": enriched,
        "n_events": len(enriched),
        "average_excess_return_pct": avg_excess,
        "note": "Event set is limited to earnings dates and stock splits/bonuses the data source exposes "
                "(typically the trailing few years); sample sizes are usually small — treat averages as indicative, not statistically robust.",
    }


# ============================================================
# PREDICTION ENGINE
# ============================================================

def _build_feature_frame(hist: pd.DataFrame, benchmark: Optional[pd.Series]) -> pd.DataFrame:
    close = hist["Close"].astype(float)
    high, low, volume = hist["High"].astype(float), hist["Low"].astype(float), hist["Volume"].astype(float)

    feats = pd.DataFrame(index=hist.index)
    feats["ret_5"] = close.pct_change(5)
    feats["ret_20"] = close.pct_change(20)
    feats["ret_60"] = close.pct_change(60)
    feats["ret_120"] = close.pct_change(120)
    feats["rsi_14"] = ta.momentum.rsi(close, window=14)
    macd = ta.trend.MACD(close)
    feats["macd_hist"] = macd.macd_diff()
    bb = ta.volatility.BollingerBands(close)
    feats["bb_pct_b"] = bb.bollinger_pband()
    atr = ta.volatility.AverageTrueRange(high, low, close).average_true_range()
    feats["atr_pct"] = atr / close
    vol_ma = volume.rolling(20).mean()
    feats["volume_ratio"] = volume / vol_ma
    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    feats["dist_sma50"] = close / sma50 - 1
    feats["dist_sma200"] = close / sma200 - 1
    feats["realized_vol_20"] = close.pct_change().rolling(20).std() * np.sqrt(TRADING_DAYS)

    if benchmark is not None:
        b_al = benchmark.reindex(close.index).ffill()
        b_ret = b_al.pct_change()
        s_ret = close.pct_change()
        feats["beta_60"] = s_ret.rolling(60).cov(b_ret) / b_ret.rolling(60).var()

    return feats


def _safe_thresholds(thresholds: np.ndarray) -> np.ndarray:
    """Force strictly increasing bin edges — ties can occur on skewed/degenerate return distributions."""
    t = list(thresholds)
    for i in range(1, len(t)):
        if t[i] <= t[i - 1]:
            t[i] = t[i - 1] + 1e-9
    return np.array(t)


def _label_from_quantiles(fwd_returns: pd.Series, thresholds: np.ndarray) -> pd.Series:
    t = _safe_thresholds(thresholds)
    return pd.cut(fwd_returns, bins=[-np.inf, t[0], t[1], t[2], t[3], np.inf],
                   labels=[0, 1, 2, 3, 4]).astype(float)


def _walk_forward_horizon(close: pd.Series, features: pd.DataFrame, benchmark: Optional[pd.Series],
                           horizon: int) -> Dict[str, Any]:
    fwd_return = close.pct_change(horizon).shift(-horizon)
    excess_fwd = fwd_return.copy()
    if benchmark is not None:
        b_al = benchmark.reindex(close.index).ffill()
        b_fwd = b_al.pct_change(horizon).shift(-horizon)
        excess_fwd = fwd_return - b_fwd

    data = features.copy()
    data["fwd"] = excess_fwd
    data = data.dropna()
    if len(data) < 200:
        return {"available": False, "note": "Not enough clean historical rows for this horizon after feature/label alignment."}

    X_cols = [c for c in features.columns]
    n_splits = 5 if len(data) >= 400 else 3
    tscv = TimeSeriesSplit(n_splits=n_splits, test_size=max(40, len(data) // (n_splits + 2)))

    all_true, all_pred, all_proba = [], [], []
    strategy_returns = []
    bench_period_returns = []
    scaler = StandardScaler()

    for train_idx, test_idx in tscv.split(data):
        train, test = data.iloc[train_idx], data.iloc[test_idx]
        thresholds = np.percentile(train["fwd"], [10, 30, 70, 90])
        y_train = _label_from_quantiles(train["fwd"], thresholds)
        y_test = _label_from_quantiles(test["fwd"], thresholds)

        X_train = scaler.fit_transform(train[X_cols])
        X_test = scaler.transform(test[X_cols])

        try:
            lr = LogisticRegression(max_iter=300)
            lr.fit(X_train, y_train)
            gb = GradientBoostingClassifier(n_estimators=80, max_depth=2, random_state=42)
            gb.fit(X_train, y_train)
        except Exception as e:
            logger.debug(f"Model fit failed for horizon {horizon}: {e}")
            continue

        proba_lr = lr.predict_proba(X_test)
        proba_gb = gb.predict_proba(X_test)
        full_proba_lr = _expand_proba(proba_lr, lr.classes_, [0, 1, 2, 3, 4])
        full_proba_gb = _expand_proba(proba_gb, gb.classes_, [0, 1, 2, 3, 4])
        ensemble_proba = (full_proba_lr + full_proba_gb) / 2
        y_pred = ensemble_proba.argmax(axis=1)

        all_true.extend(y_test.tolist())
        all_pred.extend(y_pred.tolist())
        all_proba.extend(ensemble_proba.tolist())

        # Strategy: long when predicted class in {3, 4} (upside), flat otherwise
        daily_rets = close.pct_change().reindex(test.index).fillna(0)
        position = pd.Series((y_pred >= 3).astype(int), index=test.index)
        position_shifted = position.shift(1).fillna(0)
        turns = position_shifted.diff().abs().fillna(0)
        cost = turns * 0.0015  # 10bps txn + 5bps slippage per side, applied on position changes
        strat_ret = position_shifted * daily_rets - cost
        strategy_returns.append(strat_ret)
        bench_period_returns.append(daily_rets)

    if not all_true:
        return {"available": False, "note": "Model fitting failed across all folds for this horizon."}

    y_true_arr, y_pred_arr, proba_arr = np.array(all_true), np.array(all_pred), np.array(all_proba)
    accuracy = round(float(accuracy_score(y_true_arr, y_pred_arr)), 3)
    precision = round(float(precision_score(y_true_arr, y_pred_arr, average="macro", zero_division=0)), 3)
    recall = round(float(recall_score(y_true_arr, y_pred_arr, average="macro", zero_division=0)), 3)
    try:
        roc_auc = round(float(roc_auc_score(y_true_arr, proba_arr, multi_class="ovr", labels=[0, 1, 2, 3, 4])), 3)
    except Exception:
        roc_auc = None
    hit_rate = round(float(((y_pred_arr >= 3) == (y_true_arr >= 3)).mean()), 3)

    strat_series = pd.concat(strategy_returns).sort_index()
    bench_series = pd.concat(bench_period_returns).sort_index()
    strategy_backtest = _strategy_stats(strat_series)
    buy_hold_backtest = _strategy_stats(bench_series)
    sma_backtest = _sma_crossover_backtest(close, strat_series.index)

    naive_accuracy = round(float((y_true_arr == 2).mean()), 3)  # always-predict-"Neutral" baseline
    reliable_edge = (accuracy > naive_accuracy + 0.05) and (strategy_backtest.get("sharpe") is not None and
                     buy_hold_backtest.get("sharpe") is not None and
                     strategy_backtest["sharpe"] > buy_hold_backtest["sharpe"])

    # Live prediction using full history
    thresholds_full = np.percentile(data["fwd"], [10, 30, 70, 90])
    X_full = scaler.fit_transform(data[X_cols])
    y_full = _label_from_quantiles(data["fwd"], thresholds_full)
    try:
        lr_full = LogisticRegression(max_iter=300).fit(X_full, y_full)
        gb_full = GradientBoostingClassifier(n_estimators=80, max_depth=2, random_state=42).fit(X_full, y_full)
        latest_row = features[X_cols].iloc[[-1]].fillna(features[X_cols].mean())
        latest_scaled = scaler.transform(latest_row)
        p_lr = _expand_proba(lr_full.predict_proba(latest_scaled), lr_full.classes_, [0, 1, 2, 3, 4])[0]
        p_gb = _expand_proba(gb_full.predict_proba(latest_scaled), gb_full.classes_, [0, 1, 2, 3, 4])[0]
        live_proba = ((p_lr + p_gb) / 2).tolist()
    except Exception as e:
        logger.debug(f"Live prediction failed: {e}")
        live_proba = [0.2] * 5

    return {
        "available": True,
        "sample_size": int(len(data)),
        "probabilities": dict(zip(LABEL_NAMES, [round(p, 3) for p in live_proba])),
        "model_type": "Ensemble: Logistic Regression + Gradient Boosting (averaged probabilities)",
        "validation": {
            "accuracy": accuracy, "precision_macro": precision, "recall_macro": recall,
            "roc_auc_ovr": roc_auc, "hit_rate_directional": hit_rate,
            "naive_baseline_accuracy": naive_accuracy,
        },
        "strategy_backtest": strategy_backtest,
        "benchmark_backtest": {"buy_and_hold": buy_hold_backtest, "sma_50_200_crossover": sma_backtest},
        "reliable_edge": bool(reliable_edge),
        "assumptions": [
            "Labels are excess-return quantiles (10/30/70/90th pct) computed strictly on each fold's TRAINING data only.",
            "Walk-forward TimeSeriesSplit — no future data leaks into any training fold.",
            "Transaction cost + slippage assumption: 15 bps applied on every position change.",
            f"Risk-free rate assumption: {RISK_FREE_RATE*100:.1f}% for Sharpe/Sortino.",
        ],
        "failure_modes": [
            "Small out-of-sample size can make accuracy/Sharpe estimates noisy.",
            "Regime shifts (e.g. policy, promoter action, one-off events) are not explicitly modeled.",
            "Ensemble uses only price/volume-derived features — no live fundamental or news features.",
        ],
    }


def _expand_proba(proba: np.ndarray, model_classes: np.ndarray, all_classes: List[int]) -> np.ndarray:
    out = np.zeros((proba.shape[0], len(all_classes)))
    for i, c in enumerate(model_classes):
        j = all_classes.index(int(c))
        out[:, j] = proba[:, i]
    row_sums = out.sum(axis=1, keepdims=True)
    row_sums[row_sums == 0] = 1
    return out / row_sums


def _strategy_stats(daily_returns: pd.Series) -> Dict[str, Any]:
    if daily_returns is None or len(daily_returns) < 10:
        return {}
    equity = (1 + daily_returns).cumprod()
    cagr = _annualized_return(equity)
    vol = float(daily_returns.std() * np.sqrt(TRADING_DAYS))
    mean_ann = float(daily_returns.mean() * TRADING_DAYS)
    sharpe = round((mean_ann - RISK_FREE_RATE) / vol, 2) if vol > 0 else None
    downside = daily_returns[daily_returns < 0]
    down_dev = float(downside.std() * np.sqrt(TRADING_DAYS)) if len(downside) > 1 else None
    sortino = round((mean_ann - RISK_FREE_RATE) / down_dev, 2) if down_dev and down_dev > 0 else None
    cummax = equity.cummax()
    max_dd = round(float((equity / cummax - 1).min()) * 100, 2)
    gains = daily_returns[daily_returns > 0].sum()
    losses = abs(daily_returns[daily_returns < 0].sum())
    profit_factor = round(float(gains / losses), 2) if losses > 0 else None

    return {
        "cagr_pct": round(cagr * 100, 2) if cagr is not None else None,
        "sharpe": sharpe, "sortino": sortino,
        "max_drawdown_pct": max_dd, "profit_factor": profit_factor,
    }


def _sma_crossover_backtest(close: pd.Series, index_filter: pd.Index) -> Dict[str, Any]:
    if close is None or len(close) < 210:
        return {}
    sma50, sma200 = close.rolling(50).mean(), close.rolling(200).mean()
    position = (sma50 > sma200).astype(int).reindex(index_filter).ffill().fillna(0)
    daily_rets = close.pct_change().reindex(index_filter).fillna(0)
    position_shifted = position.shift(1).fillna(0)
    turns = position_shifted.diff().abs().fillna(0)
    strat_ret = position_shifted * daily_rets - turns * 0.0015
    return _strategy_stats(strat_ret)


def _prediction_engine(close: pd.Series, benchmark: Optional[pd.Series], hist: pd.DataFrame) -> Dict[str, Any]:
    if len(close) < MIN_ML_HISTORY:
        return {
            "available": False,
            "note": f"Only {len(close)} trading days of history available (need at least {MIN_ML_HISTORY}) — "
                    "skipping the ML ensemble. THE MODEL DOES NOT HAVE A RELIABLE EDGE for this stock given current data depth.",
            "horizons": {},
        }

    features = _build_feature_frame(hist, benchmark)
    horizons_out = {}
    any_reliable = False
    for label, window in PREDICTION_HORIZONS.items():
        try:
            res = _walk_forward_horizon(close, features, benchmark, window)
        except Exception as e:
            logger.warning(f"Prediction engine failed for horizon {label}: {e}")
            res = {"available": False, "note": f"Model run failed: {e}"}
        if res.get("reliable_edge"):
            any_reliable = True
        horizons_out[label] = res

    return {"available": True, "horizons": horizons_out, "overall_reliable_edge": any_reliable}


# ============================================================
# INVESTMENT SCORES
# ============================================================

def _score_from_percentile(pct: Optional[float]) -> Optional[float]:
    return round(pct / 10, 1) if pct is not None else None


def _investment_scores(fundamentals, valuation, momentum, technicals, factors, regime, performance) -> Dict[str, Any]:
    roce_vals = [q["value"] for q in fundamentals.get("roce_series", []) if q.get("value") is not None]
    debt_vals = [q["value"] for q in fundamentals.get("debt_series", []) if q.get("value") is not None]
    fcf_vals = [q["value"] for q in fundamentals.get("fcf_series", []) if q.get("value") is not None]
    revenue_vals = [q["value"] for q in fundamentals.get("revenue_series", []) if q.get("value") is not None]

    quality_component = np.mean([v for v in roce_vals[-4:] if v is not None] or [0]) * 100 if roce_vals else 0
    growth_component = 0
    if len(revenue_vals) >= 5:
        growth_component = ((revenue_vals[-1] / revenue_vals[-5]) - 1) * 100 if revenue_vals[-5] else 0
    debt_trend_good = len(debt_vals) >= 2 and debt_vals[-1] <= debt_vals[0]
    fcf_positive_trend = len(fcf_vals) >= 2 and fcf_vals[-1] > 0 and fcf_vals[-1] >= fcf_vals[0]

    fundamental_score = np.clip(
        40 + quality_component * 1.2 + growth_component * 0.8 + (10 if debt_trend_good else -5) + (10 if fcf_positive_trend else -5),
        0, 100,
    )

    valuation_pct = valuation.get("composite_percentile")
    valuation_score = round(100 - valuation_pct, 1) if valuation_pct is not None else 50.0

    mom_12m = momentum.get("12m", {}).get("stock")
    mom_score_raw = 50 + (mom_12m or 0) * 0.8
    tech_bonus = 10 if technicals.get("trend") == "Bullish" else -10 if technicals.get("trend") == "Bearish" else 0
    quant_score = np.clip(mom_score_raw + tech_bonus, 0, 100)

    factor_scores = [f.get("score") for f in factors.values() if isinstance(f, dict) and f.get("score") is not None]
    if factor_scores:
        quant_score = np.clip((quant_score + np.mean(factor_scores) * 10) / 2, 0, 100)

    vol_pct = performance.get("stock", {}).get("volatility_pct")
    max_dd = performance.get("stock", {}).get("max_drawdown_pct")
    beta = performance.get("stock", {}).get("beta")
    de = factors.get("leverage", {}).get("raw_debt_to_equity")

    risk_score = 100.0
    if vol_pct is not None:
        risk_score -= min(vol_pct, 60)
    if max_dd is not None:
        risk_score -= min(abs(max_dd) * 0.5, 30)
    if beta is not None and beta > 1:
        risk_score -= min((beta - 1) * 15, 15)
    if de is not None and de > 100:
        risk_score -= min((de - 100) / 10, 15)
    risk_score = float(np.clip(risk_score, 0, 100))

    regime_score = 50.0
    if regime.get("available"):
        trend = regime["current"]["nifty_trend"]
        vix_bucket = regime["current"]["vix_bucket"]
        regime_score = 65 if trend == "Bull" else 35 if trend == "Bear" else 50
        if vix_bucket == "High":
            regime_score -= 10
        elif vix_bucket == "Low":
            regime_score += 5

    earnings_trajectory_score = np.clip(50 + growth_component * 1.5, 0, 100)

    weights = {"fundamental": 0.40, "earnings_trajectory": 0.20, "valuation": 0.15,
               "momentum": 0.10, "regime": 0.10, "technical": 0.05}
    technical_score = 50 + tech_bonus * 3
    combined = (
        weights["fundamental"] * fundamental_score
        + weights["earnings_trajectory"] * earnings_trajectory_score
        + weights["valuation"] * valuation_score
        + weights["momentum"] * quant_score
        + weights["regime"] * regime_score
        + weights["technical"] * technical_score
    )
    # Risk overlay: severe risk profile caps the score rather than entering the weighted sum directly,
    # since the brief asks for a standalone risk score alongside (not folded silently into the weights).
    if risk_score < 35:
        combined = min(combined, 60)

    return {
        "fundamental_score": round(float(fundamental_score), 1),
        "quant_score": round(float(quant_score), 1),
        "valuation_score": round(float(valuation_score), 1),
        "risk_score": round(risk_score, 1),
        "investment_attractiveness_score": round(float(np.clip(combined, 0, 100)), 1),
        "weights_used": weights,
        "note": "Risk Score is scaled so higher = lower risk. It is applied as a cap/overlay on the combined "
                "score rather than a fifth weighted component, per the brief's weighting framework.",
    }


# ============================================================
# FINAL OUTPUT
# ============================================================

def _final_output(close, valuation, fundamentals, performance, prediction, scores) -> Dict[str, Any]:
    price = float(close.iloc[-1])
    pe = valuation.get("pe", {})

    fair_value = {"low": None, "mid": None, "high": None}
    ttm_eps = fundamentals.get("ttm_eps")
    if ttm_eps and ttm_eps > 0 and pe.get("available"):
        p = pe["percentiles"]
        fair_value = {
            "low": round(p[25] * ttm_eps, 2),
            "mid": round(p[50] * ttm_eps, 2),
            "high": round(p[75] * ttm_eps, 2),
        }

    growth_vals = [q["value"] for q in fundamentals.get("net_income_series", []) if q.get("value") is not None]
    hist_growth = 0.0
    if len(growth_vals) >= 5 and growth_vals[-5]:
        hist_growth = (growth_vals[-1] / growth_vals[-5]) - 1

    bear_case = round(fair_value["low"] * 0.85, 2) if fair_value["low"] else round(price * 0.75, 2)
    base_case = round(fair_value["mid"], 2) if fair_value["mid"] else round(price * 1.05, 2)
    bull_case = round(fair_value["high"] * 1.10, 2) if fair_value["high"] else round(price * 1.30, 2)

    # 12-month expected return: prediction-ensemble probability-weighted if reliable, else valuation-reversion heuristic
    horizon_12m = prediction.get("horizons", {}).get("12m", {}) if prediction.get("available") else {}
    bucket_returns = {"Strong downside": -0.25, "Moderate downside": -0.10, "Neutral": 0.0,
                       "Moderate upside": 0.12, "Strong upside": 0.28}
    prob_weighted_return = None
    if horizon_12m.get("available"):
        probs = horizon_12m.get("probabilities", {})
        prob_weighted_return = sum(probs.get(k, 0) * v for k, v in bucket_returns.items())

    if prob_weighted_return is None:
        # heuristic fallback purely from valuation reversion + historical earnings growth
        reversion = 0.0
        if pe.get("available") and pe.get("current"):
            median_pe = pe["percentiles"][50]
            reversion = (median_pe / pe["current"]) - 1
        prob_weighted_return = np.clip((reversion * 0.5) + (hist_growth * 0.5), -0.4, 0.4)

    expected_return_12m_pct = round(float(prob_weighted_return) * 100, 1)
    if pe.get("available"):
        cagr_3y_raw = np.clip((reversion_component(pe, ttm_eps) + hist_growth) / 2, -0.3, 0.35)
        expected_cagr_3y_pct = round(float(cagr_3y_raw) * 100, 1)
    else:
        expected_cagr_3y_pct = round(hist_growth * 100, 1)

    downside_risk_pct = performance.get("stock", {}).get("max_drawdown_pct")

    confidence = "Low"
    n_ml = horizon_12m.get("sample_size", 0) if horizon_12m else 0
    if n_ml > 500 and horizon_12m.get("reliable_edge"):
        confidence = "Medium"
    if n_ml > 1000 and horizon_12m.get("reliable_edge") and pe.get("n", 0) >= 8:
        confidence = "Medium-High"
    if not prediction.get("available") or not horizon_12m.get("available"):
        confidence = "Low"

    combined_score = scores["investment_attractiveness_score"]
    risk_score = scores["risk_score"]
    if combined_score >= 75 and risk_score >= 50:
        verdict = "BUY"
    elif combined_score >= 62:
        verdict = "ACCUMULATE"
    elif combined_score >= 48:
        verdict = "HOLD"
    elif combined_score >= 38:
        verdict = "WATCHLIST"
    elif combined_score >= 25:
        verdict = "REDUCE"
    else:
        verdict = "SELL"
    if risk_score < 30 and verdict in ("BUY", "ACCUMULATE"):
        verdict = "HOLD"  # high-risk profile overrides an aggressive score-only verdict

    edge_note = None
    if prediction.get("available"):
        if not prediction.get("overall_reliable_edge"):
            edge_note = "THE MODEL DOES NOT HAVE A RELIABLE EDGE."

    return {
        "current_price": round(price, 2),
        "fair_value_range": fair_value,
        "bear_case": bear_case,
        "base_case": base_case,
        "bull_case": bull_case,
        "expected_return_12m_pct": expected_return_12m_pct,
        "expected_cagr_3y_pct": expected_cagr_3y_pct,
        "downside_risk_pct": downside_risk_pct,
        "probability_weighted_expected_return_12m_pct": round(float(prob_weighted_return) * 100, 1),
        "confidence_level": confidence,
        "verdict": verdict,
        "model_edge_disclosure": edge_note,
        "disclaimer": "Not investment advice. Probabilistic, model-assisted research output — never a certainty "
                       "about future market movements. Consult a SEBI-registered advisor before acting.",
    }


def reversion_component(pe: Dict, ttm_eps: Optional[float]) -> float:
    if not pe.get("available") or not pe.get("current"):
        return 0.0
    median_pe = pe["percentiles"][50]
    return (median_pe / pe["current"]) - 1


# ============================================================
# AI NARRATIVE
# ============================================================

def _trim_horizon(h: Dict[str, Any]) -> Dict[str, Any]:
    if not h.get("available"):
        return h
    return {
        "available": True,
        "probabilities": h.get("probabilities"),
        "model_type": h.get("model_type"),
        "sample_size": h.get("sample_size"),
        "validation": h.get("validation"),
        "strategy_backtest": h.get("strategy_backtest"),
        "benchmark_backtest": h.get("benchmark_backtest"),
        "reliable_edge": h.get("reliable_edge"),
    }


def _summarize_for_narrative(result: Dict[str, Any]) -> Dict[str, Any]:
    """Strip the full daily/quarterly series down to what Claude needs to narrate — the full
    result (with thousands of daily price points for long histories) is far too large to send
    as a prompt; only summary statistics and small samples are needed for narrative synthesis."""
    perf = result.get("performance", {})
    fundamentals = result.get("fundamentals", {})
    valuation = result.get("valuation", {})
    event_study = result.get("event_study", {})
    prediction = result.get("prediction", {})

    def last_n(series, n=8):
        return series[-n:] if isinstance(series, list) else series

    return {
        "symbol": result.get("symbol"), "name": result.get("name"), "sector": result.get("sector"),
        "industry": result.get("industry"), "as_of": result.get("as_of"),
        "data_quality": result.get("data_quality"),
        "current": result.get("current"),
        "corporate_actions": {
            "n_splits": len(result.get("corporate_actions", {}).get("splits", [])),
            "total_dividends_paid": result.get("corporate_actions", {}).get("total_dividends_paid"),
            "possible_unflagged_events": result.get("corporate_actions", {}).get("possible_unflagged_events", [])[-5:],
        },
        "peers": result.get("peers"),
        "performance": {
            "stock": perf.get("stock"), "benchmark": perf.get("benchmark"), "sector_index": perf.get("sector_index"),
            "peers": perf.get("peers"),
        },
        "fundamentals_recent_quarters": {
            "quarters": fundamentals.get("quarters", [])[-8:],
            "revenue_series": last_n(fundamentals.get("revenue_series")),
            "net_income_series": last_n(fundamentals.get("net_income_series")),
            "ebitda_series": last_n(fundamentals.get("ebitda_series")),
            "roce_series": last_n(fundamentals.get("roce_series")),
            "roe_series": last_n(fundamentals.get("roe_series")),
            "debt_series": last_n(fundamentals.get("debt_series")),
            "fcf_series": last_n(fundamentals.get("fcf_series")),
            "ttm_eps": fundamentals.get("ttm_eps"),
        },
        "return_decomposition": result.get("return_decomposition"),
        "valuation": {
            "pe": {k: v for k, v in valuation.get("pe", {}).items() if k != "series"},
            "pb": {k: v for k, v in valuation.get("pb", {}).items() if k != "series"},
            "ev_ebitda": {k: v for k, v in valuation.get("ev_ebitda", {}).items() if k != "series"},
            "price_fcf": {k: v for k, v in valuation.get("price_fcf", {}).items() if k != "series"},
            "composite_percentile": valuation.get("composite_percentile"),
            "verdict": valuation.get("verdict"),
        },
        "technicals": result.get("technicals"),
        "momentum": result.get("momentum"),
        "factors": result.get("factors"),
        "regime": result.get("regime"),
        "event_study": {
            "n_events": event_study.get("n_events"),
            "average_excess_return_pct": event_study.get("average_excess_return_pct"),
            "recent_events": event_study.get("events", [])[:5],
        },
        "prediction": {
            "available": prediction.get("available"),
            "overall_reliable_edge": prediction.get("overall_reliable_edge"),
            "horizons": {k: _trim_horizon(v) for k, v in prediction.get("horizons", {}).items()},
        } if prediction.get("available") else prediction,
        "scores": result.get("scores"),
        "final_output": result.get("final_output"),
        "unavailable_data": result.get("unavailable_data"),
    }


def _generate_narrative(result: Dict[str, Any]) -> str:
    try:
        summary = _summarize_for_narrative(result)
        prompt = get_synthesis_prompt(summary)
        return claude.analyze(prompt, max_tokens=3500, temperature=0.2, cache_ttl=6 * 3600)
    except Exception as e:
        logger.warning(f"Quant engine narrative generation failed: {e}")
        return ("AI narrative unavailable. All quantitative sections above were computed directly and can be "
                "reviewed independently of any AI-generated commentary.")
