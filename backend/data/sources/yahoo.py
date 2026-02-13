"""Yahoo Finance data client for Indian and global markets."""
import yfinance as yf
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from backend.utils.logger import logger
from backend.data.cache.memory_cache import cache


# Global indices to track
GLOBAL_INDICES = {
    "^GSPC": "S&P 500",
    "^IXIC": "Nasdaq",
    "^DJI": "Dow Jones",
    "^FTSE": "FTSE 100",
    "^N225": "Nikkei 225",
    "^HSI": "Hang Seng",
    "^BSESN": "Sensex",
    "^NSEI": "Nifty 50",
    "^NSEBANK": "Bank Nifty",
}

# Indian sector indices
SECTOR_INDICES = {
    "^CNXIT": "Nifty IT",
    "^CNXPHARMA": "Nifty Pharma",
    "^CNXAUTO": "Nifty Auto",
    "^CNXFIN": "Nifty Financial",
    "^CNXENERGY": "Nifty Energy",
    "^CNXMETAL": "Nifty Metal",
    "^CNXFMCG": "Nifty FMCG",
    "^CNXREALTY": "Nifty Realty",
}


def _safe_float(val) -> Optional[float]:
    """Safely convert to float, handling NaN/Inf."""
    if val is None:
        return None
    try:
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return None
        return round(f, 2)
    except (TypeError, ValueError):
        return None


def get_stock_data(symbol: str, exchange: str = "NSE", period: str = "1y") -> Optional[Dict[str, Any]]:
    """Get comprehensive stock data including price, fundamentals, and history."""
    cache_key = f"stock:{exchange}:{symbol}:{period}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    yf_symbol = f"{symbol}.NS" if exchange == "NSE" else f"{symbol}.BO"

    try:
        ticker = yf.Ticker(yf_symbol)
        info = ticker.info or {}
        hist = ticker.history(period=period)

        if hist.empty:
            return None

        current_price = _safe_float(info.get("regularMarketPrice") or info.get("currentPrice") or hist["Close"].iloc[-1])
        prev_close = _safe_float(info.get("regularMarketPreviousClose") or (hist["Close"].iloc[-2] if len(hist) >= 2 else None))

        change_pct = None
        if current_price and prev_close and prev_close > 0:
            change_pct = round((current_price - prev_close) / prev_close * 100, 2)

        data = {
            "symbol": symbol,
            "exchange": exchange,
            "name": info.get("shortName") or info.get("longName") or symbol,
            "sector": info.get("sector", ""),
            "industry": info.get("industry", ""),
            "price": current_price,
            "prev_close": prev_close,
            "change_pct": change_pct,
            "volume": _safe_float(info.get("regularMarketVolume") or info.get("volume")),
            "market_cap": _safe_float(info.get("marketCap")),
            "pe_ratio": _safe_float(info.get("trailingPE")),
            "pb_ratio": _safe_float(info.get("priceToBook")),
            "dividend_yield": _safe_float(info.get("dividendYield")),
            "roe": _safe_float(info.get("returnOnEquity")),
            "debt_to_equity": _safe_float(info.get("debtToEquity")),
            "revenue_growth": _safe_float(info.get("revenueGrowth")),
            "earnings_growth": _safe_float(info.get("earningsGrowth")),
            "week_52_high": _safe_float(info.get("fiftyTwoWeekHigh")),
            "week_52_low": _safe_float(info.get("fiftyTwoWeekLow")),
            "avg_volume": _safe_float(info.get("averageVolume")),
            "beta": _safe_float(info.get("beta")),
            "eps": _safe_float(info.get("trailingEps")),
            "book_value": _safe_float(info.get("bookValue")),
            "history": hist,
        }

        cache.set(cache_key, data, ttl=300)
        return data

    except Exception as e:
        logger.warning(f"Failed to fetch {yf_symbol}: {e}")
        return None


def get_global_markets() -> Dict[str, Dict]:
    """Get current global market data."""
    cached = cache.get("global_markets")
    if cached:
        return cached

    results = {}
    for symbol, name in GLOBAL_INDICES.items():
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="2d")
            if not hist.empty and len(hist) >= 2:
                current = float(hist["Close"].iloc[-1])
                prev = float(hist["Close"].iloc[-2])
                change = round((current - prev) / prev * 100, 2)
                results[name] = {
                    "symbol": symbol,
                    "price": round(current, 2),
                    "change_pct": change,
                    "direction": "up" if change > 0 else "down",
                }
        except Exception as e:
            logger.debug(f"Failed to fetch {symbol}: {e}")

    cache.set("global_markets", results, ttl=300)
    return results


def get_sector_performance() -> Dict[str, Dict]:
    """Get Indian sector index performance."""
    cached = cache.get("sector_performance")
    if cached:
        return cached

    results = {}
    for symbol, name in SECTOR_INDICES.items():
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="5d")
            if not hist.empty and len(hist) >= 2:
                current = float(hist["Close"].iloc[-1])
                prev_1d = float(hist["Close"].iloc[-2])
                prev_5d = float(hist["Close"].iloc[0]) if len(hist) >= 5 else prev_1d
                results[name] = {
                    "symbol": symbol,
                    "price": round(current, 2),
                    "change_1d": round((current - prev_1d) / prev_1d * 100, 2),
                    "change_5d": round((current - prev_5d) / prev_5d * 100, 2),
                }
        except Exception as e:
            logger.debug(f"Sector fetch failed {symbol}: {e}")

    cache.set("sector_performance", results, ttl=300)
    return results


def batch_fetch_stocks(symbols: List[str], exchange: str = "NSE", period: str = "1y") -> Dict[str, pd.DataFrame]:
    """Batch fetch historical data for multiple stocks."""
    suffix = ".NS" if exchange == "NSE" else ".BO"
    yf_symbols = [f"{s}{suffix}" for s in symbols]

    results = {}
    batch_size = 20

    for i in range(0, len(yf_symbols), batch_size):
        batch = yf_symbols[i:i + batch_size]
        try:
            data = yf.download(batch, period=period, group_by="ticker", threads=True, progress=False)
            if data.empty:
                continue

            if len(batch) == 1:
                sym = symbols[i]
                if not data.empty and len(data) > 10:
                    results[sym] = data
            else:
                for j, yf_sym in enumerate(batch):
                    orig_sym = symbols[i + j]
                    try:
                        if yf_sym in data.columns.get_level_values(0):
                            ticker_data = data[yf_sym].dropna(how="all")
                            if len(ticker_data) > 10:
                                results[orig_sym] = ticker_data
                    except Exception:
                        pass
        except Exception as e:
            logger.warning(f"Batch download failed: {e}")

        import time
        if i + batch_size < len(yf_symbols):
            time.sleep(0.5)

    return results


def get_stock_news(symbol: str, exchange: str = "NSE") -> List[Dict]:
    """Get recent news for a stock from Yahoo Finance."""
    yf_symbol = f"{symbol}.NS" if exchange == "NSE" else f"{symbol}.BO"
    try:
        ticker = yf.Ticker(yf_symbol)
        news = ticker.news or []
        return [
            {
                "headline": n.get("title", ""),
                "source": n.get("publisher", ""),
                "url": n.get("link", ""),
                "published_at": datetime.fromtimestamp(n.get("providerPublishTime", 0)).isoformat() if n.get("providerPublishTime") else None,
            }
            for n in news[:10]
        ]
    except Exception as e:
        logger.debug(f"News fetch failed for {symbol}: {e}")
        return []
