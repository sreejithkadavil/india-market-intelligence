"""Quantitative Investment Engine API routes."""
from fastapi import APIRouter
from backend.data.processors.quant_engine import analyze_stock
from backend.utils.formatters import sanitize_for_json
from backend.utils.logger import logger

router = APIRouter()


@router.get("/analyze/{symbol}")
def quant_analyze(symbol: str, exchange: str = "NSE"):
    """
    Run the full quantitative investment engine for one stock: peer identification,
    normalized performance & risk, return decomposition, valuation history, technicals,
    momentum, factor exposures, regime analysis, event study, an ensemble prediction
    engine with walk-forward validation, and a weighted investment-attractiveness score.

    This is a deep, multi-source analysis — expect it to take longer than the other
    endpoints in this app (typically well under a minute, more on a cold cache).
    """
    symbol = symbol.upper().strip()
    logger.info(f"Quant engine analysis request: {symbol} ({exchange})")
    try:
        result = analyze_stock(symbol, exchange)
        return sanitize_for_json(result)
    except Exception as e:
        logger.error(f"Quant engine error for {symbol}: {e}")
        return {"error": str(e), "symbol": symbol}
