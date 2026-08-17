from datetime import date
import pandas as pd
import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from marketpulse.config import settings
from marketpulse.ingestion.base import Fetcher
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)

FRED_BASE_URL = "https://api.stlouisfed.org/fred/series/observations"


class FredFetcher(Fetcher):
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((requests.exceptions.RequestException,)),
        reraise=True,
    )
    def fetch(self, ticker: str, start: date, end: date) -> pd.DataFrame:
        params = {
            "series_id": ticker,
            "api_key": settings.fred_api_key,
            "file_type": "json",
            "observation_start": start.isoformat(),
            "observation_end": end.isoformat(),
        }
        try:
            response = requests.get(FRED_BASE_URL, params=params, timeout=15)
            response.raise_for_status()
        except requests.exceptions.RequestException as e:
            # requests' default str(e) for HTTPError/ConnectionError embeds the full
            # request URL, which — because api_key is sent as a query param — would
            # otherwise leak the raw FRED key into structured logs on every failure.
            # Log only the status code and series id; never the exception's own message
            # or the response/request URL.
            status = getattr(getattr(e, "response", None), "status_code", None)
            log.error("fred_fetch_request_failed", ticker=ticker, status_code=status,
                      error_type=type(e).__name__)
            raise
        payload = response.json()

        observations = payload.get("observations", [])
        if not observations:
            log.warning("fred_fetch_empty", ticker=ticker, start=str(start), end=str(end))
            return pd.DataFrame(columns=["date", "value"])

        df = pd.DataFrame(observations)[["date", "value"]]
        df["date"] = pd.to_datetime(df["date"]).dt.date
        # FRED uses "." for missing observations (e.g. weekends/holidays) — coerce, then drop
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        df = df.dropna(subset=["value"]).reset_index(drop=True)

        log.info("fred_fetch_success", ticker=ticker, rows=len(df))
        return df
