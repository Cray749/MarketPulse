from datetime import date
import pandas as pd
from marketpulse.db.repository import get_raw_prices, upsert_metrics
from marketpulse.analytics.spreads import yield_spread
from marketpulse.analytics.volatility import rolling_volatility, rolling_volatility_levels
from marketpulse.analytics.zscore import rolling_zscore
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def compute_and_store_standard_metrics(end: date) -> None:
    us2y = get_raw_prices("US2Y").set_index("date")["value"]
    us10y = get_raw_prices("US10Y").set_index("date")["value"]
    us5y = get_raw_prices("US5Y").set_index("date")["value"]
    us30y = get_raw_prices("US30Y").set_index("date")["value"]
    usdinr = get_raw_prices("USDINR").set_index("date")["value"]

    metrics_frames = []

    spread_2s10s = yield_spread(us2y, us10y)
    metrics_frames.append(_to_metric_df("2s10s_spread", spread_2s10s))

    spread_5s30s = yield_spread(us5y, us30y)
    metrics_frames.append(_to_metric_df("5s30s_spread", spread_5s30s))

    usdinr_vol = rolling_volatility(usdinr)
    metrics_frames.append(_to_metric_df("usdinr_volatility", usdinr_vol))

    us10y_vol = rolling_volatility_levels(us10y)
    metrics_frames.append(_to_metric_df("us10y_volatility", us10y_vol))

    combined = pd.concat(metrics_frames, ignore_index=True)
    combined = combined.dropna(subset=["value"])
    n = upsert_metrics(combined)
    log.info("standard_metrics_computed", rows_written=n)


def _to_metric_df(metric_name: str, series: pd.Series) -> pd.DataFrame:
    z = rolling_zscore(series)
    df = pd.DataFrame({"date": series.index, "value": series.values, "z_score": z.values})
    df["metric_name"] = metric_name
    return df[["metric_name", "date", "value", "z_score"]]
