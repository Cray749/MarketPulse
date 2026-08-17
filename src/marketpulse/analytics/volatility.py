import numpy as np
import pandas as pd


def rolling_volatility(series: pd.Series, window: int = 21, annualize: bool = True) -> pd.Series:
    """
    Trailing std-dev of daily returns (log returns for prices, simple diffs for yields/rates
    which can be near zero or negative and don't support log returns cleanly).
    """
    returns = series.pct_change()
    vol = returns.rolling(window=window, min_periods=max(5, window // 3)).std()
    if annualize:
        vol = vol * np.sqrt(252)
    return vol.rename("volatility")


def rolling_volatility_levels(series: pd.Series, window: int = 21, annualize: bool = True) -> pd.Series:
    """For yields/rates: use absolute daily changes, not pct_change (avoids blowup near zero rates)."""
    changes = series.diff()
    vol = changes.rolling(window=window, min_periods=max(5, window // 3)).std()
    if annualize:
        vol = vol * np.sqrt(252)
    return vol.rename("volatility")
