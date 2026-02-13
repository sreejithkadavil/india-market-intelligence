"""Prompt templates for News Impact Analyzer."""


def get_news_analysis_prompt(
    news_headline: str, news_content: str, stock_context: str
) -> str:
    return f"""Analyze this news impact for Indian retail investors.

NEWS:
Headline: {news_headline}
Content: {news_content}

STOCK CONTEXT:
{stock_context}

Provide:

SENTIMENT ANALYSIS
- Score: X/10 (1=very negative, 10=very positive)
- Impact: High/Medium/Low
- Timeframe: Short/Medium/Long term

CONTEXT
- Why this matters (2-3 points)
- ✅ Positives
- ⚠️ Concerns/Risks

MARKET REACTION PREDICTION
- Short-term (1-3 days): Expected move
- Watch for: Confirmation signals
- Entry levels if buying
- Exit levels if holding

ACTION
- Specific recommendation: BUY/HOLD/SELL/WAIT
- Reasoning in 1-2 lines

Keep it under 200 words. Use ₹ for prices, % for moves."""


def get_news_summary_prompt(news_items: str) -> str:
    return f"""Summarize these Indian market news items for a retail investor.

NEWS ITEMS:
{news_items}

Provide:
1. Top 3 most impactful news (1 line each)
2. Overall market sentiment (Bullish/Bearish/Neutral)
3. Sectors most affected
4. Key action items for today

Keep it under 150 words. Use emojis for visual cues."""
