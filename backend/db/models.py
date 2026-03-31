"""SQLAlchemy database models for India Market Intelligence."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Text, Date,
    ForeignKey, UniqueConstraint, Index, create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from backend.utils.config import settings

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    name = Column(String(255), default="")
    subscription_tier = Column(String(50), default="free")
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login = Column(DateTime)

    watchlist = relationship("Watchlist", back_populates="user", cascade="all,delete")
    portfolio = relationship("Portfolio", back_populates="user", cascade="all,delete")


class Watchlist(Base):
    __tablename__ = "watchlist"
    __table_args__ = (UniqueConstraint("user_id", "symbol", "exchange"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    symbol = Column(String(20), nullable=False)
    exchange = Column(String(10), nullable=False)
    added_at = Column(DateTime, default=datetime.utcnow)
    alerts_enabled = Column(Boolean, default=True)

    user = relationship("User", back_populates="watchlist")


class Portfolio(Base):
    __tablename__ = "portfolio"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    symbol = Column(String(20), nullable=False)
    exchange = Column(String(10), nullable=False, default="NSE")
    quantity = Column(Integer, nullable=False)
    avg_price = Column(Float, nullable=False)
    purchase_date = Column(Date, nullable=False)
    current_value = Column(Float)
    last_updated = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="portfolio")


class StockPrice(Base):
    __tablename__ = "stock_prices"
    __table_args__ = (
        Index("idx_stock_prices_lookup", "symbol", "exchange", "timestamp"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(20), nullable=False)
    exchange = Column(String(10), nullable=False)
    timestamp = Column(DateTime, nullable=False)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    volume = Column(Float)


class News(Base):
    __tablename__ = "news"
    __table_args__ = (Index("idx_news_symbol", "symbol", "published_at"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(20))
    headline = Column(Text, nullable=False)
    content = Column(Text)
    source = Column(String(100))
    url = Column(Text)
    published_at = Column(DateTime)
    sentiment_score = Column(Float)
    impact_level = Column(String(20))
    claude_analysis = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class Earnings(Base):
    __tablename__ = "earnings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(20), nullable=False)
    quarter = Column(String(10))
    fiscal_year = Column(Integer)
    announcement_date = Column(Date)
    revenue_estimate = Column(Float)
    revenue_actual = Column(Float)
    profit_estimate = Column(Float)
    profit_actual = Column(Float)
    claude_analysis = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class AICache(Base):
    __tablename__ = "ai_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cache_key = Column(String(255), unique=True, nullable=False)
    prompt_hash = Column(String(64), nullable=False)
    response = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)


# Database engine and session factory
class Type2Watchlist(Base):
    """Tracks Type 2 discovery candidates added to user watchlist."""
    __tablename__ = "type2_watchlist"
    __table_args__ = (UniqueConstraint("symbol"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(20), nullable=False)
    name = Column(String(255), default="")
    sector = Column(String(100), default="")
    thesis_score = Column(Integer, default=0)
    structural_pattern = Column(String(100), default="")
    thesis_narrative = Column(Text)
    status = Column(String(20), default="WATCH")   # WATCH | LIVE | INVALIDATED
    alert_type = Column(String(50), default="")
    catalyst_label = Column(String(100), default="")
    added_at = Column(DateTime, default=datetime.utcnow)
    last_updated = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    notes = Column(Text, default="")


def get_engine():
    """Create database engine based on settings."""
    url = settings.DATABASE_URL
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_size=10, max_overflow=20)


engine = get_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    """Create all tables."""
    Base.metadata.create_all(bind=engine)


def get_db():
    """Dependency for FastAPI - yields a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
