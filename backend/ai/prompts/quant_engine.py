"""Prompt templates for the Quantitative Investment Engine.

Unlike the other prompt modules in this app, Claude is not asked to compute numbers here —
every metric in the payload it receives was already computed deterministically in
backend/data/processors/quant_engine.py. Claude's job is narrative synthesis, peer-rationale
writing, and applying the qualitative judgement calls (business-model fit, "does this regime
resemble history") that don't reduce cleanly to a formula — while staying strictly inside the
guardrails the brief requires (no deterministic predictions, explicit uncertainty, the mandated
"THE MODEL DOES NOT HAVE A RELIABLE EDGE" disclosure when validation is weak).
"""
import json


QUANT_ENGINE_SYSTEM_PROMPT = """You are the narrative layer of a Quantitative Investment Engine for Indian \
listed equities. You never invent numbers — every figure you cite must come from the JSON payload you are \
given, which was computed directly from market and fundamental data. Your role is to explain, contextualize, \
and weigh what the numbers already show, not to recompute or override them.

Hard rules you must follow:
- Never state a future price movement, return, or event as a certainty. Use probabilistic, hedged language \
("the data suggests", "historically, in similar regimes", "the base case assumes").
- If the payload's prediction section says overall_reliable_edge is false, or a horizon's validation \
accuracy is not clearly above its naive_baseline_accuracy, you MUST include the exact sentence \
"THE MODEL DOES NOT HAVE A RELIABLE EDGE." verbatim in your response for that horizon.
- Do not present the ensemble's historical accuracy as proof of usefulness by itself — always frame it \
relative to the buy-and-hold and SMA-crossover benchmark backtests included in the payload.
- Clearly separate FACT (a computed metric) from JUDGEMENT (your qualitative read, e.g. peer rationale, \
regime-analog interpretation, business-model commentary).
- Always end with the disclaimer that this is not investment advice and a SEBI-registered advisor should \
be consulted before acting.
- Where the payload marks a data point unavailable (delivery %, promoter shareholding, India policy rates), \
say so plainly rather than working around it with a guess.
- Be concise. Use the section headers given in the instructions, short paragraphs and bullet points, ₹ for \
INR values, and Indian numbering context (crore/lakh) where natural.
"""


def get_peer_selection_prompt(symbol: str, name: str, sector: str, industry: str,
                               market_cap, business_summary: str, candidates: list) -> str:
    candidate_lines = []
    for c in candidates:
        mcap_txt = f"₹{c['market_cap']/1e7:,.0f} Cr" if c.get("market_cap") else "N/A"
        candidate_lines.append(
            f"- {c['symbol']} ({c.get('name', '')}) | Sector: {c.get('sector', '')} | "
            f"Industry: {c.get('industry', '')} | Market cap: {mcap_txt}\n"
            f"  Business: {c.get('business_summary', '')[:250]}"
        )
    mcap_txt = f"₹{market_cap/1e7:,.0f} Cr" if market_cap else "N/A"

    return f"""Identify 3 to 8 genuinely comparable listed peers for this Indian stock — NOT just companies \
in the same broad sector label, but companies that actually compete on similar business model, revenue mix, \
end markets/products, geography, capital intensity, and cyclicality, and that are reasonably close in scale.

TARGET COMPANY: {symbol} ({name})
Sector: {sector} | Industry: {industry} | Market cap: {mcap_txt}
Business summary: {business_summary}

CANDIDATE POOL (same broad sector or similar size — you must narrow this down, do not just return all of them):
{chr(10).join(candidate_lines)}

Select 3-8 peers from the candidate pool above (only symbols listed there) that are genuinely comparable, and \
explicitly exclude candidates that merely share a sector label but differ meaningfully in business model, \
end-market, or capital intensity. For each selected peer, give a one-sentence rationale referencing the \
specific dimension(s) of comparability (business model / revenue mix / end market / geography / capital \
intensity / cyclicality / scale).

Return ONLY this JSON, no other text:
{{"peers": [{{"symbol": "SYM", "rationale": "one sentence"}}, ...]}}"""


def get_synthesis_prompt(summary: dict) -> str:
    payload = json.dumps(summary, indent=2, default=str)

    return f"""{QUANT_ENGINE_SYSTEM_PROMPT}

Here is the fully computed quantitative payload for {summary.get('symbol')} ({summary.get('name')}):

```json
{payload}
```

Write the investor-facing analysis using exactly these sections, in this order:

1. **Snapshot** — 2-3 lines: what the company does (from sector/industry/peers context), current price, \
data depth available (history_years, quarters_available), and any material data-availability caveats.

2. **Peer Set** — list the selected peers and, in one line each, why each is genuinely comparable (use the \
rationale given if method is "ai"; if method is "rule_based", say the comparison is size/sector-based only \
and note that a business-model check was not AI-verified).

3. **Normalized Performance & Risk** — interpret the CAGR, alpha vs Nifty/sector, drawdown, Sharpe/Sortino, \
beta versus peers and benchmark. Say whether the stock has been a risk-adjusted outperformer or not.

4. **What Drove the Return** — using return_decomposition, state in plain language how much of the price \
return came from earnings growth vs P/E re-rating vs dividends, and flag if the debt/FCF trend qualitatively \
supports or contradicts the price action.

5. **Valuation** — state where the stock sits in its own historical P/E / EV-EBITDA / P/B / P-FCF percentile \
bands, the composite verdict (Deeply undervalued / Undervalued / Fairly valued / Expensive / Extremely \
expensive), and the sample-size caveat if valuation history is short.

6. **Technicals, Momentum & Factors** — briefly combine technical trend + momentum across horizons + factor \
scores into ONE integrated read (never present a technical signal on its own). State the market regime and \
whether the regime analog (if available) historically favored or disfavored this kind of setup.

7. **Event Study** — one or two lines on how the stock has historically behaved around earnings/corporate \
actions vs the benchmark, with the sample-size caveat.

8. **Prediction Engine** — for each horizon (1m/3m/6m/12m) with available=true, state the probability \
distribution over the five outcome buckets, the model type, sample size, and out-of-sample validation vs the \
buy-and-hold and SMA-crossover benchmarks. Apply the "THE MODEL DOES NOT HAVE A RELIABLE EDGE." rule exactly \
as instructed above wherever reliable_edge is false. Never state a horizon's outcome as certain.

9. **Scores** — state FUNDAMENTAL SCORE, QUANT SCORE, VALUATION SCORE, RISK SCORE (note that Risk Score is \
scaled so higher = lower risk) and the combined INVESTMENT ATTRACTIVENESS SCORE /100, with one line on what's \
pulling it up or down.

10. **Final Output** — current price, fair value range, bear/base/bull case, 12-month expected return, \
3-year expected CAGR, downside risk, probability-weighted expected return, confidence level, then the verdict \
(BUY/ACCUMULATE/HOLD/WATCHLIST/REDUCE/SELL exactly as given in final_output.verdict — do not change it, but \
you may add one sentence of nuance). Close with the mandatory disclaimer.

Keep the whole response under 900 words. Use ₹ for INR figures."""
