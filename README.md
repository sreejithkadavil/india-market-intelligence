# 🇮🇳 India Market Intelligence Dashboard

AI-powered stock market analysis platform for Indian retail investors. Built with **FastAPI**, **Streamlit**, **Claude AI**, and real-time market data.

---

## ✨ Features

### 📊 Morning Intelligence Brief
- Global market overview (S&P 500, Nasdaq, FTSE, Nikkei, Hang Seng)
- India market data (Nifty 50, Sensex, Bank Nifty)
- Personalized watchlist impact analysis
- Sector performance tracking
- AI-generated morning briefing with actionable insights

### 🔍 Smart Stock Screener
- **Natural language search** - Ask "Show me undervalued IT stocks with PE below 25"
- **52-Week High Scanner** - Stocks near breakout levels
- **Top Gainers** - Biggest movers of the day
- **Sector-wise filtering** - Browse stocks by sector
- AI-ranked results with fundamental scoring

### 💼 Portfolio Health Analyzer
- Manual entry, CSV upload, or sample portfolio
- Real-time P&L calculations with current market prices
- Sector allocation pie chart
- Diversification scoring and risk metrics
- AI-powered portfolio review with SEBI-context recommendations

### 📰 News Impact Analyzer
- Live news from ET Markets, Moneycontrol, LiveMint RSS feeds
- Stock-specific news with AI impact analysis
- Headline analyzer - paste any headline for instant AI analysis
- Market sentiment tracking

### 📈 Technical Analysis
- Interactive candlestick charts with Plotly
- EMA 20/50/200, Bollinger Bands, MACD, RSI
- Stochastic Oscillator, ADX, ATR, OBV
- Signal detection (oversold/overbought, crossovers, volume surges)

### 🧮 Quantitative Investment Engine
Full-stack quant research pipeline for a single stock:
- Longest available price/fundamental history, corporate-action aware (splits, dividends)
- Automatic peer identification (business-model fit, not just same-sector) with AI-written rationale
- Normalized performance & risk (CAGR, alpha vs Nifty/sector, drawdown, Sharpe/Sortino, beta)
- Fundamental-vs-price return decomposition (earnings growth vs P/E re-rating vs dividends)
- Valuation history & percentile bands (P/E, EV/EBITDA, P/B, Price/FCF) with an undervalued→expensive verdict
- Technicals combined with fundamentals & regime (never read in isolation)
- Multi-horizon momentum (1/3/6/12/24m) vs Nifty 500, sector index, and peer basket
- Factor exposures (momentum, value, quality, growth, size, volatility, profitability, leverage)
- Market regime detection (Nifty trend, India VIX, INR, crude) with historical analogs
- Event study around earnings and corporate actions vs benchmark
- Ensemble prediction engine (Logistic Regression + Gradient Boosting) with walk-forward validation,
  benchmarked against buy-and-hold and SMA crossover — explicitly states when it has no reliable edge
- Weighted FUNDAMENTAL / QUANT / VALUATION / RISK scores and a combined Investment Attractiveness Score,
  with a final fair-value range, bear/base/bull case, and BUY→SELL verdict

---

## 🚀 Quick Start (Local)

### Prerequisites
- Python 3.10+
- pip

### Setup

```bash
# Clone and navigate
cd india-market-intelligence

# Install dependencies
pip install -r requirements.txt

# Create .env file
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY (optional - works without AI too)

# Start both services
./start.sh
```

Or start them separately:

```bash
# Terminal 1: FastAPI Backend
uvicorn backend.api.main:app --reload --port 8000

# Terminal 2: Streamlit Frontend
streamlit run streamlit_app.py --server.port 8501
```

### Access
- **Dashboard UI**: http://localhost:8501
- **API Docs**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/api/health

---

## 🚂 Deploy on Railway

### One-click Deploy

1. Push to GitHub
2. Create a new project on [Railway](https://railway.app)
3. Connect your GitHub repo
4. Add environment variables:
   - `ANTHROPIC_API_KEY` - Your Claude API key
   - `PORT` - 8000 (auto-set by Railway)
   - `STREAMLIT_PORT` - 8501
   - `ENV` - production
5. Deploy!

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | No* | - | Claude AI API key |
| `DATABASE_URL` | No | `sqlite:///./india_market.db` | Database URL |
| `SECRET_KEY` | Yes (prod) | `dev-secret...` | JWT secret |
| `PORT` | No | `8000` | FastAPI port |
| `STREAMLIT_PORT` | No | `8501` | Streamlit port |
| `ENV` | No | `development` | Environment |

*AI features show placeholder responses without API key. All other features work.

---

## 📁 Project Structure

```
india-market-intelligence/
├── streamlit_app.py              # Streamlit main entry point
├── start.sh                      # Startup script (both services)
├── requirements.txt              # Python dependencies
├── Dockerfile                    # Docker build
├── railway.json                  # Railway deployment config
├── .env.example                  # Environment template
│
├── backend/
│   ├── api/
│   │   ├── main.py               # FastAPI app
│   │   ├── routes/
│   │   │   ├── market_brief.py   # Morning brief endpoints
│   │   │   ├── screener.py       # Stock screener endpoints
│   │   │   ├── portfolio.py      # Portfolio analyzer endpoints
│   │   │   └── news.py           # News analysis endpoints
│   │   └── middleware/           # Auth & rate limiting
│   │
│   ├── data/
│   │   ├── sources/
│   │   │   ├── yahoo.py          # Yahoo Finance client
│   │   │   ├── nse.py            # NSE stock lists
│   │   │   └── news_feeds.py     # RSS feed parser
│   │   ├── processors/
│   │   │   ├── technical.py      # Technical indicators
│   │   │   └── fundamental.py    # Fundamental analysis
│   │   └── cache/
│   │       └── memory_cache.py   # TTL memory cache
│   │
│   ├── ai/
│   │   ├── claude_client.py      # Anthropic Claude wrapper
│   │   └── prompts/
│   │       ├── market_brief.py   # Morning brief prompts
│   │       ├── screener.py       # Screener prompts
│   │       ├── portfolio.py      # Portfolio prompts
│   │       └── news.py           # News analysis prompts
│   │
│   ├── db/
│   │   ├── models.py             # SQLAlchemy models
│   │   └── schemas.py            # Pydantic schemas
│   │
│   └── utils/
│       ├── config.py             # Settings (Pydantic)
│       ├── logger.py             # Logging
│       └── formatters.py         # INR/% formatting
│
├── frontend/
│   ├── pages/
│   │   ├── 1_📊_Dashboard.py     # Morning brief page
│   │   ├── 2_🔍_Screener.py      # Stock screener page
│   │   ├── 3_💼_Portfolio.py      # Portfolio analyzer page
│   │   ├── 4_📰_News.py          # News analysis page
│   │   └── 5_📈_Technical.py     # Technical charts page
│   └── components/
│       ├── charts.py             # Reusable chart components
│       ├── tables.py             # Reusable table components
│       └── alerts.py             # Alert/status components
│
└── .streamlit/
    └── config.toml               # Streamlit theme config
```

## 🔌 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Health check |
| `/api/market-overview` | GET | Global + India markets |
| `/api/brief/morning` | GET | AI morning brief |
| `/api/screener/search` | POST | AI-powered stock search |
| `/api/screener/52-week-high` | GET | 52-week high stocks |
| `/api/screener/top-gainers` | GET | Top gaining stocks |
| `/api/screener/sector/{sector}` | GET | Stocks by sector |
| `/api/portfolio/analyze` | POST | Analyze portfolio |
| `/api/portfolio/upload-csv` | POST | Upload CSV portfolio |
| `/api/portfolio/sample` | GET | Sample portfolio |
| `/api/news/market` | GET | Market news + AI summary |
| `/api/news/stock/{symbol}` | GET | Stock news + analysis |
| `/api/news/analyze-headline` | POST | Analyze a headline |
| `/api/quant/analyze/{symbol}` | GET | Full Quantitative Investment Engine analysis |

---

## 📊 Data Sources
- **Yahoo Finance** - Stock prices, fundamentals, global indices
- **NSE India** - Stock lists (Nifty 50, Next 50, Midcap 100)
- **RSS Feeds** - ET Markets, Moneycontrol, LiveMint news

## ⚠️ Disclaimer
This tool is for educational and informational purposes only. Not investment advice. Always consult a SEBI-registered financial advisor before making investment decisions.
