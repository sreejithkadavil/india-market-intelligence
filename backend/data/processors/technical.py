"""Technical analysis processor using ta library."""
import pandas as pd
import numpy as np
import ta
from typing import Dict, Any, Optional
from backend.utils.logger import logger


def compute_all_indicators(df: pd.DataFrame) -> Dict[str, Any]:
    """Compute comprehensive technical indicators for a stock.

    Args:
        df: DataFrame with OHLCV columns (Open, High, Low, Close, Volume).

    Returns:
        Dict with all indicator values.
    """
    if df is None or df.empty or len(df) < 20:
        return {}

    indicators = {}

    try:
        close = df["Close"]
        high = df["High"]
        low = df["Low"]

        # === TREND ===
        # EMAs
        for p in [20, 50, 200]:
            if len(close) >= p:
                ema = ta.trend.EMAIndicator(close, window=p).ema_indicator()
                indicators[f"ema_{p}"] = _safe(ema.iloc[-1])

        # MACD
        if len(close) >= 35:
            macd = ta.trend.MACD(close)
            indicators["macd"] = _safe(macd.macd().iloc[-1])
            indicators["macd_signal"] = _safe(macd.macd_signal().iloc[-1])
            indicators["macd_hist"] = _safe(macd.macd_diff().iloc[-1])
            indicators["macd_crossover"] = (
                _safe(macd.macd().iloc[-1], 0) > _safe(macd.macd_signal().iloc[-1], 0)
                and _safe(macd.macd().iloc[-2], 0) <= _safe(macd.macd_signal().iloc[-2], 0)
            ) if len(macd.macd()) >= 2 else False

        # ADX
        if len(df) >= 28:
            adx = ta.trend.ADXIndicator(high, low, close)
            indicators["adx"] = _safe(adx.adx().iloc[-1])
            indicators["di_plus"] = _safe(adx.adx_pos().iloc[-1])
            indicators["di_minus"] = _safe(adx.adx_neg().iloc[-1])

        # === MOMENTUM ===
        # RSI
        if len(close) >= 15:
            rsi = ta.momentum.RSIIndicator(close).rsi()
            indicators["rsi"] = _safe(rsi.iloc[-1])
            indicators["rsi_oversold"] = _safe(rsi.iloc[-1], 50) < 30
            indicators["rsi_overbought"] = _safe(rsi.iloc[-1], 50) > 70

        # Stochastic
        if len(df) >= 17:
            stoch = ta.momentum.StochasticOscillator(high, low, close)
            indicators["stoch_k"] = _safe(stoch.stoch().iloc[-1])
            indicators["stoch_d"] = _safe(stoch.stoch_signal().iloc[-1])

        # === VOLATILITY ===
        # Bollinger Bands
        if len(close) >= 20:
            bb = ta.volatility.BollingerBands(close)
            indicators["bb_upper"] = _safe(bb.bollinger_hband().iloc[-1])
            indicators["bb_lower"] = _safe(bb.bollinger_lband().iloc[-1])
            indicators["bb_middle"] = _safe(bb.bollinger_mavg().iloc[-1])
            indicators["bb_pband"] = _safe(bb.bollinger_pband().iloc[-1])

        # ATR
        if len(df) >= 15:
            atr = ta.volatility.AverageTrueRange(high, low, close)
            indicators["atr"] = _safe(atr.average_true_range().iloc[-1])

        # === VOLUME ===
        if "Volume" in df.columns:
            vol = df["Volume"]
            # OBV
            if len(vol) >= 5:
                obv = ta.volume.OnBalanceVolumeIndicator(close, vol)
                indicators["obv"] = _safe(obv.on_balance_volume().iloc[-1])

            # Volume vs average
            if len(vol) >= 20:
                avg_vol = vol.iloc[-20:].mean()
                curr_vol = vol.iloc[-1]
                indicators["volume_ratio"] = round(float(curr_vol / avg_vol), 2) if avg_vol > 0 else None
                indicators["volume_surge"] = float(curr_vol) > 2 * float(avg_vol) if avg_vol > 0 else False

        # === KEY LEVELS ===
        indicators["52w_high"] = _safe(high.max())
        indicators["52w_low"] = _safe(low.min())
        current = _safe(close.iloc[-1])
        if current and indicators.get("52w_high"):
            indicators["pct_from_52w_high"] = round((current - indicators["52w_high"]) / indicators["52w_high"] * 100, 2)
        if current and indicators.get("52w_low"):
            indicators["pct_from_52w_low"] = round((current - indicators["52w_low"]) / indicators["52w_low"] * 100, 2)

        # === PRICE ACTION ===
        if len(close) >= 2:
            indicators["price"] = _safe(close.iloc[-1])
            prev = _safe(close.iloc[-2])
            if current and prev and prev > 0:
                indicators["change_1d"] = round((current - prev) / prev * 100, 2)
        if len(close) >= 5:
            prev5 = _safe(close.iloc[-5])
            if current and prev5 and prev5 > 0:
                indicators["change_5d"] = round((current - prev5) / prev5 * 100, 2)

        # === SIGNALS ===
        indicators["trend"] = _determine_trend(indicators)
        indicators["signal_count"] = _count_bullish_signals(indicators)

    except Exception as e:
        logger.debug(f"Indicator computation error: {e}")

    return indicators


def _safe(val, default=None):
    """Safely convert to float."""
    if val is None:
        return default
    try:
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return default
        return round(f, 2)
    except (TypeError, ValueError):
        return default


def _determine_trend(ind: Dict) -> str:
    """Determine overall trend from indicators."""
    bullish = 0
    bearish = 0

    price = ind.get("price")
    ema_20 = ind.get("ema_20")
    ema_50 = ind.get("ema_50")
    ema_200 = ind.get("ema_200")

    if price and ema_20:
        if price > ema_20:
            bullish += 1
        else:
            bearish += 1
    if price and ema_50:
        if price > ema_50:
            bullish += 1
        else:
            bearish += 1
    if price and ema_200:
        if price > ema_200:
            bullish += 2
        else:
            bearish += 2

    rsi = ind.get("rsi")
    if rsi:
        if rsi > 50:
            bullish += 1
        else:
            bearish += 1

    if ind.get("macd_crossover"):
        bullish += 2

    if bullish > bearish + 2:
        return "Strong Bullish"
    elif bullish > bearish:
        return "Bullish"
    elif bearish > bullish + 2:
        return "Strong Bearish"
    elif bearish > bullish:
        return "Bearish"
    return "Neutral"


def _count_bullish_signals(ind: Dict) -> int:
    """Count number of active bullish signals."""
    count = 0
    price = ind.get("price")

    if price and ind.get("ema_20") and price > ind["ema_20"]:
        count += 1
    if price and ind.get("ema_50") and price > ind["ema_50"]:
        count += 1
    if price and ind.get("ema_200") and price > ind["ema_200"]:
        count += 1
    if ind.get("macd_crossover"):
        count += 1
    if ind.get("rsi") and 40 < ind["rsi"] < 60:
        count += 1  # neutral RSI is healthy
    if ind.get("volume_surge"):
        count += 1
    if ind.get("adx") and ind["adx"] > 25 and ind.get("di_plus", 0) > ind.get("di_minus", 0):
        count += 1

    return count
