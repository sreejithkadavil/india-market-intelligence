"""Morning Intelligence Brief API routes."""
from fastapi import APIRouter
from backend.data.sources.yahoo import get_global_markets, get_stock_data, get_sector_performance
from backend.data.sources.news_feeds import fetch_market_news
from backend.ai.claude_client import claude
from backend.ai.prompts.market_brief import get_morning_brief_prompt
from backend.utils.formatters import sanitize_for_json, fmt_inr, fmt_pct
from backend.utils.logger import logger

router = APIRouter()

# Default watchlist for demo
DEFAULT_WATCHLIST = [
    ("RELIANCE", "NSE"), ("TCS", "NSE"), ("HDFCBANK", "NSE"),
    ("INFY", "NSE"), ("ICICIBANK", "NSE"), ("SBIN", "NSE"),
    ("TATAMOTORS", "NSE"), ("ITC", "NSE"),
]


@router.get("/morning")
def get_morning_brief(symbols: str = ""):
    """Generate morning intelligence briefing.

    Args:
        symbols: Comma-separated stock symbols (e.g., "RELIANCE,TCS,INFY")
    """
    # Parse watchlist
    if symbols:
        watchlist = [(s.strip().upper(), "NSE") for s in symbols.split(",") if s.strip()]
    else:
        watchlist = DEFAULT_WATCHLIST

    # 1. Fetch global markets
    global_markets = get_global_markets()
    global_text = _format_global(global_markets)

    # 2. Fetch India market data
    india_data = {}
    for name in ["Nifty 50", "Sensex", "Bank Nifty"]:
        if name in global_markets:
            india_data[name] = global_markets[name]
    india_text = _format_india(india_data)

    # 3. Fetch watchlist stock data
    watchlist_data = []
    for sym, exch in watchlist:
        data = get_stock_data(sym, exch, period="5d")
        if data:
            watchlist_data.append({
                "symbol": sym,
                "name": data.get("name", sym),
                "price": data.get("price"),
                "change_pct": data.get("change_pct"),
                "sector": data.get("sector", ""),
            })
    watchlist_text = _format_watchlist(watchlist_data)

    # 4. Fetch latest news
    news = fetch_market_news(limit=10)
    news_text = "\n".join([f"- {n['headline']} ({n['source']})" for n in news[:8]])

    # 5. Generate AI brief
    prompt = get_morning_brief_prompt(global_text, india_text, watchlist_text, news_text)
    ai_brief = claude.analyze(prompt, max_tokens=2000, cache_ttl=1800)

    # 6. Get sector performance
    sectors = get_sector_performance()

    return sanitize_for_json({
        "timestamp": _now_ist(),
        "global_markets": global_markets,
        "india_market": india_data,
        "watchlist_impact": watchlist_data,
        "sectors": sectors,
        "news": news[:5],
        "ai_brief": ai_brief,
    })


@router.get("/watchlist-impact")
def get_watchlist_impact(symbol: str, exchange: str = "NSE"):
    """Get impact analysis for a single watchlist stock."""
    data = get_stock_data(symbol, exchange, period="1mo")
    if not data:
        return {"error": f"No data found for {symbol}"}

    global_markets = get_global_markets()
    return sanitize_for_json({
        "symbol": symbol,
        "name": data.get("name", symbol),
        "price": data.get("price"),
        "change_pct": data.get("change_pct"),
        "sector": data.get("sector"),
        "pe_ratio": data.get("pe_ratio"),
        "market_cap": data.get("market_cap"),
        "week_52_high": data.get("week_52_high"),
        "week_52_low": data.get("week_52_low"),
    })


def _format_global(data: dict) -> str:
    lines = []
    for name, d in data.items():
        if name not in ["Nifty 50", "Sensex", "Bank Nifty"]:
            direction = "🟢" if d.get("change_pct", 0) > 0 else "🔴"
            lines.append(f"{direction} {name}: {fmt_pct(d.get('change_pct'))}")
    return "\n".join(lines) or "No global data available"


def _format_india(data: dict) -> str:
    lines = []
    for name, d in data.items():
        direction = "🟢" if d.get("change_pct", 0) > 0 else "🔴"
        lines.append(f"{direction} {name}: {d.get('price')} ({fmt_pct(d.get('change_pct'))})")
    return "\n".join(lines) or "India market data not available"


def _format_watchlist(stocks: list) -> str:
    lines = []
    for s in stocks:
        price = fmt_inr(s.get("price"))
        change = fmt_pct(s.get("change_pct"))
        lines.append(f"{s['symbol']} ({s.get('name', '')}) - {price} | {change}")
    return "\n".join(lines) or "No watchlist stocks"


def _now_ist() -> str:
    from datetime import datetime, timezone, timedelta
    ist = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(ist).isoformat()
