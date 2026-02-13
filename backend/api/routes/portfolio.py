"""Portfolio Health Analyzer API routes."""
from fastapi import APIRouter, UploadFile, File
from typing import List, Optional
import csv
import io
from datetime import date
from backend.data.sources.yahoo import get_stock_data
from backend.data.sources.nse import SECTOR_MAP
from backend.data.processors.fundamental import calculate_portfolio_metrics
from backend.ai.claude_client import claude
from backend.ai.prompts.portfolio import get_portfolio_analysis_prompt
from backend.utils.formatters import sanitize_for_json, fmt_inr
from backend.utils.logger import logger

router = APIRouter()


@router.post("/analyze")
def analyze_portfolio(holdings: List[dict]):
    """Analyze a portfolio of holdings.

    Expected holdings format:
    [{"symbol": "RELIANCE", "quantity": 10, "avg_price": 2400, "purchase_date": "2024-01-15"}, ...]
    """
    if not holdings:
        return {"error": "No holdings provided"}

    # Fetch current market data for each holding
    market_data = {}
    for h in holdings:
        sym = h.get("symbol", "")
        data = get_stock_data(sym, h.get("exchange", "NSE"), period="1y")
        if data:
            market_data[sym] = data

    # Calculate portfolio metrics
    metrics = calculate_portfolio_metrics(holdings, market_data)

    # Generate AI analysis
    holdings_text = _format_holdings(metrics.get("holdings", []))
    market_text = _format_market_context(market_data)
    ai_prompt = get_portfolio_analysis_prompt(holdings_text, market_text)
    ai_analysis = claude.analyze(ai_prompt, max_tokens=3000, cache_ttl=3600)

    return sanitize_for_json({
        **metrics,
        "ai_analysis": ai_analysis,
    })


@router.post("/upload-csv")
async def upload_portfolio_csv(file: UploadFile = File(...)):
    """Upload portfolio as CSV file.

    Expected CSV columns: symbol, quantity, avg_price, purchase_date
    """
    try:
        content = await file.read()
        decoded = content.decode("utf-8")
        reader = csv.DictReader(io.StringIO(decoded))

        holdings = []
        for row in reader:
            try:
                holdings.append({
                    "symbol": row.get("symbol", "").strip().upper(),
                    "exchange": row.get("exchange", "NSE").strip().upper(),
                    "quantity": int(row.get("quantity", 0)),
                    "avg_price": float(row.get("avg_price", 0)),
                    "purchase_date": row.get("purchase_date", str(date.today())),
                })
            except (ValueError, KeyError) as e:
                logger.warning(f"Skipping invalid row: {row} - {e}")

        if not holdings:
            return {"error": "No valid holdings found in CSV"}

        return analyze_portfolio(holdings)

    except Exception as e:
        logger.error(f"CSV upload error: {e}")
        return {"error": f"Failed to process CSV: {str(e)}"}


@router.get("/sample")
def get_sample_portfolio():
    """Return a sample portfolio for demo purposes."""
    sample = [
        {"symbol": "RELIANCE", "exchange": "NSE", "quantity": 10, "avg_price": 2400, "purchase_date": "2024-06-15"},
        {"symbol": "TCS", "exchange": "NSE", "quantity": 5, "avg_price": 3600, "purchase_date": "2024-03-20"},
        {"symbol": "HDFCBANK", "exchange": "NSE", "quantity": 20, "avg_price": 1550, "purchase_date": "2024-01-10"},
        {"symbol": "INFY", "exchange": "NSE", "quantity": 15, "avg_price": 1450, "purchase_date": "2024-07-01"},
        {"symbol": "ICICIBANK", "exchange": "NSE", "quantity": 25, "avg_price": 1000, "purchase_date": "2024-04-15"},
        {"symbol": "SUNPHARMA", "exchange": "NSE", "quantity": 12, "avg_price": 1200, "purchase_date": "2024-09-01"},
        {"symbol": "TATAMOTORS", "exchange": "NSE", "quantity": 30, "avg_price": 750, "purchase_date": "2024-02-20"},
        {"symbol": "ITC", "exchange": "NSE", "quantity": 50, "avg_price": 430, "purchase_date": "2024-05-10"},
    ]
    return {"holdings": sample, "message": "Sample portfolio - use /analyze endpoint with these holdings"}


def _format_holdings(holdings: list) -> str:
    lines = []
    for h in holdings:
        pnl_emoji = "🟢" if h.get("pnl", 0) > 0 else "🔴"
        lines.append(
            f"{h.get('symbol', '?')} ({h.get('name', '')}) - "
            f"Qty: {h.get('quantity', 0)} | Avg: {fmt_inr(h.get('avg_price'))} | "
            f"CMP: {fmt_inr(h.get('current_price'))} | "
            f"{pnl_emoji} PnL: {fmt_inr(h.get('pnl'))} ({h.get('pnl_pct', 0):.1f}%) | "
            f"Sector: {h.get('sector', 'N/A')}"
        )
    return "\n".join(lines)


def _format_market_context(market_data: dict) -> str:
    sectors = {}
    for sym, data in market_data.items():
        sector = data.get("sector", "Unknown")
        if sector not in sectors:
            sectors[sector] = []
        sectors[sector].append(f"{sym}: {data.get('change_pct', 0):.1f}%")

    lines = ["Sector Performance:"]
    for sector, stocks in sectors.items():
        lines.append(f"  {sector}: {', '.join(stocks)}")
    return "\n".join(lines)
