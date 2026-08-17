import numpy as np
import pandas as pd
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def historical_var(returns: pd.Series, position_value: float = 1_000_000, confidence: float = 0.95) -> dict:
    """
    Historical simulation VaR — no distributional assumption, uses actual observed return history.
    Reports the dollar loss NOT expected to be exceeded (confidence)% of days.
    """
    clean_returns = returns.dropna()
    if len(clean_returns) < 60:
        raise ValueError("Insufficient history for reliable historical VaR (need >= 60 obs)")

    # method="lower" (not numpy's default "linear") is deliberate: linear interpolation can land
    # *inside* the second-worst-observation cluster rather than at the actual tail observation,
    # which understates VaR. "lower" always resolves to an observed return, never something less
    # conservative than the nearest real tail loss.
    loss_percentile = np.percentile(clean_returns, (1 - confidence) * 100, method="lower")
    var_dollar = -loss_percentile * position_value

    log.info("historical_var_computed", confidence=confidence, var_dollar=round(var_dollar, 2))
    return {
        "confidence": confidence,
        "var_dollar": round(float(var_dollar), 2),
        "var_pct": round(float(-loss_percentile), 4),
        "position_value": position_value,
        "method": "historical_simulation",
        "n_observations": len(clean_returns),
    }


def parametric_var(returns: pd.Series, position_value: float = 1_000_000, confidence: float = 0.95) -> dict:
    """Variance-covariance (Gaussian) VaR — shown alongside historical for an honest limitations comparison."""
    from scipy.stats import norm
    clean_returns = returns.dropna()
    mu, sigma = clean_returns.mean(), clean_returns.std()
    z = norm.ppf(1 - confidence)
    var_pct = -(mu + z * sigma)
    var_dollar = var_pct * position_value
    return {
        "confidence": confidence,
        "var_dollar": round(float(var_dollar), 2),
        "var_pct": round(float(var_pct), 4),
        "position_value": position_value,
        "method": "parametric_gaussian",
        "note": "Assumes normally distributed returns — understates tail risk vs. historical method in fat-tailed regimes.",
    }
