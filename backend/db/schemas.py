"""Pydantic schemas for API request/response validation."""
from pydantic import BaseModel, EmailStr
from typing import List, Optional, Dict, Any
from datetime import datetime, date


# --- Auth ---
class UserCreate(BaseModel):
    email: str
    password: str
    name: str = ""


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    name: str
    subscription_tier: str

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# --- Watchlist ---
class WatchlistAdd(BaseModel):
    symbol: str
    exchange: str = "NSE"


class WatchlistItem(BaseModel):
    id: int
    symbol: str
    exchange: str
    added_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# --- Portfolio ---
class PortfolioAdd(BaseModel):
    symbol: str
    exchange: str = "NSE"
    quantity: int
    avg_price: float
    purchase_date: date


class PortfolioHolding(BaseModel):
    id: int
    symbol: str
    exchange: str
    quantity: int
    avg_price: float
    purchase_date: date
    current_value: Optional[float] = None

    class Config:
        from_attributes = True


class PortfolioAnalysis(BaseModel):
    total_invested: float
    current_value: float
    total_pnl: float
    total_pnl_pct: float
    holdings: List[Dict[str, Any]]
    sector_allocation: Dict[str, float]
    risk_metrics: Dict[str, Any]
    recommendations: List[str]
    tax_suggestions: List[str]
    ai_analysis: str = ""


# --- Market Brief ---
class MarketBrief(BaseModel):
    timestamp: str
    global_markets: Dict[str, Any]
    india_market: Dict[str, Any]
    watchlist_impact: List[Dict[str, Any]]
    focus_points: List[str]
    ai_brief: str = ""


# --- Screener ---
class ScreenerQuery(BaseModel):
    query: str
    exchange: str = "NSE"


class ScreenerResult(BaseModel):
    stocks: List[Dict[str, Any]]
    ai_analysis: str = ""
    query: str
    total_found: int


# --- News ---
class NewsItem(BaseModel):
    headline: str
    source: str
    url: Optional[str] = None
    published_at: Optional[str] = None
    sentiment_score: Optional[float] = None
    impact_level: Optional[str] = None
    ai_analysis: Optional[str] = None
    symbol: Optional[str] = None


class NewsAnalysis(BaseModel):
    news: List[NewsItem]
    overall_sentiment: str
    ai_summary: str = ""


# --- Generic ---
class StatusResponse(BaseModel):
    status: str
    message: str = ""
    data: Optional[Dict[str, Any]] = None
