"""Standalone scheduler process — VPS/Docker path only, separate from the Streamlit
process. Not used by the free Community Cloud deployment, which instead triggers
daily_pipeline_job() directly from a GitHub Actions cron workflow with no long-running
process at all (see .github/workflows/daily_pipeline.yml).

Run the scheduler as its own process, not inside the Streamlit app: Streamlit reruns
its whole script on every UI interaction, which would restart (and potentially
duplicate) any scheduler started inside app.py.
"""
import time
from marketpulse.logging_setup import configure_logging
from marketpulse.db.engine import init_db
from marketpulse.scheduler.jobs import start_scheduler

if __name__ == "__main__":
    configure_logging()
    init_db()
    start_scheduler()
    while True:
        time.sleep(60)
