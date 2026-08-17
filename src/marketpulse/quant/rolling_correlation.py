import pandas as pd
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def rolling_correlation_matrix(wide_df: pd.DataFrame, window: int = 60) -> pd.DataFrame:
    """wide_df: columns = instrument codes, index = date, values = levels."""
    returns = wide_df.pct_change().replace([float("inf"), float("-inf")], None)
    return returns.rolling(window).corr()


def detect_regime_shift(wide_df: pd.DataFrame, pair: tuple[str, str],
                          short_window: int = 20, long_window: int = 120,
                          shift_threshold: float = 0.4) -> dict:
    """
    Compares a short-window rolling correlation against the long-window baseline.
    A shift beyond shift_threshold (default: 0.4 correlation-points) is flagged —
    this is a magnitude-based threshold, not a statistical significance test, and that's
    intentional: it's meant to catch *practically* meaningful decoupling, not p<0.05 noise.
    """
    a, b = pair
    returns = wide_df[[a, b]].pct_change().dropna()
    short_corr = returns[a].rolling(short_window).corr(returns[b]).iloc[-1]
    long_corr = returns[a].rolling(long_window).corr(returns[b]).iloc[-1]

    if pd.isna(short_corr) or pd.isna(long_corr):
        return {"pair": pair, "regime_shift": None, "reason": "insufficient_data"}

    shift = short_corr - long_corr
    is_shift = bool(abs(shift) > shift_threshold)

    if is_shift:
        log.warning("correlation_regime_shift_detected", pair=pair,
                     short_corr=round(short_corr, 3), long_corr=round(long_corr, 3))

    return {
        "pair": pair,
        "short_window_correlation": round(float(short_corr), 3),
        "long_window_correlation": round(float(long_corr), 3),
        "shift_magnitude": round(float(shift), 3),
        "regime_shift": is_shift,
    }
