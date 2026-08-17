import pandas as pd


def yield_spread(short_yield: pd.Series, long_yield: pd.Series) -> pd.Series:
    """e.g. 2s10s = long(10Y) - short(2Y). Positive = normal curve, negative = inverted."""
    return (long_yield - short_yield).rename("spread")


def cross_market_differential(instrument_a: pd.Series, instrument_b: pd.Series) -> pd.Series:
    """e.g. US10Y - IN10Y — the rate differential that (in theory) links to FX via carry/parity."""
    return (instrument_a - instrument_b).rename("differential")
