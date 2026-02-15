"""
PEAD (Post-Earnings Announcement Drift) Scanner.

Identifies stocks where strong earnings surprises haven't been fully priced in.
Fetches quarterly financials, computes QoQ and YoY growth, overlays technicals,
and ranks by PEAD opportunity score.

Key metrics:
- Earnings Surprise %: Actual EPS vs Estimate
- Revenue QoQ Growth: Quarter-over-quarter revenue change
- Revenue YoY Growth: Year-over-year revenue change
- Net Profit QoQ/YoY Growth
- EBITDA margin trend
- Technical confirmation (post-earnings price action, RSI, MACD, volume)
"""
import yfinance as yf
import pandas as pd
import numpy as np
import ta
import time
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from backend.utils.logger import logger
from backend.data.cache.memory_cache import cache
from backend.data.sources.nse import NIFTY_50, NIFTY_NEXT_50, MIDCAP_150, SMALLCAP_250, ALL_NSE_STOCKS, ALL_WITH_SMALLCAP, SECTOR_MAP


def scan_pead(stock_list: str = "nifty100") -> Dict[str, Any]:
    """
    Scan stocks for PEAD opportunities.
    Returns stocks with recent earnings surprises, growth metrics, and technical setup.
    """
    cache_key = f"pead_scan:{stock_list}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    if stock_list == "nifty50":
        symbols = NIFTY_50
    elif stock_list == "nifty100":
        symbols = NIFTY_50 + NIFTY_NEXT_50
    elif stock_list == "all":
        symbols = ALL_NSE_STOCKS  # Nifty 50 + Next 50 + Midcap 150
    elif stock_list == "smallcap":
        symbols = SMALLCAP_250
    elif stock_list == "all_with_smallcap":
        symbols = ALL_WITH_SMALLCAP  # Full universe: ~500 stocks
    else:
        symbols = NIFTY_50 + NIFTY_NEXT_50

    logger.info(f"PEAD scanner: analyzing {len(symbols)} stocks...")

    results = []
    errors = 0

    for i, symbol in enumerate(symbols):
        try:
            stock_data = _analyze_stock_pead(symbol)
            if stock_data:
                results.append(stock_data)
        except Exception as e:
            logger.debug(f"PEAD error for {symbol}: {e}")
            errors += 1

        # Rate limiting
        if (i + 1) % 5 == 0:
            time.sleep(0.3)

    # Separate into categories
    positive_surprise = [r for r in results if r.get("earnings_surprise_pct") and r["earnings_surprise_pct"] > 0]
    negative_surprise = [r for r in results if r.get("earnings_surprise_pct") and r["earnings_surprise_pct"] < 0]
    strong_growth = [r for r in results if r.get("revenue_yoy_growth") and r["revenue_yoy_growth"] > 15]
    profit_surge = [r for r in results if r.get("net_profit_yoy_growth") and r["net_profit_yoy_growth"] > 25]

    # Rank by PEAD score (highest first)
    results.sort(key=lambda x: x.get("pead_score", 0), reverse=True)
    positive_surprise.sort(key=lambda x: x.get("earnings_surprise_pct", 0), reverse=True)
    strong_growth.sort(key=lambda x: x.get("revenue_yoy_growth", 0), reverse=True)
    profit_surge.sort(key=lambda x: x.get("net_profit_yoy_growth", 0), reverse=True)

    output = {
        "total_scanned": len(symbols),
        "total_with_data": len(results),
        "errors": errors,
        "all_stocks": results,
        "positive_surprise": positive_surprise,
        "negative_surprise": negative_surprise,
        "strong_revenue_growth": strong_growth,
        "profit_surge": profit_surge,
        "summary": {
            "positive_surprises": len(positive_surprise),
            "negative_surprises": len(negative_surprise),
            "strong_revenue_growth_15pct": len(strong_growth),
            "profit_surge_25pct": len(profit_surge),
        },
    }

    cache.set(cache_key, output, ttl=900)  # Cache 15 min
    logger.info(f"PEAD scan complete: {len(results)} stocks analyzed, {len(positive_surprise)} positive surprises")
    return output


def _analyze_stock_pead(symbol: str) -> Optional[Dict[str, Any]]:
    """Analyze a single stock for PEAD signals."""
    yf_symbol = f"{symbol}.NS"

    try:
        ticker = yf.Ticker(yf_symbol)
        info = ticker.info or {}

        # ====== QUARTERLY FINANCIALS ======
        qf = ticker.quarterly_financials
        if qf is None or qf.empty:
            return None

        # Get dates (columns) sorted newest first
        dates = sorted(qf.columns, reverse=True)
        if len(dates) < 2:
            return None

        # Extract key financials
        quarters = []
        for d in dates[:6]:  # Last 6 quarters max
            q = {"date": d.strftime("%Y-%m-%d"), "quarter_label": _quarter_label(d)}

            q["revenue"] = _safe_val(qf, "Total Revenue", d)
            q["net_income"] = _safe_val(qf, "Net Income", d)
            q["operating_income"] = _safe_val(qf, "Operating Income", d)
            q["ebitda"] = _safe_val(qf, "EBITDA", d)
            q["gross_profit"] = _safe_val(qf, "Gross Profit", d)
            q["diluted_eps"] = _safe_val(qf, "Diluted EPS", d)
            q["basic_eps"] = _safe_val(qf, "Basic EPS", d)

            # Margins
            if q["revenue"] and q["revenue"] > 0:
                if q["net_income"]:
                    q["net_margin"] = round(q["net_income"] / q["revenue"] * 100, 2)
                if q["ebitda"]:
                    q["ebitda_margin"] = round(q["ebitda"] / q["revenue"] * 100, 2)
                if q["operating_income"]:
                    q["operating_margin"] = round(q["operating_income"] / q["revenue"] * 100, 2)

            quarters.append(q)

        if not quarters:
            return None

        latest = quarters[0]

        # ====== QoQ GROWTH (vs previous quarter) ======
        qoq = {}
        if len(quarters) >= 2:
            prev_q = quarters[1]
            qoq["revenue"] = _calc_growth(latest.get("revenue"), prev_q.get("revenue"))
            qoq["net_income"] = _calc_growth(latest.get("net_income"), prev_q.get("net_income"))
            qoq["ebitda"] = _calc_growth(latest.get("ebitda"), prev_q.get("ebitda"))
            qoq["operating_income"] = _calc_growth(latest.get("operating_income"), prev_q.get("operating_income"))
            qoq["eps"] = _calc_growth(latest.get("diluted_eps"), prev_q.get("diluted_eps"))

        # ====== YoY GROWTH (vs same quarter last year) ======
        yoy = {}
        # Find same quarter from previous year (4 quarters back)
        if len(quarters) >= 5:
            yoy_q = quarters[4]
            yoy["revenue"] = _calc_growth(latest.get("revenue"), yoy_q.get("revenue"))
            yoy["net_income"] = _calc_growth(latest.get("net_income"), yoy_q.get("net_income"))
            yoy["ebitda"] = _calc_growth(latest.get("ebitda"), yoy_q.get("ebitda"))
            yoy["operating_income"] = _calc_growth(latest.get("operating_income"), yoy_q.get("operating_income"))
            yoy["eps"] = _calc_growth(latest.get("diluted_eps"), yoy_q.get("diluted_eps"))

        # ====== EARNINGS SURPRISE ======
        earnings_surprise = None
        last_earnings_date = None
        days_since_earnings = None

        try:
            ed = ticker.earnings_dates
            if ed is not None and not ed.empty:
                # Find most recent reported earnings
                reported = ed[ed["Reported EPS"].notna()]
                if not reported.empty:
                    last_row = reported.iloc[0]
                    earnings_surprise = _safe_float(last_row.get("Surprise(%)"))
                    last_earnings_date = reported.index[0]
                    if hasattr(last_earnings_date, 'tz_localize'):
                        last_earnings_date = last_earnings_date.tz_localize(None) if last_earnings_date.tzinfo else last_earnings_date
                    elif hasattr(last_earnings_date, 'tz_convert'):
                        last_earnings_date = last_earnings_date.tz_convert(None)
                    try:
                        days_since_earnings = (datetime.now() - pd.Timestamp(last_earnings_date).to_pydatetime().replace(tzinfo=None)).days
                    except:
                        days_since_earnings = None
        except Exception:
            pass

        # ====== TECHNICALS ======
        technicals = _compute_technicals(ticker, symbol)

        # ====== PRICE DATA ======
        price = _safe_float(info.get("regularMarketPrice") or info.get("currentPrice"))
        prev_close = _safe_float(info.get("regularMarketPreviousClose"))
        change_pct = None
        if price and prev_close and prev_close > 0:
            change_pct = round((price - prev_close) / prev_close * 100, 2)

        # ====== PEAD SCORE ======
        pead_score = _compute_pead_score(
            earnings_surprise=earnings_surprise,
            days_since_earnings=days_since_earnings,
            revenue_yoy=yoy.get("revenue"),
            profit_yoy=yoy.get("net_income"),
            revenue_qoq=qoq.get("revenue"),
            profit_qoq=qoq.get("net_income"),
            technicals=technicals,
        )

        # ====== GROWTH TREND (last 4 quarters revenue) ======
        revenue_trend = []
        for q in reversed(quarters[:4]):
            if q.get("revenue"):
                revenue_trend.append({
                    "quarter": q["quarter_label"],
                    "revenue": q["revenue"],
                })

        profit_trend = []
        for q in reversed(quarters[:4]):
            if q.get("net_income"):
                profit_trend.append({
                    "quarter": q["quarter_label"],
                    "net_income": q["net_income"],
                })

        return {
            "symbol": symbol,
            "name": info.get("shortName") or info.get("longName") or symbol,
            "sector": info.get("sector") or SECTOR_MAP.get(symbol, ""),
            "price": price,
            "change_pct": change_pct,
            "market_cap": _safe_float(info.get("marketCap")),
            "pe_ratio": _safe_float(info.get("trailingPE")),

            # Earnings surprise
            "earnings_surprise_pct": earnings_surprise,
            "last_earnings_date": last_earnings_date.strftime("%Y-%m-%d") if last_earnings_date else None,
            "days_since_earnings": days_since_earnings,

            # Latest quarter
            "latest_quarter": latest.get("quarter_label"),
            "latest_revenue": latest.get("revenue"),
            "latest_net_income": latest.get("net_income"),
            "latest_ebitda": latest.get("ebitda"),
            "latest_eps": latest.get("diluted_eps"),
            "net_margin": latest.get("net_margin"),
            "ebitda_margin": latest.get("ebitda_margin"),
            "operating_margin": latest.get("operating_margin"),

            # QoQ growth
            "revenue_qoq_growth": qoq.get("revenue"),
            "net_profit_qoq_growth": qoq.get("net_income"),
            "ebitda_qoq_growth": qoq.get("ebitda"),
            "eps_qoq_growth": qoq.get("eps"),

            # YoY growth
            "revenue_yoy_growth": yoy.get("revenue"),
            "net_profit_yoy_growth": yoy.get("net_income"),
            "ebitda_yoy_growth": yoy.get("ebitda"),
            "eps_yoy_growth": yoy.get("eps"),

            # Trends (for charts)
            "revenue_trend": revenue_trend,
            "profit_trend": profit_trend,
            "quarters": quarters[:4],

            # Technicals
            "technicals": technicals,

            # PEAD Score
            "pead_score": pead_score,
        }

    except Exception as e:
        logger.debug(f"PEAD analysis failed for {symbol}: {e}")
        return None


def _safe_val(df: pd.DataFrame, key: str, col) -> Optional[float]:
    """Safely extract a value from quarterly financials."""
    try:
        if key in df.index:
            val = df.loc[key, col]
            if pd.notna(val):
                return float(val)
    except (KeyError, TypeError, ValueError):
        pass
    return None


def _safe_float(val) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return None
        return round(f, 2)
    except (TypeError, ValueError):
        return None


def _calc_growth(current, previous) -> Optional[float]:
    """Calculate growth percentage."""
    if current is None or previous is None or previous == 0:
        return None
    try:
        return round((current - previous) / abs(previous) * 100, 2)
    except (TypeError, ZeroDivisionError):
        return None


def _quarter_label(dt) -> str:
    """Convert date to quarter label like Q3 FY25."""
    month = dt.month
    year = dt.year
    if month <= 3:
        return f"Q4 FY{str(year)[-2:]}"
    elif month <= 6:
        return f"Q1 FY{str(year + 1)[-2:]}"
    elif month <= 9:
        return f"Q2 FY{str(year + 1)[-2:]}"
    else:
        return f"Q3 FY{str(year + 1)[-2:]}"


def _compute_technicals(ticker, symbol: str) -> Dict[str, Any]:
    """Compute key technical indicators for PEAD overlay."""
    try:
        hist = ticker.history(period="6mo")
        if hist.empty or len(hist) < 20:
            return {}

        close = hist["Close"].astype(float)
        high = hist["High"].astype(float)
        low = hist["Low"].astype(float)
        volume = hist["Volume"].astype(float)

        price = _safe_float(close.iloc[-1])
        result = {"price": price}

        # RSI
        rsi = ta.momentum.rsi(close, window=14)
        result["rsi"] = _safe_float(rsi.iloc[-1])
        result["rsi_signal"] = "Overbought" if result["rsi"] and result["rsi"] > 70 else "Oversold" if result["rsi"] and result["rsi"] < 30 else "Neutral"

        # MACD
        macd_obj = ta.trend.MACD(close)
        macd_val = _safe_float(macd_obj.macd().iloc[-1])
        signal_val = _safe_float(macd_obj.macd_signal().iloc[-1])
        result["macd"] = macd_val
        result["macd_signal"] = signal_val
        result["macd_bullish"] = macd_val > signal_val if macd_val and signal_val else None

        # EMAs
        if len(close) >= 20:
            result["ema_20"] = _safe_float(ta.trend.ema_indicator(close, window=20).iloc[-1])
        if len(close) >= 50:
            result["ema_50"] = _safe_float(ta.trend.ema_indicator(close, window=50).iloc[-1])

        # Price vs EMAs
        if price and result.get("ema_20"):
            result["above_ema20"] = price > result["ema_20"]
        if price and result.get("ema_50"):
            result["above_ema50"] = price > result["ema_50"]

        # Volume trend
        if len(volume) >= 20:
            avg_vol = _safe_float(volume.iloc[-20:].mean())
            curr_vol = _safe_float(volume.iloc[-1])
            result["volume_ratio"] = round(curr_vol / avg_vol, 2) if avg_vol and avg_vol > 0 else None

        # Post-earnings price action (if we can detect earnings date)
        # 5-day and 20-day returns
        if len(close) >= 5:
            result["return_5d"] = _safe_float((close.iloc[-1] / close.iloc[-5] - 1) * 100)
        if len(close) >= 20:
            result["return_20d"] = _safe_float((close.iloc[-1] / close.iloc[-20] - 1) * 100)
        if len(close) >= 60:
            result["return_3m"] = _safe_float((close.iloc[-1] / close.iloc[-60] - 1) * 100)

        # ADX
        if len(hist) >= 28:
            adx_obj = ta.trend.ADXIndicator(high, low, close)
            result["adx"] = _safe_float(adx_obj.adx().iloc[-1])
            result["di_plus"] = _safe_float(adx_obj.adx_pos().iloc[-1])
            result["di_minus"] = _safe_float(adx_obj.adx_neg().iloc[-1])
            result["trend_strength"] = "Strong" if result["adx"] and result["adx"] > 25 else "Weak"

        # Technical verdict
        bullish_count = 0
        bearish_count = 0
        if result.get("above_ema20"):
            bullish_count += 1
        else:
            bearish_count += 1
        if result.get("above_ema50"):
            bullish_count += 1
        else:
            bearish_count += 1
        if result.get("macd_bullish"):
            bullish_count += 1
        else:
            bearish_count += 1
        if result.get("rsi") and 40 < result["rsi"] < 70:
            bullish_count += 1
        if result.get("adx") and result["adx"] > 25 and result.get("di_plus", 0) > result.get("di_minus", 0):
            bullish_count += 1

        if bullish_count >= 4:
            result["technical_verdict"] = "Strong Bullish"
        elif bullish_count >= 3:
            result["technical_verdict"] = "Bullish"
        elif bearish_count >= 3:
            result["technical_verdict"] = "Bearish"
        else:
            result["technical_verdict"] = "Neutral"

        return result

    except Exception as e:
        logger.debug(f"Technicals error for {symbol}: {e}")
        return {}


def _compute_pead_score(
    earnings_surprise: Optional[float],
    days_since_earnings: Optional[int],
    revenue_yoy: Optional[float],
    profit_yoy: Optional[float],
    revenue_qoq: Optional[float],
    profit_qoq: Optional[float],
    technicals: Dict,
) -> float:
    """
    Compute PEAD opportunity score (0-100).
    Higher = stronger drift potential.
    """
    score = 0

    # 1. Earnings surprise (max 30 pts)
    if earnings_surprise is not None:
        if earnings_surprise > 20:
            score += 30
        elif earnings_surprise > 10:
            score += 25
        elif earnings_surprise > 5:
            score += 20
        elif earnings_surprise > 0:
            score += 10

    # 2. Recency of earnings (max 15 pts) - PEAD is strongest in first 60 days
    if days_since_earnings is not None:
        if days_since_earnings <= 15:
            score += 15
        elif days_since_earnings <= 30:
            score += 12
        elif days_since_earnings <= 60:
            score += 8
        elif days_since_earnings <= 90:
            score += 4

    # 3. Revenue YoY growth (max 15 pts)
    if revenue_yoy is not None:
        if revenue_yoy > 30:
            score += 15
        elif revenue_yoy > 20:
            score += 12
        elif revenue_yoy > 10:
            score += 8
        elif revenue_yoy > 0:
            score += 4

    # 4. Profit YoY growth (max 15 pts)
    if profit_yoy is not None:
        if profit_yoy > 50:
            score += 15
        elif profit_yoy > 25:
            score += 12
        elif profit_yoy > 10:
            score += 8
        elif profit_yoy > 0:
            score += 4

    # 5. QoQ momentum (max 10 pts)
    if revenue_qoq is not None and revenue_qoq > 5:
        score += 5
    if profit_qoq is not None and profit_qoq > 5:
        score += 5

    # 6. Technical confirmation (max 15 pts)
    verdict = technicals.get("technical_verdict", "")
    if verdict == "Strong Bullish":
        score += 15
    elif verdict == "Bullish":
        score += 10
    elif verdict == "Neutral":
        score += 5

    return min(score, 100)
