"""FastAPI main application for India Market Intelligence Dashboard."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.db.models import init_db
from backend.api.routes import market_brief, screener, portfolio, news, breakouts, pead, quant_engine
from backend.utils.logger import logger
from backend.utils.config import settings

app = FastAPI(
    title="India Market Intelligence API",
    description="AI-powered stock market analysis for Indian retail investors",
    version="1.0.0",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(market_brief.router, prefix="/api/brief", tags=["Market Brief"])
app.include_router(screener.router, prefix="/api/screener", tags=["Screener"])
app.include_router(portfolio.router, prefix="/api/portfolio", tags=["Portfolio"])
app.include_router(news.router, prefix="/api/news", tags=["News"])
app.include_router(breakouts.router, prefix="/api/breakouts", tags=["Breakout Scanner"])
app.include_router(pead.router, prefix="/api/pead", tags=["PEAD Scanner"])
app.include_router(quant_engine.router, prefix="/api/quant", tags=["Quant Engine"])


@app.on_event("startup")
def startup():
    logger.info(f"Starting India Market Intelligence API (ENV={settings.ENV})")
    init_db()
    logger.info("Database initialized")


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "1.0.0"}


@app.get("/api/market-overview")
def market_overview():
    """Quick market overview - global + India indices."""
    from backend.data.sources.yahoo import get_global_markets, get_sector_performance
    from backend.utils.formatters import sanitize_for_json

    global_data = get_global_markets()
    sectors = get_sector_performance()

    return sanitize_for_json({
        "global_markets": global_data,
        "sector_performance": sectors,
    })
