from datetime import date
import pandas as pd
import yfinance as yf
from tenacity import retry, stop_after_attempt, wait_exponential
from marketpulse.ingestion.base import Fetcher
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


class YFinanceFetcher(Fetcher):
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10), reraise=True)
    def fetch(self, ticker: str, start: date, end: date) -> pd.DataFrame:
        raw = yf.download(
            ticker, start=start.isoformat(), end=end.isoformat(),
            progress=False, auto_adjust=True,
        )
        if raw.empty:
            log.warning("yfinance_fetch_empty", ticker=ticker)
            return pd.DataFrame(columns=["date", "value"])

        # yfinance returns a MultiIndex column when multiple fields requested; we only want Close
        close = raw["Close"] if "Close" in raw.columns else raw.iloc[:, 0]
        df = close.reset_index()
        df.columns = ["date", "value"]
        df["date"] = pd.to_datetime(df["date"]).dt.date
        df = df.dropna(subset=["value"]).reset_index(drop=True)

        log.info("yfinance_fetch_success", ticker=ticker, rows=len(df))
        return df
