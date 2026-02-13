"""News Impact Analyzer API routes."""
from fastapi import APIRouter
from backend.data.sources.news_feeds import fetch_market_news, fetch_stock_news
from backend.data.sources.yahoo import get_stock_data, get_stock_news as get_yf_news
from backend.ai.claude_client import claude
from backend.ai.prompts.news import get_news_analysis_prompt, get_news_summary_prompt
from backend.utils.formatters import sanitize_for_json, fmt_inr
from backend.utils.logger import logger

router = APIRouter()


@router.get("/market")
def get_market_news(limit: int = 15):
    """Get latest market news with AI summary."""
    news = fetch_market_news(limit=limit)

    # Generate AI summary
    news_text = "\n".join([f"- {n['headline']} ({n['source']})" for n in news[:10]])
    ai_summary = claude.analyze(
        get_news_summary_prompt(news_text),
        max_tokens=1000,
        cache_ttl=1800,
    )

    return sanitize_for_json({
        "news": news,
        "ai_summary": ai_summary,
        "total": len(news),
    })


@router.get("/stock/{symbol}")
def get_stock_news_analysis(symbol: str, exchange: str = "NSE"):
    """Get news and impact analysis for a specific stock."""
    # Fetch news from multiple sources
    rss_news = fetch_stock_news(symbol, limit=5)
    yf_news = get_yf_news(symbol, exchange)
    all_news = rss_news + yf_news

    # Deduplicate by headline
    seen = set()
    unique_news = []
    for n in all_news:
        headline = n.get("headline", "").lower()[:50]
        if headline not in seen:
            seen.add(headline)
            unique_news.append(n)

    # Fetch stock context
    stock_data = get_stock_data(symbol, exchange, period="1mo")
    stock_context = ""
    if stock_data:
        stock_context = (
            f"Symbol: {symbol}\n"
            f"Name: {stock_data.get('name', symbol)}\n"
            f"Price: {fmt_inr(stock_data.get('price'))}\n"
            f"Change: {stock_data.get('change_pct', 0):.2f}%\n"
            f"Sector: {stock_data.get('sector', 'N/A')}\n"
            f"PE: {stock_data.get('pe_ratio', 'N/A')}\n"
            f"52W High: {fmt_inr(stock_data.get('week_52_high'))}\n"
            f"52W Low: {fmt_inr(stock_data.get('week_52_low'))}\n"
        )

    # Analyze top news item with Claude
    ai_analysis = ""
    if unique_news:
        top_news = unique_news[0]
        ai_analysis = claude.analyze(
            get_news_analysis_prompt(
                top_news.get("headline", ""),
                top_news.get("summary", top_news.get("headline", "")),
                stock_context,
            ),
            max_tokens=1500,
            cache_ttl=1800,
        )

    return sanitize_for_json({
        "symbol": symbol,
        "news": unique_news[:10],
        "ai_analysis": ai_analysis,
        "stock_data": {
            "price": stock_data.get("price") if stock_data else None,
            "change_pct": stock_data.get("change_pct") if stock_data else None,
            "sector": stock_data.get("sector") if stock_data else None,
        },
    })


@router.post("/analyze-headline")
def analyze_headline(data: dict):
    """Analyze a specific news headline for impact.

    Body: {"headline": "...", "symbol": "RELIANCE", "content": "optional..."}
    """
    headline = data.get("headline", "")
    symbol = data.get("symbol", "")
    content = data.get("content", headline)

    if not headline:
        return {"error": "headline is required"}

    stock_context = ""
    if symbol:
        stock_data = get_stock_data(symbol, "NSE", period="1mo")
        if stock_data:
            stock_context = (
                f"Symbol: {symbol}, Price: {fmt_inr(stock_data.get('price'))}, "
                f"Change: {stock_data.get('change_pct', 0):.2f}%, "
                f"Sector: {stock_data.get('sector', 'N/A')}"
            )

    ai_analysis = claude.analyze(
        get_news_analysis_prompt(headline, content, stock_context),
        max_tokens=1500,
        cache_ttl=1800,
    )

    return {"headline": headline, "symbol": symbol, "ai_analysis": ai_analysis}
