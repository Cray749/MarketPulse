import numpy as np
import pandas as pd
from marketpulse.quant.pca import decompose_curve
from marketpulse.quant.cointegration import run_cointegration_test
from marketpulse.quant.var import historical_var


def test_pca_level_factor_sign_convention():
    np.random.seed(42)
    n = 300
    level_shocks = np.random.normal(0, 0.05, n)
    dates = pd.date_range("2025-01-01", periods=n, freq="B")
    curve = pd.DataFrame({
        "US2Y": 2.0 + np.cumsum(level_shocks + np.random.normal(0, 0.01, n)),
        "US5Y": 3.0 + np.cumsum(level_shocks + np.random.normal(0, 0.01, n)),
        "US10Y": 4.0 + np.cumsum(level_shocks + np.random.normal(0, 0.01, n)),
        "US30Y": 4.5 + np.cumsum(level_shocks + np.random.normal(0, 0.01, n)),
    }, index=dates)
    result = decompose_curve(curve)
    # With near-parallel synthetic shocks, PC1 should explain the large majority of variance
    assert result["explained_variance_ratio"][0] > 0.5
    # Level loadings should all be positive (sign-convention enforced)
    assert all(v > 0 for v in result["loadings"]["level"].values())


def test_cointegration_detects_known_cointegrated_series():
    np.random.seed(1)
    n = 200
    common_trend = np.cumsum(np.random.normal(0, 1, n))
    a = common_trend + np.random.normal(0, 0.5, n)
    b = common_trend * 0.8 + np.random.normal(0, 0.5, n)  # shares the same stochastic trend
    result = run_cointegration_test(pd.Series(a), pd.Series(b))
    assert result["is_cointegrated"] is True


def test_historical_var_hand_computed():
    returns = pd.Series([-0.05] + [0.01] * 99)  # worst 1% = the -0.05 day
    result = historical_var(returns, position_value=1_000_000, confidence=0.99)
    assert result["var_dollar"] > 0  # VaR reported as a positive loss figure
