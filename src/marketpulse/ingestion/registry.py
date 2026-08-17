INSTRUMENTS = [
    # code,      name,                        category,      source,     source_ticker
    ("US2Y",     "US 2Y Treasury Yield",       "yield",       "FRED",      "DGS2"),
    ("US5Y",     "US 5Y Treasury Yield",       "yield",       "FRED",      "DGS5"),
    ("US10Y",    "US 10Y Treasury Yield",      "yield",       "FRED",      "DGS10"),
    ("US30Y",    "US 30Y Treasury Yield",      "yield",       "FRED",      "DGS30"),
    ("FEDFUNDS", "Effective Fed Funds Rate",   "yield",       "FRED",      "FEDFUNDS"),
    ("USDINR",   "USD/INR Spot",               "fx",          "YFINANCE",  "USDINR=X"),
    ("DXY",      "US Dollar Index",            "fx",          "YFINANCE",  "DX-Y.NYB"),
    ("WTI",      "WTI Crude Oil",              "commodity",   "YFINANCE",  "CL=F"),
    ("GOLD",     "Gold Spot",                  "commodity",   "YFINANCE",  "GC=F"),
]
