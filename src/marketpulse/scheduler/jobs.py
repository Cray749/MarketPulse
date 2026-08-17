"""The daily automated loop described in the spec's Problem Statement.

daily_pipeline_job() is the single entrypoint, called two different ways depending
on deployment target:
  - Main (VPS/Docker) path: run continuously inside scheduler/run.py via APScheduler's
    BackgroundScheduler (start_scheduler(), below), as its own process separate from
    the Streamlit app (see module docstring reasoning at the bottom of this file).
  - Free (Community Cloud) path: run once per invocation by a GitHub Actions cron
    workflow (.github/workflows/daily_pipeline.yml), which calls daily_pipeline_job()
    directly with no scheduler process involved. Both paths call the exact same
    function — the trigger mechanism is the only thing that differs.

Deviation from the manual's literal text (see PROGRESS.md item 1, Phase 6): the
manual imports `test_cointegration` from `quant/cointegration.py`. That name was
renamed to `run_cointegration_test` in this codebase because a `test_`-prefixed
function is auto-collected by pytest as a test case and errors trying to treat
`series_a`/`series_b` as fixtures. This file uses the real name.
"""
from datetime import date, timedelta
from marketpulse.logging_setup import get_logger
from marketpulse.ingestion.orchestrate import run_ingestion
from marketpulse.etl.pipeline import run_etl
from marketpulse.analytics.compute_standard_metrics import compute_and_store_standard_metrics
from marketpulse.quant.cointegration import run_cointegration_test
from marketpulse.db.repository import get_raw_prices, save_relationship_test
from marketpulse.llm.factory import get_llm_provider
from marketpulse.llm.note_generator import generate_daily_note

log = get_logger(__name__)


def daily_pipeline_job() -> None:
    """The single scheduled entrypoint — runs the full loop described in the spec's
    Problem Statement: ingest -> ETL -> standard metrics -> relationship tests -> LLM note.

    Deliberately does not catch-and-swallow at this level: every stage already has its
    own internal error handling (run_ingestion continues past a single bad instrument,
    run_etl similarly, per Phase 4/11), so a raised exception here means something
    genuinely stopped the whole pipeline and should be visible to whatever is watching
    this process (APScheduler's own error logging on the VPS path, or a failed/red
    GitHub Actions run with an email notification on the free path).
    """
    today = date.today()
    log.info("daily_pipeline_started", date=str(today))
    try:
        run_ingestion(today - timedelta(days=10), today)   # small trailing window; full history already loaded via backfill
        run_etl(today - timedelta(days=400), today)         # enough history for 252-day z-score windows
        compute_and_store_standard_metrics(today)
        _run_relationship_tests(today)
        provider = get_llm_provider()
        generate_daily_note(today, provider)
        log.info("daily_pipeline_completed", date=str(today))
    except Exception as e:
        log.error("daily_pipeline_failed", date=str(today), error=str(e))
        raise   # let the caller's own error surfacing (APScheduler, or a failed Action run) catch it too


def _run_relationship_tests(as_of: date) -> None:
    """Runs the cointegration test between US10Y and USDINR and persists the result.
    Skips (with a warning log, not a pipeline failure) if there isn't yet enough
    trailing history for the test to be statistically meaningful — this mirrors
    run_cointegration_test's own ValueError-on-short-history contract from Phase 6/11,
    rather than letting a data-availability gap take down the whole daily run.
    """
    us10y = get_raw_prices("US10Y").set_index("date")["value"]
    usdinr = get_raw_prices("USDINR").set_index("date")["value"]
    try:
        result = run_cointegration_test(us10y, usdinr)
        save_relationship_test(
            pair_name="US10Y_USDINR", test_date=as_of,
            test_statistic=result["test_statistic"], p_value=result["p_value"],
            is_cointegrated=result["is_cointegrated"], rolling_correlation=None,
        )
    except ValueError as e:
        log.warning("cointegration_test_skipped", pair="US10Y_USDINR", reason=str(e))


def start_scheduler():
    """VPS/Docker path only — not used by the free Community Cloud deployment (see
    module docstring). Imports apscheduler lazily so this module can be imported
    (e.g. by scheduler/run.py's free-path sibling or by tests) without requiring
    apscheduler to be installed on the free path, where it's deliberately excluded
    from requirements.txt (see A.5 of the build manual)."""
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    scheduler = BackgroundScheduler(timezone="America/New_York")
    # 6:30am ET — before US market open, after overnight Asia/Europe session has largely finished
    scheduler.add_job(daily_pipeline_job, CronTrigger(hour=6, minute=30, day_of_week="mon-fri"),
                       id="daily_pipeline", replace_existing=True, misfire_grace_time=3600)
    scheduler.start()
    log.info("scheduler_started")
    return scheduler
