"""Smart Stock Screener API routes."""
import json
from fastapi import APIRouter
from backend.db.schemas import ScreenerQuery
from backend.data.sources.yahoo import get_stock_data, batch_fetch_stocks
from backend.data.sources.nse import get_nse_stock_list, get_stocks_by_sector, SECTOR_MAP
from backend.data.processors.technical import compute_all_indicators
from backend.data.processors.fundamental import analyze_fundamentals
from backend.ai.claude_client import claude
from backend.ai.prompts.screener import get_screener_prompt, get_query_parser_prompt
from backend.utils.formatters import sanitize_for_json, fmt_inr
from backend.utils.logger import logger

router = APIRouter()


@router.post("/search")
def search_stocks(query: ScreenerQuery):
    """AI-powered stock screening with natural language queries."""
    user_query = query.query

    # 1. Parse query to structured filters using Claude
    filters = _parse_query(user_query)
    logger.info(f"Parsed filters: {filters}")

    # 2. Get candidate stocks based on filters
    candidates = _get_candidates(filters)

    # 3. Fetch data and apply filters
    results = _filter_and_enrich(candidates, filters)

    # 4. Generate AI analysis
    if results:
        stock_text = _format_stocks_for_ai(results[:15])
        ai_prompt = get_screener_prompt(user_query, stock_text)
        ai_analysis = claude.analyze(ai_prompt, max_tokens=2500, cache_ttl=1800)
    else:
        ai_analysis = "No stocks matched your criteria. Try broadening your search."

    return sanitize_for_json({
        "query": user_query,
        "filters_applied": filters,
        "total_found": len(results),
        "stocks": results[:20],
        "ai_analysis": ai_analysis,
    })


@router.get("/52-week-high")
def stocks_near_52w_high():
    """Find stocks near their 52-week highs."""
    stocks = get_nse_stock_list("nifty100")
    results = []

    for s in stocks:
        data = get_stock_data(s["symbol"], "NSE", period="1y")
        if not data or not data.get("price") or not data.get("week_52_high"):
            continue

        pct_from_high = (data["price"] - data["week_52_high"]) / data["week_52_high"] * 100
        if pct_from_high >= -5:  # within 5% of 52-week high
            results.append({
                "symbol": s["symbol"],
                "name": data.get("name", s["symbol"]),
                "price": data["price"],
                "week_52_high": data["week_52_high"],
                "pct_from_high": round(pct_from_high, 2),
                "change_pct": data.get("change_pct"),
                "volume": data.get("volume"),
                "sector": data.get("sector", SECTOR_MAP.get(s["symbol"], "")),
            })

    results.sort(key=lambda x: x.get("pct_from_high", -100), reverse=True)
    return sanitize_for_json({"stocks": results, "total": len(results)})


@router.get("/top-gainers")
def top_gainers():
    """Find top gaining stocks today."""
    stocks = get_nse_stock_list("nifty100")
    results = []

    for s in stocks:
        data = get_stock_data(s["symbol"], "NSE", period="5d")
        if not data or data.get("change_pct") is None:
            continue

        if data["change_pct"] > 2:
            results.append({
                "symbol": s["symbol"],
                "name": data.get("name", s["symbol"]),
                "price": data["price"],
                "change_pct": data["change_pct"],
                "volume": data.get("volume"),
                "sector": data.get("sector", SECTOR_MAP.get(s["symbol"], "")),
            })

    results.sort(key=lambda x: x.get("change_pct", 0), reverse=True)
    return sanitize_for_json({"stocks": results[:20], "total": len(results)})


@router.get("/sector/{sector}")
def stocks_by_sector(sector: str):
    """Get stocks filtered by sector."""
    symbols = get_stocks_by_sector(sector)
    results = []

    for sym in symbols:
        data = get_stock_data(sym, "NSE", period="1mo")
        if data:
            results.append({
                "symbol": sym,
                "name": data.get("name", sym),
                "price": data.get("price"),
                "change_pct": data.get("change_pct"),
                "pe_ratio": data.get("pe_ratio"),
                "market_cap": data.get("market_cap"),
                "sector": sector,
            })

    return sanitize_for_json({"sector": sector, "stocks": results, "total": len(results)})


def _parse_query(query: str) -> dict:
    """Use Claude to parse natural language query into filters."""
    try:
        prompt = get_query_parser_prompt(query)
        response = claude.analyze(prompt, max_tokens=500, temperature=0, cache_ttl=3600)
        # Extract JSON from response
        response = response.strip()
        if response.startswith("```"):
            response = response.split("```")[1]
            if response.startswith("json"):
                response = response[4:]
        return json.loads(response)
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"Query parse failed: {e}")
        return {"keywords": query.split()}


def _get_candidates(filters: dict) -> list:
    """Get candidate stocks based on parsed filters."""
    sector = filters.get("sector")
    market_cap = filters.get("market_cap")

    if sector:
        symbols = get_stocks_by_sector(sector)
        if not symbols:
            # Fallback to full list
            stocks = get_nse_stock_list("nifty100")
            symbols = [s["symbol"] for s in stocks]
    elif market_cap == "mid":
        from backend.data.sources.nse import MIDCAP_100
        symbols = MIDCAP_100
    elif market_cap == "large":
        from backend.data.sources.nse import NIFTY_50
        symbols = NIFTY_50
    else:
        stocks = get_nse_stock_list("nifty100")
        symbols = [s["symbol"] for s in stocks]

    return symbols


def _filter_and_enrich(symbols: list, filters: dict) -> list:
    """Fetch data for candidates and apply filters."""
    results = []

    for sym in symbols[:50]:  # Limit to prevent timeout
        data = get_stock_data(sym, "NSE", period="1y")
        if not data or not data.get("price"):
            continue

        # Apply filters
        pe_max = filters.get("pe_max")
        pe_min = filters.get("pe_min")
        rev_growth_min = filters.get("revenue_growth_min")
        roe_min = filters.get("roe_min")
        div_min = filters.get("dividend_yield_min")

        pe = data.get("pe_ratio")
        if pe_max and pe and pe > pe_max:
            continue
        if pe_min and pe and pe < pe_min:
            continue
        if rev_growth_min and data.get("revenue_growth") is not None:
            if data["revenue_growth"] < rev_growth_min:
                continue
        if roe_min and data.get("roe") is not None:
            if data["roe"] < roe_min:
                continue
        if div_min and data.get("dividend_yield") is not None:
            if data["dividend_yield"] < div_min:
                continue

        # Compute fundamentals
        fund = analyze_fundamentals(data)

        results.append({
            "symbol": sym,
            "name": data.get("name", sym),
            "price": data.get("price"),
            "change_pct": data.get("change_pct"),
            "pe_ratio": data.get("pe_ratio"),
            "market_cap": data.get("market_cap"),
            "revenue_growth": data.get("revenue_growth"),
            "roe": data.get("roe"),
            "sector": data.get("sector", SECTOR_MAP.get(sym, "")),
            "fundamental_score": fund.get("score", 0),
            "rating": fund.get("rating", "N/A"),
        })

    results.sort(key=lambda x: x.get("fundamental_score", 0), reverse=True)
    return results


def _format_stocks_for_ai(stocks: list) -> str:
    lines = []
    for i, s in enumerate(stocks, 1):
        price = fmt_inr(s.get("price"))
        pe = s.get("pe_ratio", "N/A")
        growth = f"{s.get('revenue_growth', 0) * 100:.1f}%" if s.get("revenue_growth") else "N/A"
        lines.append(
            f"{i}. {s['symbol']} ({s.get('name', '')}) - {price} | PE: {pe} | "
            f"Growth: {growth} | Score: {s.get('fundamental_score', 'N/A')}/10 | "
            f"Sector: {s.get('sector', 'N/A')}"
        )
    return "\n".join(lines)
