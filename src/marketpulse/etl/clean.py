import pandas as pd
import numpy as np
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def flag_stale(df: pd.DataFrame, max_gap_days: int = 5) -> pd.DataFrame:
    """Flags rows preceded by a gap larger than max_gap_days — signals a missed pull, not just a weekend."""
    df = df.sort_values("date").reset_index(drop=True)
    df["date"] = pd.to_datetime(df["date"])
    gap_days = df["date"].diff().dt.days
    df["is_stale"] = gap_days > max_gap_days
    if df["is_stale"].any():
        log.warning("stale_data_detected", count=int(df["is_stale"].sum()))
    return df


def remove_outliers_mad(df: pd.DataFrame, threshold: float = 8.0) -> pd.DataFrame:
    """
    Flags (does not silently drop) points more than `threshold` MADs from the rolling median —
    catches fat-fingered source values (e.g. a yield printed as 41.5 instead of 4.15)
    without deleting genuine volatility spikes.
    """
    df = df.copy()
    rolling_median = df["value"].rolling(21, min_periods=5, center=True).median()
    mad = (df["value"] - rolling_median).abs().rolling(21, min_periods=5, center=True).median()
    mad = mad.replace(0, np.nan)  # avoid div-by-zero when a window is flat
    modified_z = 0.6745 * (df["value"] - rolling_median) / mad
    df["is_outlier"] = modified_z.abs() > threshold
    if df["is_outlier"].any():
        log.warning("outliers_flagged", count=int(df["is_outlier"].sum()))
    return df
