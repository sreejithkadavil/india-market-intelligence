"""PEAD (Post-Earnings Announcement Drift) API routes."""
from fastapi import APIRouter
from backend.data.processors.pead_scanner import scan_pead
from backend.utils.formatters import sanitize_for_json
from backend.utils.logger import logger

router = APIRouter()


@router.get("/scan")
def pead_scan(stock_list: str = "nifty100"):
    """
    Scan for PEAD opportunities — stocks with earnings surprises and growth.

    Args:
        stock_list: "nifty50", "nifty100", or "all"
    """
    logger.info(f"PEAD scan request: {stock_list}")
    try:
        result = scan_pead(stock_list)
        return sanitize_for_json(result)
    except Exception as e:
        logger.error(f"PEAD scan error: {e}")
        return {"error": str(e), "total_scanned": 0}


@router.get("/positive-surprises")
def positive_surprises(stock_list: str = "nifty100"):
    """Get stocks with positive earnings surprises (beat estimates)."""
    result = scan_pead(stock_list)
    return sanitize_for_json({
        "stocks": result.get("positive_surprise", []),
        "total": len(result.get("positive_surprise", [])),
    })


@router.get("/growth-leaders")
def growth_leaders(stock_list: str = "nifty100"):
    """Get stocks with strong revenue growth >15% YoY."""
    result = scan_pead(stock_list)
    return sanitize_for_json({
        "stocks": result.get("strong_revenue_growth", []),
        "total": len(result.get("strong_revenue_growth", [])),
    })


@router.get("/profit-surge")
def profit_surge(stock_list: str = "nifty100"):
    """Get stocks with net profit growth >25% YoY."""
    result = scan_pead(stock_list)
    return sanitize_for_json({
        "stocks": result.get("profit_surge", []),
        "total": len(result.get("profit_surge", [])),
    })
