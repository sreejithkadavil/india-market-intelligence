"""News feed parsers for Indian financial news."""
import feedparser
import requests
from bs4 import BeautifulSoup
from typing import List, Dict
from datetime import datetime
from backend.utils.logger import logger
from backend.data.cache.memory_cache import cache

# RSS Feed URLs
FEEDS = {
    "ET Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "ET Stocks": "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
    "Moneycontrol": "https://www.moneycontrol.com/rss/latestnews.xml",
    "LiveMint": "https://www.livemint.com/rss/markets",
}


def fetch_market_news(limit: int = 20) -> List[Dict]:
    """Fetch latest market news from RSS feeds."""
    cached = cache.get("market_news")
    if cached:
        return cached[:limit]

    all_news = []
    for source, url in FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:10]:
                published = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    try:
                        published = datetime(*entry.published_parsed[:6]).isoformat()
                    except Exception:
                        pass

                all_news.append({
                    "headline": entry.get("title", ""),
                    "summary": entry.get("summary", "")[:300] if entry.get("summary") else "",
                    "source": source,
                    "url": entry.get("link", ""),
                    "published_at": published,
                })
        except Exception as e:
            logger.debug(f"Feed parse failed for {source}: {e}")

    # Sort by published date, most recent first
    all_news.sort(key=lambda x: x.get("published_at") or "", reverse=True)
    cache.set("market_news", all_news, ttl=600)
    return all_news[:limit]


def fetch_stock_news(symbol: str, limit: int = 10) -> List[Dict]:
    """Fetch news specifically related to a stock symbol."""
    cache_key = f"stock_news:{symbol}"
    cached = cache.get(cache_key)
    if cached:
        return cached[:limit]

    # Search through general market news for mentions
    all_news = fetch_market_news(limit=50)
    stock_news = []

    for news in all_news:
        text = (news.get("headline", "") + " " + news.get("summary", "")).lower()
        if symbol.lower() in text:
            stock_news.append(news)

    cache.set(cache_key, stock_news, ttl=600)
    return stock_news[:limit]


def fetch_nse_announcements() -> List[Dict]:
    """Fetch corporate announcements from NSE (via scraping)."""
    cached = cache.get("nse_announcements")
    if cached:
        return cached

    announcements = []
    try:
        resp = requests.get(
            "https://www.nseindia.com/api/corporate-announcements?index=equities",
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json",
            },
            timeout=10,
        )
        if resp.status_code == 200:
            data = resp.json()
            for item in data[:20]:
                announcements.append({
                    "symbol": item.get("symbol", ""),
                    "headline": item.get("desc", ""),
                    "source": "NSE",
                    "published_at": item.get("an_dt", ""),
                })
    except Exception as e:
        logger.debug(f"NSE announcements fetch failed: {e}")

    cache.set("nse_announcements", announcements, ttl=600)
    return announcements
