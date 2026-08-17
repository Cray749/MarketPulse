from datetime import date
import time
from marketpulse.ingestion.registry import INSTRUMENTS
from marketpulse.ingestion.fred_fetcher import FredFetcher
from marketpulse.ingestion.yfinance_fetcher import YFinanceFetcher
from marketpulse.db.repository import get_or_create_instrument, upsert_raw_prices, log_pipeline_run
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)

FETCHERS = {"FRED": FredFetcher(), "YFINANCE": YFinanceFetcher()}


def _safe_error_message(e: Exception) -> str:
    """
    str(e) on requests' HTTPError/ConnectionError/RequestException embeds the full
    request URL — and every fetcher in this project sends its API key as a query
    param (FRED's api_key), so the raw secret would otherwise land in structured
    logs and in the `failed` results dict on every network failure. We never log
    or return the exception's own message for network-layer exceptions; only its
    type and (if present) the HTTP status code, which is enough to diagnose an
    outage without ever touching request/response internals that might carry
    credentials embedded in a URL, header, or response body.
    """
    import requests
    if isinstance(e, requests.exceptions.RequestException):
        status = getattr(getattr(e, "response", None), "status_code", None)
        return f"{type(e).__name__}" + (f" (HTTP {status})" if status else "")
    return f"{type(e).__name__}: {e}"


def run_ingestion(start: date, end: date) -> dict:
    started = time.monotonic()
    results = {"succeeded": [], "failed": []}

    for code, name, category, source, source_ticker in INSTRUMENTS:
        inst_id = get_or_create_instrument(code, name, category, source, source_ticker)
        fetcher = FETCHERS[source]
        try:
            df = fetcher.fetch(source_ticker, start, end)
            rows = upsert_raw_prices(inst_id, df)
            results["succeeded"].append({"code": code, "rows": rows})
            log.info("ingestion_instrument_ok", code=code, rows=rows)
        except Exception as e:
            safe_error = _safe_error_message(e)
            results["failed"].append({"code": code, "error": safe_error})
            log.error("ingestion_instrument_failed", code=code, error=safe_error)
            # deliberately continue — one bad source must not kill the whole run

    duration = time.monotonic() - started
    status = "success" if not results["failed"] else ("partial" if results["succeeded"] else "failed")
    log_pipeline_run(stage="ingestion", status=status,
                      detail=f"{len(results['succeeded'])} ok, {len(results['failed'])} failed",
                      duration_seconds=duration)
    return results
