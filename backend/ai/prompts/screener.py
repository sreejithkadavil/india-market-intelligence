"""Prompt templates for Smart Stock Screener."""


def get_screener_prompt(user_query: str, filtered_stocks: str) -> str:
    return f"""You are an expert at analyzing Indian stocks for retail investors.

USER QUERY: {user_query}

FILTERED STOCKS (met basic criteria):
{filtered_stocks}

Your task:
1. Rank these stocks from best to worst opportunity
2. For top 5 stocks, provide:
   - Score out of 10
   - Why it's attractive (2-3 lines)
   - Key risks (1-2 lines)
   - Entry price range
   - Target price (6 month)

Consider:
- Sector trends in India 2025-2026
- Global macroeconomic factors
- Technical momentum
- Valuation vs peers
- Management quality
- Recent news/events

Format each stock as:
[RANK]. STOCK_NAME (Score: X/10)
   Current: ₹X | PE: X | Growth: X%
   Why: [explanation]
   Risk: [main concerns]
   Entry: ₹X-X | Target: ₹X (6M)

Keep it concise and actionable. Use ₹ for prices."""


def get_query_parser_prompt(user_query: str) -> str:
    return f"""Parse this stock screening query into structured filters.

QUERY: "{user_query}"

Extract these filters (return JSON):
{{
    "sector": null or string (e.g., "IT", "Banking", "Pharma"),
    "market_cap": null or string ("large", "mid", "small"),
    "pe_max": null or number,
    "pe_min": null or number,
    "revenue_growth_min": null or number (as decimal, e.g., 0.20 for 20%),
    "roe_min": null or number (as decimal),
    "near_52_week_high": null or boolean,
    "volume_surge": null or boolean,
    "dividend_yield_min": null or number (as decimal),
    "keywords": [] (list of additional filter keywords)
}}

Return ONLY the JSON, no explanation."""
