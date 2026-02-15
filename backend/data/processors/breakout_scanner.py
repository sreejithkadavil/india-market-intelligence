"""
Technical Breakout Scanner - Detects stocks breaking bullish conditions.

Scans for these specific bullish breakout patterns:
1. Golden Cross: EMA 50 crosses above EMA 200
2. MACD Bullish Crossover: MACD line crosses above signal line
3. RSI Reversal from Oversold: RSI crosses above 30 from below
4. Bollinger Squeeze Breakout: Price breaks above upper band after squeeze
5. Volume Breakout: Price up with volume > 2x 20-day average
6. 52-Week High Breakout: Price within 2% of or above 52-week high
7. SuperTrend Flip: Price flips from below to above SuperTrend
8. EMA Stack Bullish: Price > EMA20 > EMA50 > EMA200 (perfect alignment)
9. ADX Trend Strength: ADX > 25 with +DI > -DI (strong bullish trend)
10. Stochastic Bullish Cross: %K crosses above %D from oversold zone
"""
import yfinance as yf
import pandas as pd
import numpy as np
import ta
import time
from typing import Dict, List, Any, Optional
from backend.utils.logger import logger
from backend.data.cache.memory_cache import cache
from backend.data.sources.nse import NIFTY_50, NIFTY_NEXT_50, MIDCAP_150, SMALLCAP_250, ALL_NSE_STOCKS, ALL_WITH_SMALLCAP, SECTOR_MAP


def scan_all_breakouts(stock_list: str = "nifty100") -> Dict[str, Any]:
    """
    Scan stocks for all bullish breakout conditions.
    Returns categorized results with confidence scores.
    """
    cache_key = f"breakout_scan:{stock_list}"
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

    logger.info(f"Breakout scanner: scanning {len(symbols)} stocks...")

    # Batch download all stock data
    all_data = _batch_download(symbols)

    results = {
        "golden_cross": [],
        "macd_crossover": [],
        "rsi_reversal": [],
        "bollinger_breakout": [],
        "volume_breakout": [],
        "52w_high_breakout": [],
        "supertrend_flip": [],
        "ema_stack_bullish": [],
        "adx_strong_trend": [],
        "stochastic_cross": [],
    }

    all_breakouts = []

    for symbol in symbols:
        if symbol not in all_data:
            continue

        df = all_data[symbol]
        if df is None or len(df) < 50:
            continue

        try:
            signals = _analyze_stock(symbol, df)
            if signals:
                # Categorize into result buckets
                for sig in signals:
                    sig_type = sig["type"]
                    if sig_type in results:
                        results[sig_type].append(sig)

                # Build composite entry
                total_strength = sum(s["strength"] for s in signals)
                all_breakouts.append({
                    "symbol": symbol,
                    "name": SECTOR_MAP.get(symbol, symbol),
                    "sector": SECTOR_MAP.get(symbol, ""),
                    "price": signals[0]["price"],
                    "change_pct": signals[0].get("change_pct", 0),
                    "signals": [s["type"] for s in signals],
                    "signal_details": [s["label"] for s in signals],
                    "signal_count": len(signals),
                    "total_strength": total_strength,
                    "confidence": min(total_strength / 10 * 100, 100),
                })
        except Exception as e:
            logger.debug(f"Error scanning {symbol}: {e}")
            continue

    # Sort by total strength (most bullish first)
    all_breakouts.sort(key=lambda x: x["total_strength"], reverse=True)

    # Sort each category by strength
    for key in results:
        results[key].sort(key=lambda x: x["strength"], reverse=True)

    output = {
        "total_scanned": len(symbols),
        "total_breakouts": len(all_breakouts),
        "breakout_stocks": all_breakouts,
        "by_category": {
            "golden_cross": results["golden_cross"],
            "macd_crossover": results["macd_crossover"],
            "rsi_reversal": results["rsi_reversal"],
            "bollinger_breakout": results["bollinger_breakout"],
            "volume_breakout": results["volume_breakout"],
            "52w_high_breakout": results["52w_high_breakout"],
            "supertrend_flip": results["supertrend_flip"],
            "ema_stack_bullish": results["ema_stack_bullish"],
            "adx_strong_trend": results["adx_strong_trend"],
            "stochastic_cross": results["stochastic_cross"],
        },
        "category_counts": {k: len(v) for k, v in results.items()},
    }

    cache.set(cache_key, output, ttl=600)  # Cache 10 minutes
    logger.info(f"Breakout scan complete: {len(all_breakouts)} stocks with breakouts out of {len(symbols)}")
    return output


def _batch_download(symbols: List[str]) -> Dict[str, pd.DataFrame]:
    """Batch download 1-year OHLCV data for all symbols."""
    suffix = ".NS"
    yf_symbols = [f"{s}{suffix}" for s in symbols]
    results = {}
    batch_size = 25

    for i in range(0, len(yf_symbols), batch_size):
        batch = yf_symbols[i:i + batch_size]
        batch_originals = symbols[i:i + batch_size]

        try:
            data = yf.download(
                batch, period="1y", group_by="ticker",
                threads=True, progress=False, auto_adjust=True,
            )
            if data.empty:
                continue

            if len(batch) == 1:
                if not data.empty and len(data) > 50:
                    results[batch_originals[0]] = data
            else:
                for j, yf_sym in enumerate(batch):
                    orig = batch_originals[j]
                    try:
                        if yf_sym in data.columns.get_level_values(0):
                            ticker_data = data[yf_sym].dropna(how="all")
                            if len(ticker_data) > 50:
                                results[orig] = ticker_data
                    except Exception:
                        pass
        except Exception as e:
            logger.warning(f"Batch download error: {e}")

        if i + batch_size < len(yf_symbols):
            time.sleep(0.3)

    logger.info(f"Downloaded data for {len(results)}/{len(symbols)} stocks")
    return results


def _safe(val, default=None):
    """Safely convert to float."""
    if val is None:
        return default
    try:
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return default
        return round(f, 4)
    except (TypeError, ValueError):
        return default


def _analyze_stock(symbol: str, df: pd.DataFrame) -> List[Dict]:
    """Analyze a single stock for all breakout conditions."""
    signals = []

    # Normalize column names
    col_map = {}
    for c in df.columns:
        cl = str(c).lower()
        if "close" in cl:
            col_map["close"] = c
        elif "high" in cl:
            col_map["high"] = c
        elif "low" in cl:
            col_map["low"] = c
        elif "open" in cl:
            col_map["open"] = c
        elif "volume" in cl:
            col_map["volume"] = c

    if "close" not in col_map:
        return signals

    close = df[col_map["close"]].astype(float)
    high = df[col_map["high"]].astype(float) if "high" in col_map else close
    low = df[col_map["low"]].astype(float) if "low" in col_map else close
    volume = df[col_map["volume"]].astype(float) if "volume" in col_map else None

    price = _safe(close.iloc[-1])
    prev_price = _safe(close.iloc[-2]) if len(close) >= 2 else price
    change_pct = round((price - prev_price) / prev_price * 100, 2) if price and prev_price and prev_price > 0 else 0

    base = {"symbol": symbol, "price": price, "change_pct": change_pct, "sector": SECTOR_MAP.get(symbol, "")}

    # ===== 1. GOLDEN CROSS: EMA50 crosses above EMA200 =====
    if len(close) >= 200:
        ema50 = ta.trend.ema_indicator(close, window=50)
        ema200 = ta.trend.ema_indicator(close, window=200)
        e50_now = _safe(ema50.iloc[-1])
        e50_prev = _safe(ema50.iloc[-2])
        e200_now = _safe(ema200.iloc[-1])
        e200_prev = _safe(ema200.iloc[-2])

        if e50_now and e200_now and e50_prev and e200_prev:
            # Cross in last 3 days
            for lookback in range(1, 4):
                if lookback < len(ema50):
                    e50_lb = _safe(ema50.iloc[-lookback])
                    e200_lb = _safe(ema200.iloc[-lookback])
                    e50_before = _safe(ema50.iloc[-lookback-1]) if lookback + 1 < len(ema50) else None
                    e200_before = _safe(ema200.iloc[-lookback-1]) if lookback + 1 < len(ema200) else None

                    if e50_lb and e200_lb and e50_before and e200_before:
                        if e50_lb > e200_lb and e50_before <= e200_before:
                            signals.append({
                                **base, "type": "golden_cross",
                                "label": f"Golden Cross (EMA50 crossed above EMA200 {lookback}d ago)",
                                "strength": 3,
                                "ema50": round(e50_now, 2), "ema200": round(e200_now, 2),
                            })
                            break

    # ===== 2. MACD BULLISH CROSSOVER =====
    if len(close) >= 35:
        macd_obj = ta.trend.MACD(close)
        macd_line = macd_obj.macd()
        signal_line = macd_obj.macd_signal()
        macd_hist = macd_obj.macd_diff()

        for lookback in range(1, 4):
            if lookback + 1 < len(macd_line):
                m_now = _safe(macd_line.iloc[-lookback])
                s_now = _safe(signal_line.iloc[-lookback])
                m_prev = _safe(macd_line.iloc[-lookback-1])
                s_prev = _safe(signal_line.iloc[-lookback-1])

                if m_now and s_now and m_prev and s_prev:
                    if m_now > s_now and m_prev <= s_prev:
                        # Extra strength if crossover above zero line
                        strength = 2 if m_now > 0 else 1.5
                        signals.append({
                            **base, "type": "macd_crossover",
                            "label": f"MACD Bullish Cross ({lookback}d ago)" + (" above zero" if m_now > 0 else ""),
                            "strength": strength,
                            "macd": round(m_now, 2), "signal": round(s_now, 2),
                        })
                        break

    # ===== 3. RSI REVERSAL FROM OVERSOLD =====
    if len(close) >= 15:
        rsi = ta.momentum.rsi(close, window=14)

        for lookback in range(1, 6):
            if lookback + 1 < len(rsi):
                rsi_now = _safe(rsi.iloc[-lookback])
                rsi_prev = _safe(rsi.iloc[-lookback-1])

                if rsi_now and rsi_prev:
                    # RSI crossed above 30 (exiting oversold)
                    if rsi_now > 30 and rsi_prev <= 30:
                        signals.append({
                            **base, "type": "rsi_reversal",
                            "label": f"RSI Reversal from Oversold ({lookback}d ago, RSI={rsi_now:.1f})",
                            "strength": 2,
                            "rsi": round(rsi_now, 1),
                        })
                        break
                    # RSI crossed above 50 (bullish momentum)
                    elif rsi_now > 50 and rsi_prev <= 50 and lookback <= 3:
                        signals.append({
                            **base, "type": "rsi_reversal",
                            "label": f"RSI crossed 50 ({lookback}d ago, RSI={rsi_now:.1f}) — Bullish momentum",
                            "strength": 1.5,
                            "rsi": round(rsi_now, 1),
                        })
                        break

    # ===== 4. BOLLINGER SQUEEZE BREAKOUT =====
    if len(close) >= 20:
        bb = ta.volatility.BollingerBands(close)
        bb_upper = bb.bollinger_hband()
        bb_lower = bb.bollinger_lband()
        bb_width = bb.bollinger_wband()

        w_now = _safe(bb_width.iloc[-1])
        w_5 = _safe(bb_width.iloc[-5]) if len(bb_width) >= 5 else None
        w_10 = _safe(bb_width.iloc[-10]) if len(bb_width) >= 10 else None
        bbu = _safe(bb_upper.iloc[-1])

        # Price breaking above upper band AND bandwidth was recently narrow (squeeze)
        if price and bbu and price > bbu:
            if w_now and w_10 and w_10 > 0:
                expansion = w_now / w_10
                if expansion > 1.5:  # Significant expansion
                    signals.append({
                        **base, "type": "bollinger_breakout",
                        "label": f"Bollinger Squeeze Breakout (price above upper band, width expanded {expansion:.1f}x)",
                        "strength": 2,
                        "bb_upper": round(bbu, 2), "bb_width_expansion": round(expansion, 1),
                    })

    # ===== 5. VOLUME BREAKOUT =====
    if volume is not None and len(volume) >= 20:
        vol_now = _safe(volume.iloc[-1])
        vol_avg = _safe(volume.iloc[-20:].mean())

        if vol_now and vol_avg and vol_avg > 0 and change_pct > 0:
            vol_ratio = vol_now / vol_avg
            if vol_ratio >= 2.0 and change_pct > 1:
                signals.append({
                    **base, "type": "volume_breakout",
                    "label": f"Volume Breakout ({vol_ratio:.1f}x avg volume, +{change_pct:.1f}% price)",
                    "strength": 2 if vol_ratio >= 3 else 1.5,
                    "volume_ratio": round(vol_ratio, 1),
                })

    # ===== 6. 52-WEEK HIGH BREAKOUT =====
    if len(high) >= 200:
        w52_high = _safe(high.max())
        if price and w52_high and w52_high > 0:
            pct_from_high = (price - w52_high) / w52_high * 100
            if pct_from_high >= -2:  # Within 2% or above
                new_high = pct_from_high >= 0
                signals.append({
                    **base, "type": "52w_high_breakout",
                    "label": f"{'NEW 52-Week High!' if new_high else f'Near 52W High ({pct_from_high:+.1f}%)'} — ₹{price:.0f} vs ₹{w52_high:.0f}",
                    "strength": 2.5 if new_high else 1.5,
                    "52w_high": round(w52_high, 2), "pct_from_high": round(pct_from_high, 2),
                })

    # ===== 7. SUPERTREND FLIP =====
    if len(close) >= 15:
        atr_period = 10
        multiplier = 3.0
        st_signal = _compute_supertrend(close, high, low, atr_period, multiplier)

        if st_signal is not None and len(st_signal) >= 3:
            # Flip from bearish to bullish in last 3 days
            for lookback in range(1, 4):
                if lookback + 1 < len(st_signal):
                    if st_signal.iloc[-lookback] == 1 and st_signal.iloc[-lookback-1] == -1:
                        signals.append({
                            **base, "type": "supertrend_flip",
                            "label": f"SuperTrend flipped BULLISH ({lookback}d ago)",
                            "strength": 2,
                        })
                        break

    # ===== 8. EMA STACK BULLISH (Perfect Alignment) =====
    if len(close) >= 200:
        ema20 = _safe(ta.trend.ema_indicator(close, window=20).iloc[-1])
        ema50 = _safe(ta.trend.ema_indicator(close, window=50).iloc[-1])
        ema200 = _safe(ta.trend.ema_indicator(close, window=200).iloc[-1])

        if price and ema20 and ema50 and ema200:
            if price > ema20 > ema50 > ema200:
                signals.append({
                    **base, "type": "ema_stack_bullish",
                    "label": f"Perfect EMA Stack: Price(₹{price:.0f}) > EMA20(₹{ema20:.0f}) > EMA50(₹{ema50:.0f}) > EMA200(₹{ema200:.0f})",
                    "strength": 2.5,
                    "ema20": round(ema20, 2), "ema50": round(ema50, 2), "ema200": round(ema200, 2),
                })

    # ===== 9. ADX STRONG BULLISH TREND =====
    if len(df) >= 28:
        adx_obj = ta.trend.ADXIndicator(high, low, close)
        adx_val = _safe(adx_obj.adx().iloc[-1])
        di_plus = _safe(adx_obj.adx_pos().iloc[-1])
        di_minus = _safe(adx_obj.adx_neg().iloc[-1])

        if adx_val and di_plus and di_minus:
            if adx_val > 25 and di_plus > di_minus:
                strength = 2 if adx_val > 40 else 1.5
                signals.append({
                    **base, "type": "adx_strong_trend",
                    "label": f"Strong Bullish Trend (ADX={adx_val:.0f}, +DI={di_plus:.0f} > -DI={di_minus:.0f})",
                    "strength": strength,
                    "adx": round(adx_val, 1), "di_plus": round(di_plus, 1), "di_minus": round(di_minus, 1),
                })

    # ===== 10. STOCHASTIC BULLISH CROSS =====
    if len(df) >= 17:
        stoch = ta.momentum.StochasticOscillator(high, low, close)
        k = stoch.stoch()
        d = stoch.stoch_signal()

        for lookback in range(1, 4):
            if lookback + 1 < len(k):
                k_now = _safe(k.iloc[-lookback])
                d_now = _safe(d.iloc[-lookback])
                k_prev = _safe(k.iloc[-lookback-1])
                d_prev = _safe(d.iloc[-lookback-1])

                if k_now and d_now and k_prev and d_prev:
                    if k_now > d_now and k_prev <= d_prev:
                        from_oversold = k_prev < 20 or d_prev < 20
                        strength = 2 if from_oversold else 1
                        zone = " from oversold zone" if from_oversold else ""
                        signals.append({
                            **base, "type": "stochastic_cross",
                            "label": f"Stochastic Bullish Cross{zone} ({lookback}d ago, %K={k_now:.0f})",
                            "strength": strength,
                            "stoch_k": round(k_now, 1), "stoch_d": round(d_now, 1),
                        })
                        break

    return signals


def _compute_supertrend(close: pd.Series, high: pd.Series, low: pd.Series,
                        period: int = 10, multiplier: float = 3.0) -> Optional[pd.Series]:
    """Compute SuperTrend indicator. Returns +1 for bullish, -1 for bearish."""
    try:
        atr = ta.volatility.AverageTrueRange(high, low, close, window=period).average_true_range()
        hl2 = (high + low) / 2

        upper_band = hl2 + (multiplier * atr)
        lower_band = hl2 - (multiplier * atr)

        supertrend = pd.Series(index=close.index, dtype=float)
        direction = pd.Series(index=close.index, dtype=float)

        supertrend.iloc[0] = upper_band.iloc[0]
        direction.iloc[0] = -1

        for i in range(1, len(close)):
            if close.iloc[i] > upper_band.iloc[i-1]:
                direction.iloc[i] = 1
            elif close.iloc[i] < lower_band.iloc[i-1]:
                direction.iloc[i] = -1
            else:
                direction.iloc[i] = direction.iloc[i-1]

        return direction

    except Exception:
        return None
