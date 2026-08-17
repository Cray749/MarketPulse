import numpy as np
import pandas as pd
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def run_backtest(spread_series: pd.Series, position_series: pd.Series,
                   transaction_cost_bps: float = 1.0) -> pd.DataFrame:
    """
    daily_return = yesterday's position * today's change in the spread (in bps, converted to a
    return-like unit), minus transaction costs charged only when the position actually changes.
    This is a spread-level P&L proxy, not a fully margined trading P&L — documented limitation,
    stated honestly in the README per the checklist, not hidden.
    """
    df = pd.DataFrame({"spread": spread_series, "position": position_series}).dropna()
    df["spread_change"] = df["spread"].diff()
    df["lagged_position"] = df["position"].shift(1).fillna(0)   # trade on yesterday's signal, avoid lookahead
    df["gross_daily_return"] = df["lagged_position"] * df["spread_change"] / 100  # bps -> decimal-ish scale

    df["position_change"] = df["position"].diff().abs().fillna(0)
    df["transaction_cost"] = df["position_change"] * (transaction_cost_bps / 10_000)
    df["daily_return"] = df["gross_daily_return"] - df["transaction_cost"]

    df["cumulative_return"] = (1 + df["daily_return"]).cumprod() - 1
    df["rolling_sharpe"] = _rolling_sharpe(df["daily_return"], window=63)
    df["running_max"] = (1 + df["cumulative_return"]).cummax()
    df["drawdown"] = (1 + df["cumulative_return"]) / df["running_max"] - 1

    log.info("backtest_complete",
              total_return=round(float(df["cumulative_return"].iloc[-1]), 4),
              max_drawdown=round(float(df["drawdown"].min()), 4))
    return df.reset_index().rename(columns={"index": "date"})


def _rolling_sharpe(returns: pd.Series, window: int = 63, annualize_factor: float = 252) -> pd.Series:
    rolling_mean = returns.rolling(window).mean()
    rolling_std = returns.rolling(window).std()
    return (rolling_mean / rolling_std) * np.sqrt(annualize_factor)


def summarize_backtest(backtest_df: pd.DataFrame) -> dict:
    total_return = float(backtest_df["cumulative_return"].iloc[-1])
    max_dd = float(backtest_df["drawdown"].min())
    sharpe_series = backtest_df["rolling_sharpe"].dropna()
    avg_sharpe = float(sharpe_series.mean()) if not sharpe_series.empty else None
    n_trades = int((backtest_df["position"].diff().abs() > 0).sum())

    return {
        "total_return": round(total_return, 4),
        "max_drawdown": round(max_dd, 4),
        "average_rolling_sharpe": round(avg_sharpe, 3) if avg_sharpe is not None else None,
        "n_position_changes": n_trades,
        "n_days": len(backtest_df),
    }
