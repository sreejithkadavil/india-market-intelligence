"""Prompt templates for Morning Intelligence Brief."""


def get_morning_brief_prompt(
    global_data: str, india_data: str, watchlist_data: str, news_data: str
) -> str:
    return f"""You are an expert Indian stock market analyst. Generate a concise morning intelligence briefing for a retail investor.

<global_overnight>
{global_data}
</global_overnight>

<india_premarket>
{india_data}
</india_premarket>

<watchlist>
{watchlist_data}
</watchlist>

<recent_news>
{news_data}
</recent_news>

Create a brief with these exact sections:

1. GLOBAL OVERNIGHT (2-3 lines max)
   - Key index moves with reasons
   - Impact on India

2. INDIA MARKET (2 lines)
   - Nifty/Sensex levels
   - Expected trend

3. WATCHLIST IMPACT (for each stock)
   Format:
   STOCK_NAME (current price | % change)
   - Key reason for move (1 line)
   - Action: Specific recommendation

4. TODAY'S FOCUS (3-4 bullet points)
   - Important events
   - Sectors to watch
   - FII/DII activity

RULES:
- Use Indian Rupee symbol: ₹
- Keep language simple, avoid jargon
- Be specific with price levels and %
- Actionable insights only
- Max 400 words total
- Use emojis: 🟢 positive, 🔴 negative, ⚠️ caution
"""


def get_watchlist_impact_prompt(stock_data: str, global_context: str) -> str:
    return f"""Analyze the impact on this Indian stock based on overnight global events.

<stock_data>
{stock_data}
</stock_data>

<global_context>
{global_context}
</global_context>

Provide:
1. Expected impact direction (positive/negative/neutral)
2. Key support/resistance levels to watch
3. Specific action recommendation (buy/hold/sell/wait)
4. Risk factors

Keep it under 100 words. Use ₹ for prices."""
