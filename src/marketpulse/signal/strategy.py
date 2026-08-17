import pandas as pd
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def zscore_curve_signal(spread_series: pd.Series, entry_z: float = 1.0, exit_z: float = 0.25,
                          window: int = 252) -> pd.Series:
    """
    Simple, fully transparent mean-reversion signal on the 2s10s spread z-score:
      z > +entry_z  -> spread unusually WIDE (steep) -> bet on flattening -> position = -1
      z < -entry_z  -> spread unusually NARROW/inverted -> bet on steepening -> position = +1
      |z| < exit_z  -> close position -> position = 0
      otherwise -> hold prior position (no new signal, don't flip-flop on noise)

    This is a mean-reversion bet on curve shape, not a directional rate call — deliberately
    simple and fully explainable, which is the point (see spec: 'not to be profitable, but
    to prove the signal -> position -> evaluation loop').
    """
    rolling_mean = spread_series.rolling(window).mean()
    rolling_std = spread_series.rolling(window).std()
    z = (spread_series - rolling_mean) / rolling_std

    position = pd.Series(index=spread_series.index, dtype=float)
    current_position = 0.0

    for i, zval in enumerate(z):
        if pd.isna(zval):
            position.iloc[i] = 0.0
            continue
        if zval > entry_z:
            current_position = -1.0
        elif zval < -entry_z:
            current_position = 1.0
        elif abs(zval) < exit_z:
            current_position = 0.0
        # else: hold current_position unchanged
        position.iloc[i] = current_position

    log.info("signal_generated", non_zero_days=int((position != 0).sum()), total_days=len(position))
    return position.rename("position")
