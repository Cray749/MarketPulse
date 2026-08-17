import pandas as pd


def rolling_zscore(series: pd.Series, window: int = 252, min_periods: int = 60) -> pd.Series:
    """Z-score against a trailing window (default ~1 trading year) rather than the full history,
    so the 'normal range' adapts as regimes change instead of anchoring to ancient data."""
    rolling_mean = series.rolling(window=window, min_periods=min_periods).mean()
    rolling_std = series.rolling(window=window, min_periods=min_periods).std()
    z = (series - rolling_mean) / rolling_std
    return z.rename("z_score")


def latest_zscore_with_confidence(series: pd.Series, window: int = 252) -> dict:
    """
    Maps |z| to a confidence label — this feeds directly into the LLM's confidence tag in Phase 9.
    |z| < 1.0   -> low        (within normal noise)
    1.0 <= |z| < 2.0 -> medium
    |z| >= 2.0  -> high       (statistically extreme, ~top/bottom 5%)
    """
    z_series = rolling_zscore(series, window=window)
    latest = z_series.iloc[-1]
    if pd.isna(latest):
        return {"z_score": None, "confidence": "insufficient_data"}
    abs_z = abs(latest)
    if abs_z >= 2.0:
        confidence = "high"
    elif abs_z >= 1.0:
        confidence = "medium"
    else:
        confidence = "low"
    return {"z_score": round(float(latest), 3), "confidence": confidence}
