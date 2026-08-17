import pandas as pd
from statsmodels.tsa.stattools import coint
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def run_cointegration_test(series_a: pd.Series, series_b: pd.Series, p_threshold: float = 0.05) -> dict:
    """
    Engle-Granger two-step test. Null hypothesis: no cointegration.
    p_value < p_threshold => reject null => series ARE cointegrated (stable long-run relationship).
    """
    aligned = pd.concat([series_a, series_b], axis=1).dropna()
    if len(aligned) < 60:
        raise ValueError(f"Insufficient overlapping history: {len(aligned)} rows, need >= 60")

    test_stat, p_value, critical_values = coint(aligned.iloc[:, 0], aligned.iloc[:, 1])
    is_cointegrated = bool(p_value < p_threshold)

    log.info("cointegration_test_complete", p_value=round(p_value, 4), is_cointegrated=is_cointegrated)
    return {
        "test_statistic": float(test_stat),
        "p_value": float(p_value),
        "critical_values": {"1%": critical_values[0], "5%": critical_values[1], "10%": critical_values[2]},
        "is_cointegrated": is_cointegrated,
        "n_observations": len(aligned),
    }


def spread_z_score_from_cointegration(series_a: pd.Series, series_b: pd.Series, window: int = 60) -> pd.Series:
    """
    Once cointegration is confirmed, the *spread itself* is the tradeable/monitorable object —
    this is what flags 'relationship breakdown' when the spread drifts outside its normal range.
    """
    spread = (series_a - series_b).dropna()
    z = (spread - spread.rolling(window).mean()) / spread.rolling(window).std()
    return z.rename("cointegration_spread_z")
