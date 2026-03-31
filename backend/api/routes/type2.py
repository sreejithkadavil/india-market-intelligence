"""Type 2 Discovery Agent API routes — pre-PEAD opportunity finder."""
from fastapi import APIRouter, Query
from backend.data.processors.type2_scanner import scan_type2, analyze_single
from backend.utils.formatters import sanitize_for_json
from backend.utils.logger import logger

router = APIRouter()


@router.get("/scan")
def type2_scan(
    sector: str = Query(default="midcap", description="Sector name, 'all', 'midcap', 'smallcap', 'nifty50', 'nifty100'"),
    symbols: str = Query(default=None, description="Optional comma-separated NSE symbols override"),
    max_candidates: int = Query(default=25, ge=5, le=50),
    ai_narratives: bool = Query(default=True, description="Generate Claude thesis narratives for top picks"),
):
    """
    Scan for Type 2 pre-PEAD discovery opportunities.

    Returns candidates ranked by Thesis Strength Score (0–100) with:
    - Score breakdown across 5 dimensions
    - Structural change pattern detection
    - AI-generated thesis narrative (top picks)
    - Catalyst timeline
    - Risk/reward framework
    """
    logger.info(f"Type2 scan: sector={sector} symbols={symbols} max={max_candidates}")
    try:
        result = scan_type2(
            sector=sector,
            custom_symbols=symbols,
            max_candidates=max_candidates,
            ai_narratives=ai_narratives,
        )
        return sanitize_for_json(result)
    except Exception as e:
        logger.error(f"Type2 scan error: {e}")
        return {"error": str(e), "candidates": [], "total_scanned": 0}


@router.get("/candidate/{symbol}")
def type2_candidate(
    symbol: str,
    ai_narrative: bool = Query(default=True),
):
    """
    Deep-dive Type 2 analysis for a single stock.
    Returns full scoring breakdown, thesis narrative, and catalyst timeline.
    """
    logger.info(f"Type2 single candidate: {symbol}")
    try:
        result = analyze_single(symbol.upper(), ai_narrative=ai_narrative)
        return sanitize_for_json(result)
    except Exception as e:
        logger.error(f"Type2 candidate error {symbol}: {e}")
        return {"error": str(e), "symbol": symbol}


@router.get("/sectors")
def list_sectors():
    """List all available sectors with stock counts for Type 2 scanning."""
    from backend.data.sources.nse import SECTOR_MAP
    from collections import Counter

    counts = Counter(SECTOR_MAP.values())
    sectors = [
        {"sector": sec, "stock_count": cnt}
        for sec, cnt in sorted(counts.items(), key=lambda x: -x[1])
    ]
    return {
        "sectors": sectors,
        "presets": ["midcap", "smallcap", "nifty50", "nifty100", "all"],
    }


@router.get("/score-guide")
def score_guide():
    """Return the scoring framework explanation."""
    return {
        "framework": {
            "total": 100,
            "components": {
                "structural_clarity": {
                    "max": 25,
                    "description": "Revenue consistency, margin expansion, capex signals",
                    "signals": [
                        "Revenue YoY > 25%: +8 pts",
                        "EBITDA margin expanding: +7 pts",
                        "Capex growth > 20% YoY: +5 pts",
                        "Revenue acceleration (trend improving): +5 pts",
                    ],
                },
                "capital_shift": {
                    "max": 25,
                    "description": "Debt reduction, FCF improvement, institutional flows",
                    "signals": [
                        "Long-term debt declining > 15% YoY: +8 pts",
                        "Positive FCF: +6 pts",
                        "FCF growing > 30%: +8 pts",
                        "Institutional holding >= 30%: +3 pts",
                    ],
                },
                "insider_action": {
                    "max": 15,
                    "description": "Promoter / insider holding and buying signals",
                    "signals": [
                        "Insider (promoter) holding >= 60%: +10 pts",
                        "Holding 50–60%: +7 pts",
                        "Low institutional + high promoter (undiscovered): +5 pts",
                    ],
                },
                "consensus_gap": {
                    "max": 15,
                    "description": "Low analyst coverage, PE discount to sector peers",
                    "signals": [
                        "Analyst count <= 3: +15 pts",
                        "Analyst count 4–7: +10 pts",
                        "PE discount >= 30% to sector median: +5 pts",
                    ],
                },
                "catalyst_visibility": {
                    "max": 20,
                    "description": "Upcoming earnings, guidance events, capex milestones",
                    "signals": [
                        "Earnings within 14 days: +20 pts",
                        "Earnings within 30 days: +16 pts",
                        "Earnings within 60 days: +12 pts",
                        "FCF inflection signal: +3 pts",
                    ],
                },
            },
            "conviction_levels": {
                "high": "Score >= 65 — Strong thesis, multiple signals aligned",
                "medium": "Score 40–64 — Developing thesis, 2–3 signals present",
                "low": "Score < 40 — Early-stage, limited signal confirmation",
            },
        }
    }
