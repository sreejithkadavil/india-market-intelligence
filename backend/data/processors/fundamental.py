"""Fundamental analysis processor."""
from typing import Dict, Any, Optional, List
from backend.utils.logger import logger


def analyze_fundamentals(stock_data: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze fundamental metrics for a stock.

    Args:
        stock_data: Dict from yahoo.get_stock_data()

    Returns:
        Dict with fundamental analysis results.
    """
    result = {
        "valuation": {},
        "growth": {},
        "quality": {},
        "score": 0,
        "rating": "N/A",
    }

    if not stock_data:
        return result

    pe = stock_data.get("pe_ratio")
    pb = stock_data.get("pb_ratio")
    roe = stock_data.get("roe")
    rev_growth = stock_data.get("revenue_growth")
    earn_growth = stock_data.get("earnings_growth")
    de = stock_data.get("debt_to_equity")
    div_yield = stock_data.get("dividend_yield")
    beta = stock_data.get("beta")
    eps = stock_data.get("eps")

    # Valuation
    result["valuation"]["pe_ratio"] = pe
    result["valuation"]["pb_ratio"] = pb
    result["valuation"]["eps"] = eps

    pe_score = 0
    if pe is not None:
        if pe < 15:
            pe_score = 3
        elif pe < 25:
            pe_score = 2
        elif pe < 40:
            pe_score = 1

    pb_score = 0
    if pb is not None:
        if pb < 2:
            pb_score = 2
        elif pb < 4:
            pb_score = 1

    # Growth
    result["growth"]["revenue_growth"] = rev_growth
    result["growth"]["earnings_growth"] = earn_growth

    growth_score = 0
    if rev_growth is not None:
        if rev_growth > 0.20:
            growth_score += 3
        elif rev_growth > 0.10:
            growth_score += 2
        elif rev_growth > 0:
            growth_score += 1

    if earn_growth is not None:
        if earn_growth > 0.20:
            growth_score += 2
        elif earn_growth > 0.10:
            growth_score += 1

    # Quality
    result["quality"]["roe"] = roe
    result["quality"]["debt_to_equity"] = de
    result["quality"]["dividend_yield"] = div_yield
    result["quality"]["beta"] = beta

    quality_score = 0
    if roe is not None:
        if roe > 0.20:
            quality_score += 3
        elif roe > 0.15:
            quality_score += 2
        elif roe > 0.10:
            quality_score += 1

    if de is not None:
        if de < 50:
            quality_score += 2
        elif de < 100:
            quality_score += 1

    if div_yield is not None and div_yield > 0.02:
        quality_score += 1

    # Total score out of 10
    total = pe_score + pb_score + growth_score + quality_score
    max_possible = 3 + 2 + 5 + 6  # 16
    score = round(total / max_possible * 10, 1)

    result["score"] = score
    if score >= 7:
        result["rating"] = "Strong Buy"
    elif score >= 5.5:
        result["rating"] = "Buy"
    elif score >= 4:
        result["rating"] = "Hold"
    elif score >= 2.5:
        result["rating"] = "Reduce"
    else:
        result["rating"] = "Sell"

    return result


def calculate_portfolio_metrics(
    holdings: List[Dict], market_data: Dict[str, Dict]
) -> Dict[str, Any]:
    """Calculate portfolio-level metrics.

    Args:
        holdings: List of portfolio holdings.
        market_data: Dict of stock data keyed by symbol.

    Returns:
        Dict with portfolio metrics.
    """
    total_invested = 0
    current_value = 0
    sector_values = {}
    betas = []

    enriched_holdings = []

    for h in holdings:
        symbol = h.get("symbol", "")
        qty = h.get("quantity", 0)
        avg_price = h.get("avg_price", 0)
        invested = qty * avg_price
        total_invested += invested

        stock = market_data.get(symbol, {})
        price = stock.get("price", avg_price)
        curr_val = qty * price
        current_value += curr_val

        pnl = curr_val - invested
        pnl_pct = (pnl / invested * 100) if invested > 0 else 0

        sector = stock.get("sector", "Unknown")
        sector_values[sector] = sector_values.get(sector, 0) + curr_val

        beta = stock.get("beta")
        if beta:
            betas.append((curr_val, beta))

        enriched_holdings.append({
            **h,
            "current_price": price,
            "current_value": round(curr_val, 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl_pct, 2),
            "sector": sector,
            "name": stock.get("name", symbol),
        })

    # Sector allocation
    sector_allocation = {}
    if current_value > 0:
        for sector, val in sector_values.items():
            sector_allocation[sector] = round(val / current_value * 100, 1)

    # Portfolio beta (weighted average)
    portfolio_beta = 1.0
    if betas:
        total_weighted = sum(val * b for val, b in betas)
        total_val = sum(val for val, _ in betas)
        if total_val > 0:
            portfolio_beta = round(total_weighted / total_val, 2)

    # Diversification score (1-10)
    n_sectors = len(sector_allocation)
    max_alloc = max(sector_allocation.values()) if sector_allocation else 100
    div_score = min(10, round(n_sectors * 1.5 + (100 - max_alloc) / 10, 1))

    total_pnl = current_value - total_invested
    total_pnl_pct = (total_pnl / total_invested * 100) if total_invested > 0 else 0

    return {
        "total_invested": round(total_invested, 2),
        "current_value": round(current_value, 2),
        "total_pnl": round(total_pnl, 2),
        "total_pnl_pct": round(total_pnl_pct, 2),
        "holdings": enriched_holdings,
        "sector_allocation": sector_allocation,
        "risk_metrics": {
            "portfolio_beta": portfolio_beta,
            "diversification_score": div_score,
            "num_stocks": len(holdings),
            "num_sectors": n_sectors,
            "max_single_stock_pct": round(
                max((h.get("current_value", 0) / current_value * 100) for h in enriched_holdings) if current_value > 0 and enriched_holdings else 0, 1
            ),
        },
    }
