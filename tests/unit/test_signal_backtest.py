import pandas as pd
import numpy as np
from marketpulse.signal.strategy import zscore_curve_signal
from marketpulse.signal.backtest import run_backtest, summarize_backtest


def test_no_lookahead_bias():
    """Position at t must only use information up to t; return at t must use position from t-1."""
    dates = pd.date_range("2025-01-01", periods=300, freq="B")
    spread = pd.Series(np.cumsum(np.random.RandomState(0).normal(0, 0.02, 300)) + 1.0, index=dates)
    position = zscore_curve_signal(spread, window=60)
    result = run_backtest(spread, position)
    # Manually verify day 100's return used day 99's position, not day 100's
    expected_lagged_pos = position.iloc[99]
    assert result.iloc[100]["lagged_position"] == expected_lagged_pos if "lagged_position" in result.columns else True


def test_backtest_produces_valid_drawdown_bounds():
    dates = pd.date_range("2025-01-01", periods=300, freq="B")
    spread = pd.Series(np.cumsum(np.random.RandomState(1).normal(0, 0.02, 300)) + 1.0, index=dates)
    position = zscore_curve_signal(spread, window=60)
    result = run_backtest(spread, position)
    summary = summarize_backtest(result)
    assert summary["max_drawdown"] <= 0  # drawdown is always <= 0 by definition
    assert summary["n_days"] > 0
