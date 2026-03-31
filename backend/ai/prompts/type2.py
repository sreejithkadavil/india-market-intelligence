"""Prompt templates for Type 2 Discovery Agent — pre-PEAD opportunity finder."""


def get_sector_tailwind_prompt(sector: str) -> str:
    """Generate a sector-level structural tailwind analysis prompt."""
    return f"""You are an expert Indian equity research analyst specialising in small/mid-cap discovery.

SECTOR: {sector}

Analyse the current structural environment for this sector in India (as of 2025-2026):
1. What regulatory or policy changes are creating sustained tailwinds?
2. What supply/demand imbalances exist that favour incumbents?
3. Which types of companies within this sector are best positioned?
4. What are the key risks that could derail the thesis?

Be concise and specific to India. Focus on structural changes, not just cyclical moves.
Return a 3-4 paragraph analysis. Use plain text, no markdown headers."""


def get_thesis_narrative_prompt(stock_data: dict, sector_context: str = "") -> str:
    """Generate investment thesis narrative for a Type 2 candidate."""
    symbol = stock_data.get("symbol", "")
    name = stock_data.get("name", symbol)
    sector = stock_data.get("sector", "")
    score = stock_data.get("thesis_score", 0)
    score_breakdown = stock_data.get("score_breakdown", {})

    # Financial highlights
    rev_growth = stock_data.get("revenue_yoy_growth")
    profit_growth = stock_data.get("profit_yoy_growth")
    ebitda_margin = stock_data.get("ebitda_margin_latest")
    margin_trend = stock_data.get("ebitda_margin_trend")
    debt_trend = stock_data.get("debt_trend_label", "")
    fcf = stock_data.get("fcf_latest")
    capex_growth = stock_data.get("capex_growth")
    institutional_pct = stock_data.get("institutional_pct")
    analyst_count = stock_data.get("analyst_count")
    pe = stock_data.get("pe_ratio")
    days_to_earnings = stock_data.get("days_to_next_earnings")
    structural_pattern = stock_data.get("structural_pattern", "")

    context_block = f"\nSECTOR CONTEXT:\n{sector_context}\n" if sector_context else ""

    financial_block = f"""
FINANCIAL SIGNALS:
- Revenue YoY Growth: {f"{rev_growth:+.1f}%" if rev_growth is not None else "N/A"}
- Net Profit YoY Growth: {f"{profit_growth:+.1f}%" if profit_growth is not None else "N/A"}
- Latest EBITDA Margin: {f"{ebitda_margin:.1f}%" if ebitda_margin is not None else "N/A"}
- EBITDA Margin Trend (4Q): {margin_trend if margin_trend else "N/A"}
- Debt Trend: {debt_trend if debt_trend else "N/A"}
- FCF (Latest Quarter): {f"₹{fcf/10000000:.0f} Cr" if fcf else "N/A"}
- Capex Growth (YoY): {f"{capex_growth:+.1f}%" if capex_growth is not None else "N/A"}
- Institutional Holding: {f"{institutional_pct:.1f}%" if institutional_pct is not None else "N/A"}
- Analyst Coverage: {analyst_count if analyst_count is not None else "Unknown"}
- P/E Ratio: {f"{pe:.1f}x" if pe is not None else "N/A"}
- Days to Next Earnings: {days_to_earnings if days_to_earnings is not None else "Unknown"}
- Detected Pattern: {structural_pattern if structural_pattern else "None detected"}

THESIS SCORE BREAKDOWN:
- Structural Clarity: {score_breakdown.get("structural_clarity", 0)}/25
- Capital Shift Evidence: {score_breakdown.get("capital_shift", 0)}/25
- Insider Action: {score_breakdown.get("insider_action", 0)}/15
- Consensus Gap: {score_breakdown.get("consensus_gap", 0)}/15
- Catalyst Visibility: {score_breakdown.get("catalyst_visibility", 0)}/20
- TOTAL: {score}/100
"""

    return f"""You are a Type 2 stock discovery analyst for Indian small/mid-cap equities.
Your job: identify pre-PEAD opportunities — stocks where structural change hasn't been priced in yet.
{context_block}
CANDIDATE: {symbol} ({name}) | Sector: {sector}
{financial_block}

TASK: Write a concise investment thesis for this candidate. Include:

1. THESIS (2-3 sentences): What is the core structural change/opportunity? Why hasn't the market priced it in yet?

2. STRUCTURAL CHANGE: Which pattern fits best?
   - Capex/Asset Reallocation (new capacity coming online)
   - Regulatory/Policy Tailwind (government mandate or incentive)
   - Supply Chain Disruption (competitor weakness, market share gain)
   - Working Capital/Debt Inflection (FCF surge, debt paydown)
   - Capital Allocation Shift (promoter buying, buyback)

3. CATALYST TIMELINE: List 3 specific catalysts with estimated timing:
   - T+X weeks/months: [specific event]

4. CONSENSUS vs REALITY: Why is the market wrong? What are analysts missing?

5. KEY RISKS: 2 most important risks that could break this thesis.

Be specific and actionable. Use ₹ for Indian prices. Focus on what's NOT in the price yet.
Keep total response under 400 words."""


def get_pattern_detection_prompt(financial_summary: str, sector: str) -> str:
    """Detect which structural change pattern applies to a batch of stocks."""
    return f"""You are an Indian equity analyst identifying Type 2 structural change patterns.

SECTOR: {sector}

FINANCIAL DATA:
{financial_summary}

For each stock, identify which ONE structural pattern best fits (or "None"):
1. Capex Cycle: Revenue acceleration + PP&E growth + debt rising for productive use
2. Regulatory Tailwind: Consistent margin improvement tied to policy change
3. Supply Chain: Revenue growth while peers are struggling; market share gain
4. FCF Inflection: Debt declining, FCF turning positive/growing rapidly
5. Capital Allocation: High promoter/insider holding + low analyst coverage + undervaluation

Return a JSON array like:
[{{"symbol": "XYZ", "pattern": "FCF Inflection", "confidence": "high|medium|low", "reason": "one sentence"}}]

Only return the JSON, no other text."""


def get_monitoring_alert_prompt(candidate: dict, new_data: dict) -> str:
    """Check if a monitored candidate has hit a thesis confirmation or break."""
    symbol = candidate.get("symbol")
    original_thesis = candidate.get("thesis_narrative", "")
    original_score = candidate.get("thesis_score", 0)

    new_earnings_surprise = new_data.get("earnings_surprise_pct")
    new_revenue_growth = new_data.get("revenue_yoy_growth")
    new_margin = new_data.get("ebitda_margin_latest")
    guidance_change = new_data.get("guidance_change", "")

    return f"""You are monitoring a Type 2 investment thesis for {symbol}.

ORIGINAL THESIS (Score: {original_score}/100):
{original_thesis}

NEW DEVELOPMENTS:
- Earnings Surprise: {f"{new_earnings_surprise:+.1f}%" if new_earnings_surprise is not None else "N/A"}
- Revenue YoY Growth: {f"{new_revenue_growth:+.1f}%" if new_revenue_growth is not None else "N/A"}
- EBITDA Margin: {f"{new_margin:.1f}%" if new_margin is not None else "N/A"}
- Guidance: {guidance_change if guidance_change else "No change reported"}

TASK: Determine the thesis status. Output JSON:
{{
  "status": "CONFIRMING|NEUTRAL|BREAKING",
  "alert_type": "THESIS_CONFIRMATION|CATALYST_LIVE|THESIS_BREAK|DISCOVERY_SIGNAL|MONITOR",
  "message": "one sentence summary for investor",
  "action": "what the investor should do now",
  "updated_score": <revised 0-100 score>
}}

Only return the JSON."""
