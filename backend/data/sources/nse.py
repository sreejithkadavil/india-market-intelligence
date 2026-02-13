"""NSE India data source client."""
import requests
from typing import List, Dict, Optional
from backend.utils.logger import logger
from backend.data.cache.memory_cache import cache

NSE_BASE_URL = "https://www.nseindia.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
}

# Comprehensive Nifty 500 stock list (curated)
NIFTY_50 = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "HINDUNILVR",
    "SBIN", "BHARTIARTL", "ITC", "KOTAKBANK", "LT", "AXISBANK",
    "ASIANPAINT", "MARUTI", "SUNPHARMA", "TITAN", "ULTRACEMCO",
    "BAJFINANCE", "WIPRO", "HCLTECH", "NESTLEIND", "NTPC", "POWERGRID",
    "TATAMOTORS", "ONGC", "JSWSTEEL", "TATASTEEL", "ADANIENT",
    "ADANIPORTS", "COALINDIA", "GRASIM", "BAJAJFINSV", "TECHM",
    "INDUSINDBK", "HINDALCO", "DRREDDY", "CIPLA", "EICHERMOT",
    "DIVISLAB", "BPCL", "BRITANNIA", "HEROMOTOCO", "APOLLOHOSP",
    "SBILIFE", "TATACONSUM", "M&M", "HDFCLIFE", "BAJAJ-AUTO", "UPL", "LTIM",
]

NIFTY_NEXT_50 = [
    "ADANIGREEN", "ADANIPOWER", "AMBUJACEM", "ATGL", "AUROPHARMA",
    "BANKBARODA", "BEL", "BERGEPAINT", "BIOCON", "BOSCHLTD",
    "CANBK", "CHOLAFIN", "COLPAL", "CONCOR", "DABUR",
    "DLF", "GAIL", "GODREJCP", "GODREJPROP", "HAL",
    "HAVELLS", "IDFCFIRSTB", "INDIGO", "IOC", "IRCTC",
    "JINDALSTEL", "JUBLFOOD", "LUPIN", "MARICO", "MUTHOOTFIN",
    "NAUKRI", "NHPC", "NMDC", "OBEROIRLTY", "PAGEIND",
    "PIDILITIND", "PNB", "POLYCAB", "RECLTD", "SAIL",
    "SRF", "TATAPOWER", "TORNTPHARM", "TRENT", "VEDL", "YESBANK",
]

MIDCAP_100 = [
    "ABCAPITAL", "ACC", "ASHOKLEY", "ASTRAL", "ATUL", "AUBANK",
    "BALKRISIND", "BANDHANBNK", "BATAINDIA", "BHEL", "BSE",
    "CANFINHOME", "CGPOWER", "COFORGE", "CROMPTON", "CUMMINSIND",
    "DEEPAKNTR", "DELHIVERY", "ESCORTS", "FEDERALBNK", "FORTIS",
    "GLENMARK", "GMRAIRPORT", "GNFC", "GUJGASLTD", "HINDPETRO",
    "HONAUT", "IDBI", "IEX", "INDHOTEL", "INDUSTOWER", "IRFC",
    "JKCEMENT", "JSWENERGY", "KEI", "KPITTECH", "LALPATHLAB",
    "LICHSGFIN", "LTTS", "MANAPPURAM", "MFSL", "MPHASIS", "MRF",
    "PERSISTENT", "PIIND", "PFC", "PRESTIGE", "PVRINOX",
    "SJVN", "SUNTV", "TATACHEM", "TATAELXSI", "TVSMOTOR",
    "VOLTAS", "ZEEL", "ZYDUSLIFE",
]

ALL_NSE_STOCKS = NIFTY_50 + NIFTY_NEXT_50 + MIDCAP_100

# Sector mapping for NSE stocks
SECTOR_MAP = {
    "RELIANCE": "Energy", "TCS": "IT", "HDFCBANK": "Banking", "INFY": "IT",
    "ICICIBANK": "Banking", "HINDUNILVR": "FMCG", "SBIN": "Banking",
    "BHARTIARTL": "Telecom", "ITC": "FMCG", "KOTAKBANK": "Banking",
    "LT": "Capital Goods", "AXISBANK": "Banking", "ASIANPAINT": "Chemicals",
    "MARUTI": "Auto", "SUNPHARMA": "Pharma", "TITAN": "Consumer",
    "BAJFINANCE": "NBFC", "WIPRO": "IT", "HCLTECH": "IT",
    "TATAMOTORS": "Auto", "ONGC": "Energy", "JSWSTEEL": "Metal",
    "TATASTEEL": "Metal", "ADANIENT": "Conglomerate", "DRREDDY": "Pharma",
    "CIPLA": "Pharma", "NTPC": "Power", "POWERGRID": "Power",
    "COALINDIA": "Mining", "BPCL": "Energy", "BRITANNIA": "FMCG",
    "HEROMOTOCO": "Auto", "APOLLOHOSP": "Healthcare", "M&M": "Auto",
    "BAJAJ-AUTO": "Auto", "TECHM": "IT", "HINDALCO": "Metal",
    "NESTLEIND": "FMCG", "SBILIFE": "Insurance", "HDFCLIFE": "Insurance",
    "DLF": "Realty", "HAL": "Defence", "BEL": "Defence",
    "INDIGO": "Aviation", "IRCTC": "Travel", "TATAPOWER": "Power",
    "GODREJCP": "FMCG", "BIOCON": "Pharma", "LUPIN": "Pharma",
    "DABUR": "FMCG", "COLPAL": "FMCG", "MARICO": "FMCG",
    "TRENT": "Retail", "VEDL": "Mining", "IOC": "Energy",
    "GAIL": "Energy", "NHPC": "Power", "SAIL": "Metal",
    "PNB": "Banking", "BANKBARODA": "Banking", "CANBK": "Banking",
    "CHOLAFIN": "NBFC", "MUTHOOTFIN": "NBFC",
}


def get_nse_stock_list(category: str = "all") -> List[Dict]:
    """Get list of NSE stocks by category."""
    if category == "nifty50":
        symbols = NIFTY_50
    elif category == "nifty100":
        symbols = NIFTY_50 + NIFTY_NEXT_50
    elif category == "midcap":
        symbols = MIDCAP_100
    else:
        symbols = ALL_NSE_STOCKS

    return [
        {"symbol": s, "name": s, "exchange": "NSE", "sector": SECTOR_MAP.get(s, "")}
        for s in symbols
    ]


def get_stocks_by_sector(sector: str) -> List[str]:
    """Get stock symbols for a given sector."""
    return [sym for sym, sec in SECTOR_MAP.items() if sec.lower() == sector.lower()]


def get_all_sectors() -> List[str]:
    """Get list of all unique sectors."""
    return sorted(set(SECTOR_MAP.values()))


def try_fetch_nse_api(endpoint: str) -> Optional[Dict]:
    """Attempt to fetch data from NSE India API (may be blocked)."""
    try:
        session = requests.Session()
        # First request to get cookies
        session.get(NSE_BASE_URL, headers=HEADERS, timeout=10)
        resp = session.get(f"{NSE_BASE_URL}{endpoint}", headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        logger.debug(f"NSE API fetch failed for {endpoint}: {e}")
    return None
