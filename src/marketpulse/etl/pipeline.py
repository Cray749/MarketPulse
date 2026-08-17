import time
from datetime import date
import pandas as pd
from marketpulse.ingestion.registry import INSTRUMENTS
from marketpulse.db.repository import get_raw_prices, log_pipeline_run
from marketpulse.etl.clean import flag_stale, remove_outliers_mad
from marketpulse.etl.align import align_to_business_days
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def run_etl(start: date, end: date) -> dict:
    started = time.monotonic()
    frames = {}
    quality_report = {}

    for code, *_ in INSTRUMENTS:
        raw = get_raw_prices(code, start, end)
        if raw.empty:
            quality_report[code] = "no_data"
            continue
        cleaned = flag_stale(raw)
        cleaned = remove_outliers_mad(cleaned)
        frames[code] = cleaned[["date", "value"]]
        quality_report[code] = {
            "rows": len(cleaned),
            "stale_flagged": int(cleaned.get("is_stale", pd.Series(dtype=bool)).sum()) if "is_stale" in cleaned else 0,
            "outliers_flagged": int(cleaned.get("is_outlier", pd.Series(dtype=bool)).sum()) if "is_outlier" in cleaned else 0,
        }

    aligned = align_to_business_days(frames) if frames else None
    duration = time.monotonic() - started
    log_pipeline_run(stage="etl", status="success" if frames else "failed",
                      detail=str(quality_report), duration_seconds=duration)
    log.info("etl_complete", instruments=len(frames), duration_seconds=round(duration, 2))
    return {"aligned": aligned, "quality_report": quality_report}
