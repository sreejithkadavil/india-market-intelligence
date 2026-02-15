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

# ============================================================
# NIFTY 50
# ============================================================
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

# ============================================================
# NIFTY NEXT 50
# ============================================================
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

# ============================================================
# NIFTY MIDCAP 150
# ============================================================
MIDCAP_150 = [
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
    # Additional midcaps
    "AIAENG", "AJANTPHARM", "ALKEM", "ANGELONE", "APLAPOLLO",
    "BHARATFORG", "BDL", "CENTRALBK", "CLEAN", "COROMANDEL",
    "CYIENT", "DIXON", "EMAMILTD", "EXIDEIND", "FACT",
    "FINEORG", "GRINDWELL", "GSPL", "HAPPSTMNDS", "IPCALAB",
    "IREDA", "ISEC", "ITI", "JBCHEPHARM", "JINDALSAW",
    "JSWINFRA", "KALYANKJIL", "KAYNES", "KEC", "LAURUSLABS",
    "LICI", "LLOYDSME", "MAXHEALTH", "MOTILALOFS", "MUTHOOTFIN",
    "NAM-INDIA", "NATIONALUM", "NAVINFLUOR", "NIACL", "NLCINDIA",
    "OFSS", "OLECTRA", "PAYTM", "PGHH", "PHOENIXLTD",
    "POLYMED", "POONAWALLA", "RADICO", "RAJESHEXPO", "RAMCOCEM",
    "RVNL", "SOLARINDS", "SONACOMS", "SUNDRMFAST", "SUPREMEIND",
    "SYNGENE", "TATACOMM", "THERMAX", "TIINDIA", "TIMKEN",
    "TORNTPOWER", "TTML", "UNIONBANK", "UBL", "UNOMINDA",
    "VGUARD", "VBL", "VINATIORGA", "WHIRLPOOL", "ZOMATO",
]

# Keep backward compat
MIDCAP_100 = MIDCAP_150[:56]

# ============================================================
# NIFTY SMALLCAP 250 (curated — high liquidity small caps)
# These are where maximum PEAD alpha exists due to low analyst coverage
# ============================================================
SMALLCAP_250 = [
    # IT / Tech
    "MASTEK", "ROUTE", "TANLA", "ZENSAR", "FIRSTSOURCE",
    "INTELLECT", "NIITLTD", "RATEGAIN", "NEWGEN", "DATAPATTNS",
    "HAPPSTMNDS", "LATENTVIEW", "MAPMYINDIA", "ZAGGLE",

    # Pharma / Healthcare
    "GRANULES", "NATCOPHARM", "SUVENPHAR", "STAR", "MEDPLUS",
    "RAINBOW", "YATHARTH", "VIJAYA", "ERIS", "MANKIND",
    "LAXMIMACH", "POLYMED", "SUPRIYA", "CAPLIPOINT", "NEULANDLAB",
    "AARTIDRUGS", "RPSGVENT", "AAVAS",

    # Banking / NBFC / Finance
    "RBLBANK", "UJJIVANSFB", "EQUITASBNK", "CREDITACC", "AAVAS",
    "MASFIN", "PNBHOUSING", "CUB", "DCBBANK", "KARNATKABNK",
    "UTIAMC", "CAMS", "CDSL", "KFINTECH", "FIVESTAR",
    "IIFL", "HDFCAMC",

    # Auto / Auto Ancillary
    "TIINDIA", "MOTHERSON", "SUNDRMFAST", "CRAFTSMAN", "LUMAXTECH",
    "FIEM", "GABRIEL", "EXIDEIND", "AMARARAJA",
    "MINDA", "ENDURANCE", "SANSERA", "GREAVESCOT",

    # Chemicals / Specialty Chemicals
    "AARTI", "CLEAN", "FLUOROCHEM", "GALAXYSURF",
    "ANANTRAJ", "LXCHEM", "CHEMCON", "ROSSARI",
    "TATVA", "NOCIL", "VINDHYATEL", "IONEXCHANG",

    # Consumer / FMCG / Retail
    "VEDANT", "METROBRAND", "SHOPERSTOP", "SAPPHIRE",
    "VMART", "CAMPUS", "BECTORFOODS", "BIKAJI",
    "DEVYANI", "SAPPHIRE", "JYOTHYLAB", "ZOMATO",
    "DMART", "CARTRADE",

    # Infrastructure / Construction / Real Estate
    "BRIGADE", "SUNTECK", "MAHLIFE", "KOLTEPATIL",
    "AHLUCONT", "GPIL", "HCC", "NBCC",
    "IRCON", "RITES", "ENGINERSIN", "RAILTEL",
    "HUDCO", "COCHINSHIP", "GRSE", "MAZDOCK",

    # Power / Energy / Utilities
    "CESC", "JPPOWER", "INOXGREEN", "SUZLON",
    "TATAPOWER", "ADANIGREEN", "WAAEE", "ORIENTELEC",
    "GIPCL", "TORNTPOWER", "KPI",

    # Metal / Mining
    "RATNAMANI", "APLAPOLLO", "WELCORP", "SHYAMMETL",
    "NSLNISP", "TINPLATE", "MIDHANI",
    "MOIL", "KIOCL", "HINDZINC",

    # Textiles / Apparel
    "GOKEX", "RAYMOND", "ARVIND", "TRIDENT",
    "WELSPUNLIV", "KITEX", "PGHL",
    "KPR", "SWANENERGY",

    # Capital Goods / Engineering
    "ELGIEQUIP", "CEATLTD", "TTKPRESTIG", "BLUESTARCO",
    "ASTRAZEN", "GRINDWELL", "KAJARIACER",
    "CENTURYPLY", "GREENPANEL", "PRINCE",
    "TRIVENI", "DYNAMATECH", "ISGEC",

    # Defence
    "PARAS", "COCHINSHIP", "GRSE", "MAZDOCK", "BDL",
    "DATA", "DCAL", "SOLARINDS",

    # Media / Entertainment
    "PVRINOX", "NAZARA", "NETWEB",

    # Logistics / Transport
    "BLUEDART", "ALLCARGO", "MAHSEAMLES", "GESHIP",
    "CONCOR", "TCI", "GPPL",

    # Miscellaneous / Others
    "CERA", "BSOFT", "SONATSOFTW",
    "ABSLAMC", "SBCL", "GTLINFRA",
    "SWSOLAR", "EASEMYTRIP", "YATRA",
    "DREAMFOLKS", "MANYAVAR", "SENCO",
    "KALYANKJIL", "PCJEWELLER",

    # Agri / Fertilizer
    "DHANUKA", "RALLIS", "SUMICHEM",
    "DEEPAKFERT", "FACT", "GSFC", "RCF",
    "COROMANDEL",

    # Paper / Packaging
    "JKPAPER", "TNPL", "ORIENTPPR",
    "HUHTAMAKI", "UFLEX",

    # Sugar / Ethanol
    "BALRAMCHIN", "TRIVENI",

    # Hospitals / Diagnostics
    "KIMS", "MAXHEALTH", "RAINBOW", "METROPOLIS",
    "THYROCARE", "KRSNAA",

    # Microfinance / Financial Inclusion
    "CREDITACC", "SPANDANA", "FUSION",
]

# Remove duplicates from SMALLCAP_250
SMALLCAP_250 = list(dict.fromkeys(SMALLCAP_250))

# ============================================================
# COMBINED LISTS
# ============================================================
ALL_NSE_STOCKS = list(dict.fromkeys(NIFTY_50 + NIFTY_NEXT_50 + MIDCAP_150))
ALL_WITH_SMALLCAP = list(dict.fromkeys(NIFTY_50 + NIFTY_NEXT_50 + MIDCAP_150 + SMALLCAP_250))

# ============================================================
# SECTOR MAPPING (expanded for smallcaps)
# ============================================================
SECTOR_MAP = {
    # Nifty 50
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
    "ULTRACEMCO": "Cement", "INDUSINDBK": "Banking", "GRASIM": "Cement",
    "BAJAJFINSV": "NBFC", "ADANIPORTS": "Infrastructure",
    "DIVISLAB": "Pharma", "EICHERMOT": "Auto", "LTIM": "IT", "UPL": "Chemicals",
    "TATACONSUM": "FMCG",

    # Next 50
    "DLF": "Realty", "HAL": "Defence", "BEL": "Defence",
    "INDIGO": "Aviation", "IRCTC": "Travel", "TATAPOWER": "Power",
    "GODREJCP": "FMCG", "BIOCON": "Pharma", "LUPIN": "Pharma",
    "DABUR": "FMCG", "COLPAL": "FMCG", "MARICO": "FMCG",
    "TRENT": "Retail", "VEDL": "Mining", "IOC": "Energy",
    "GAIL": "Energy", "NHPC": "Power", "SAIL": "Metal",
    "PNB": "Banking", "BANKBARODA": "Banking", "CANBK": "Banking",
    "CHOLAFIN": "NBFC", "MUTHOOTFIN": "NBFC", "AMBUJACEM": "Cement",
    "RECLTD": "NBFC", "SRF": "Chemicals", "JINDALSTEL": "Metal",
    "GODREJPROP": "Realty", "OBEROIRLTY": "Realty", "POLYCAB": "Electricals",
    "HAVELLS": "Electricals", "PIDILITIND": "Chemicals", "PAGEIND": "Textiles",
    "NAUKRI": "IT", "BOSCHLTD": "Auto", "IDFCFIRSTB": "Banking",
    "JUBLFOOD": "QSR", "AUROPHARMA": "Pharma", "ADANIGREEN": "Power",
    "ADANIPOWER": "Power", "ATGL": "Gas", "NMDC": "Mining",
    "BERGEPAINT": "Chemicals", "TORNTPHARM": "Pharma", "CONCOR": "Logistics",
    "YESBANK": "Banking",

    # Midcaps
    "COFORGE": "IT", "PERSISTENT": "IT", "LTTS": "IT", "MPHASIS": "IT",
    "TATAELXSI": "IT", "KPITTECH": "IT", "DIXON": "Electronics",
    "CGPOWER": "Capital Goods", "BHEL": "Capital Goods", "KEI": "Electricals",
    "ESCORTS": "Auto", "TVSMOTOR": "Auto", "ASHOKLEY": "Auto",
    "FEDERALBNK": "Banking", "IDBI": "Banking", "BSE": "Exchange",
    "LALPATHLAB": "Diagnostics", "FORTIS": "Healthcare", "MAXHEALTH": "Healthcare",
    "DEEPAKNTR": "Chemicals", "ASTRAL": "Chemicals", "ATUL": "Chemicals",
    "CROMPTON": "Consumer", "VOLTAS": "Consumer", "BATAINDIA": "Retail",
    "CUMMINSIND": "Capital Goods", "PRESTIGE": "Realty", "JKCEMENT": "Cement",
    "JSWENERGY": "Power", "PFC": "NBFC", "IRFC": "NBFC",
    "LICHSGFIN": "NBFC", "CANFINHOME": "NBFC", "MANAPPURAM": "NBFC",
    "HINDPETRO": "Energy", "GMRAIRPORT": "Infrastructure",
    "GLENMARK": "Pharma", "ZYDUSLIFE": "Pharma", "MRF": "Auto",
    "TATACHEM": "Chemicals", "BALKRISIND": "Auto", "SUNTV": "Media",
    "SJVN": "Power", "PVRINOX": "Media", "GNFC": "Chemicals",
    "GUJGASLTD": "Gas", "DELHIVERY": "Logistics", "INDUSTOWER": "Telecom",
    "IEX": "Exchange", "AUBANK": "Banking", "BANDHANBNK": "Banking",
    "ZEEL": "Media", "HONAUT": "FMCG", "PIIND": "Chemicals",
    "MFSL": "NBFC", "ABCAPITAL": "NBFC", "ACC": "Cement",

    # Smallcaps — IT
    "MASTEK": "IT", "ROUTE": "IT", "TANLA": "IT",
    "ZENSAR": "IT", "FIRSTSOURCE": "IT", "INTELLECT": "IT",
    "NIITLTD": "IT", "RATEGAIN": "IT", "NEWGEN": "IT",
    "DATAPATTNS": "Defence", "HAPPSTMNDS": "IT", "LATENTVIEW": "IT",
    "MAPMYINDIA": "IT", "ZAGGLE": "IT", "BSOFT": "IT", "SONATSOFTW": "IT",

    # Smallcaps — Pharma
    "GRANULES": "Pharma", "NATCOPHARM": "Pharma", "SUVENPHAR": "Pharma",
    "STAR": "Healthcare", "MEDPLUS": "Healthcare", "RAINBOW": "Healthcare",
    "ERIS": "Pharma", "MANKIND": "Pharma", "NEULANDLAB": "Pharma",
    "AARTIDRUGS": "Pharma", "CAPLIPOINT": "Pharma", "SUPRIYA": "Pharma",

    # Smallcaps — Finance
    "RBLBANK": "Banking", "UJJIVANSFB": "Banking", "EQUITASBNK": "Banking",
    "CREDITACC": "Microfinance", "AAVAS": "NBFC", "MASFIN": "NBFC",
    "PNBHOUSING": "NBFC", "CUB": "Banking", "DCBBANK": "Banking",
    "KARNATKABNK": "Banking", "UTIAMC": "AMC", "CAMS": "Fintech",
    "CDSL": "Exchange", "KFINTECH": "Fintech", "FIVESTAR": "NBFC",
    "HDFCAMC": "AMC", "ANGELONE": "Broking", "IIFL": "NBFC",

    # Smallcaps — Auto
    "MOTHERSON": "Auto", "SUNDRMFAST": "Auto", "CRAFTSMAN": "Auto",
    "LUMAXTECH": "Auto", "FIEM": "Auto", "GABRIEL": "Auto",
    "EXIDEIND": "Auto", "AMARARAJA": "Auto", "MINDA": "Auto",
    "ENDURANCE": "Auto", "SANSERA": "Auto", "GREAVESCOT": "Auto",

    # Smallcaps — Chemicals
    "AARTI": "Chemicals", "CLEAN": "Chemicals", "FLUOROCHEM": "Chemicals",
    "GALAXYSURF": "Chemicals", "NOCIL": "Chemicals", "ROSSARI": "Chemicals",

    # Smallcaps — Consumer / Retail
    "METROBRAND": "Retail", "SHOPERSTOP": "Retail", "VMART": "Retail",
    "CAMPUS": "Retail", "BECTORFOODS": "FMCG", "BIKAJI": "FMCG",
    "DEVYANI": "QSR", "JYOTHYLAB": "FMCG", "DMART": "Retail",
    "MANYAVAR": "Retail", "SENCO": "Jewellery", "KALYANKJIL": "Jewellery",

    # Smallcaps — Infra / Defence / PSU
    "BRIGADE": "Realty", "SUNTECK": "Realty", "KOLTEPATIL": "Realty",
    "NBCC": "Infrastructure", "IRCON": "Infrastructure", "RITES": "Infrastructure",
    "ENGINERSIN": "Capital Goods", "RAILTEL": "Telecom", "HUDCO": "NBFC",
    "COCHINSHIP": "Defence", "GRSE": "Defence", "MAZDOCK": "Defence",
    "BDL": "Defence", "RVNL": "Infrastructure",

    # Smallcaps — Power / Energy
    "CESC": "Power", "SUZLON": "Power", "INOXGREEN": "Power",

    # Smallcaps — Metal
    "RATNAMANI": "Metal", "APLAPOLLO": "Metal", "WELCORP": "Metal",
    "MOIL": "Mining", "HINDZINC": "Mining",

    # Smallcaps — Textiles
    "RAYMOND": "Textiles", "ARVIND": "Textiles", "TRIDENT": "Textiles",
    "KPR": "Textiles", "KITEX": "Textiles",

    # Smallcaps — Capital Goods
    "ELGIEQUIP": "Capital Goods", "CEATLTD": "Auto", "TTKPRESTIG": "Consumer",
    "BLUESTARCO": "Consumer", "KAJARIACER": "Building Materials",
    "CENTURYPLY": "Building Materials", "GREENPANEL": "Building Materials",
    "TRIVENI": "Capital Goods",

    # Smallcaps — Logistics
    "BLUEDART": "Logistics", "ALLCARGO": "Logistics", "TCI": "Logistics",

    # Smallcaps — Agri / Fertilizer
    "DHANUKA": "Agri", "RALLIS": "Agri", "SUMICHEM": "Agri",
    "DEEPAKFERT": "Fertilizer", "FACT": "Fertilizer", "GSFC": "Fertilizer",
    "RCF": "Fertilizer", "COROMANDEL": "Fertilizer",

    # Smallcaps — Sugar
    "BALRAMCHIN": "Sugar", "TRIVENI": "Sugar",

    # Smallcaps — Diagnostics / Hospitals
    "KIMS": "Healthcare", "METROPOLIS": "Diagnostics", "KRSNAA": "Diagnostics",

    # Smallcaps — Microfinance
    "SPANDANA": "Microfinance", "FUSION": "Microfinance",

    # Misc
    "NAZARA": "Gaming", "EASEMYTRIP": "Travel", "DREAMFOLKS": "Travel",
    "ZOMATO": "Foodtech", "PAYTM": "Fintech", "CARTRADE": "Marketplace",
    "OLECTRA": "EV", "LICI": "Insurance",

    # Smallcaps — Additional sector mappings
    "YATHARTH": "Healthcare", "VIJAYA": "Healthcare", "LAXMIMACH": "Healthcare",
    "POLYMED": "Healthcare", "RPSGVENT": "Pharma",
    "TIINDIA": "Auto Ancillary", "ANANTRAJ": "Real Estate",
    "LXCHEM": "Chemicals", "CHEMCON": "Chemicals", "TATVA": "Chemicals",
    "VINDHYATEL": "Telecom", "IONEXCHANG": "Industrials",
    "VEDANT": "FMCG", "SAPPHIRE": "Industrials", "MAHLIFE": "Real Estate",
    "AHLUCONT": "Packaging", "GPIL": "Steel",
    "HCC": "Infrastructure", "JPPOWER": "Power", "WAAEE": "Power",
    "ORIENTELEC": "Consumer Durables", "GIPCL": "Power", "TORNTPOWER": "Power",
    "KPI": "Industrials", "SHYAMMETL": "Steel", "NSLNISP": "Steel",
    "TINPLATE": "Steel", "MIDHANI": "Defence", "KIOCL": "Mining",
    "GOKEX": "Logistics", "WELSPUNLIV": "Textiles", "PGHL": "FMCG",
    "SWANENERGY": "Power", "ASTRAZEN": "Pharma", "GRINDWELL": "Industrials",
    "PRINCE": "Industrials", "DYNAMATECH": "Industrials", "ISGEC": "Capital Goods",
    "PARAS": "Defence", "DATA": "IT", "DCAL": "IT",
    "SOLARINDS": "Industrials", "NETWEB": "IT",
    "MAHSEAMLES": "Steel", "GESHIP": "Logistics", "GPPL": "Ports",
    "CERA": "Building Materials", "ABSLAMC": "AMC", "SBCL": "Industrials",
    "GTLINFRA": "Telecom", "SWSOLAR": "Renewable Energy", "YATRA": "Travel",
    "PCJEWELLER": "Jewellery",
    "JKPAPER": "Paper", "TNPL": "Paper", "ORIENTPPR": "Paper",
    "HUHTAMAKI": "Packaging", "UFLEX": "Packaging",
    "THYROCARE": "Diagnostics",
}


def get_nse_stock_list(category: str = "all") -> List[Dict]:
    """Get list of NSE stocks by category.

    Categories:
        nifty50, nifty100, midcap, smallcap, all, all_with_smallcap
    """
    if category == "nifty50":
        symbols = NIFTY_50
    elif category == "nifty100":
        symbols = NIFTY_50 + NIFTY_NEXT_50
    elif category == "midcap":
        symbols = MIDCAP_150
    elif category == "smallcap":
        symbols = SMALLCAP_250
    elif category == "all_with_smallcap":
        symbols = ALL_WITH_SMALLCAP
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
