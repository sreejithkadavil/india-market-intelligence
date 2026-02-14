"""Technical Breakout Scanner API routes."""
from fastapi import APIRouter
from backend.data.processors.breakout_scanner import scan_all_breakouts
from backend.utils.formatters import sanitize_for_json
from backend.utils.logger import logger

router = APIRouter()


@router.get("/scan")
def scan_breakouts(stock_list: str = "nifty100"):
    """
    Scan stocks for bullish technical breakouts.

    Args:
        stock_list: "nifty50", "nifty100", or "all" (includes midcap)

    Returns breakout stocks sorted by conviction score with specific signals.
    """
    logger.info(f"Starting breakout scan: {stock_list}")
    try:
        result = scan_all_breakouts(stock_list)
        return sanitize_for_json(result)
    except Exception as e:
        logger.error(f"Breakout scan error: {e}")
        return {"error": str(e), "total_scanned": 0, "total_breakouts": 0}


@router.get("/scan/category/{category}")
def scan_by_category(category: str, stock_list: str = "nifty100"):
    """
    Get breakouts for a specific category.

    Categories: golden_cross, macd_crossover, rsi_reversal, bollinger_breakout,
    volume_breakout, 52w_high_breakout, supertrend_flip, ema_stack_bullish,
    adx_strong_trend, stochastic_cross
    """
    result = scan_all_breakouts(stock_list)
    by_category = result.get("by_category", {})

    if category not in by_category:
        return {
            "error": f"Unknown category: {category}",
            "valid_categories": list(by_category.keys()),
        }

    return sanitize_for_json({
        "category": category,
        "stocks": by_category[category],
        "total": len(by_category[category]),
    })


@router.get("/scan/summary")
def scan_summary(stock_list: str = "nifty100"):
    """Quick summary: how many stocks have breakouts in each category."""
    result = scan_all_breakouts(stock_list)
    return sanitize_for_json({
        "total_scanned": result.get("total_scanned", 0),
        "total_breakouts": result.get("total_breakouts", 0),
        "category_counts": result.get("category_counts", {}),
        "top_10": result.get("breakout_stocks", [])[:10],
    })
