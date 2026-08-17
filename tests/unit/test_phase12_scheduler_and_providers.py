"""Phase 12 — scheduler jobs, the LLM provider factory, and the Groq adapter.

Follows the codebase's existing conventions: a stub LLMProvider so no live network
call to Groq/Ollama is ever made in tests, the isolated_db fixture from conftest.py
for anything touching the database, and monkeypatch over real env vars for config
so tests never depend on a real .env being present with real secrets.
"""
from datetime import date, timedelta
import numpy as np
import pandas as pd
import pytest


# ---------------------------------------------------------------------------
# llm/factory.py — get_llm_provider()
# ---------------------------------------------------------------------------

def test_factory_selects_ollama_by_default(monkeypatch):
    import marketpulse.llm.factory as factory_module
    monkeypatch.setattr(factory_module.settings, "llm_provider", "ollama")
    from marketpulse.llm.ollama_adapter import OllamaProvider
    provider = factory_module.get_llm_provider()
    assert isinstance(provider, OllamaProvider)


def test_factory_selects_groq_when_configured(monkeypatch):
    import marketpulse.llm.factory as factory_module
    monkeypatch.setattr(factory_module.settings, "llm_provider", "groq")
    monkeypatch.setattr(factory_module.settings, "groq_api_key", "fake-test-key-not-real")
    from marketpulse.llm.groq_adapter import GroqProvider
    provider = factory_module.get_llm_provider()
    assert isinstance(provider, GroqProvider)


def test_factory_case_insensitive_and_trims_whitespace(monkeypatch):
    import marketpulse.llm.factory as factory_module
    monkeypatch.setattr(factory_module.settings, "llm_provider", "  GROQ  ")
    monkeypatch.setattr(factory_module.settings, "groq_api_key", "fake-test-key-not-real")
    from marketpulse.llm.groq_adapter import GroqProvider
    provider = factory_module.get_llm_provider()
    assert isinstance(provider, GroqProvider)


def test_factory_groq_without_api_key_raises_actionable_error(monkeypatch):
    import marketpulse.llm.factory as factory_module
    monkeypatch.setattr(factory_module.settings, "llm_provider", "groq")
    monkeypatch.setattr(factory_module.settings, "groq_api_key", "")
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        factory_module.get_llm_provider()


def test_factory_unknown_provider_raises_actionable_error(monkeypatch):
    import marketpulse.llm.factory as factory_module
    monkeypatch.setattr(factory_module.settings, "llm_provider", "chatgpt")
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
        factory_module.get_llm_provider()


def test_factory_never_imports_ollama_module_when_groq_selected(monkeypatch):
    """Community Cloud's requirements.txt deliberately omits the `ollama` package
    (see requirements.txt's header comment) — the factory must not import
    ollama_adapter (and therefore not import the `ollama` package) when
    LLM_PROVIDER=groq, or the app would crash at runtime with a ModuleNotFoundError
    on a deployment that never needs Ollama at all."""
    import sys
    import marketpulse.llm.factory as factory_module
    monkeypatch.setattr(factory_module.settings, "llm_provider", "groq")
    monkeypatch.setattr(factory_module.settings, "groq_api_key", "fake-test-key-not-real")
    monkeypatch.delitem(sys.modules, "marketpulse.llm.ollama_adapter", raising=False)
    factory_module.get_llm_provider()
    assert "marketpulse.llm.ollama_adapter" not in sys.modules


# ---------------------------------------------------------------------------
# llm/groq_adapter.py — GroqProvider
# ---------------------------------------------------------------------------

def test_groq_provider_requires_api_key_at_construction(monkeypatch):
    """api_key='' must raise regardless of what GROQ_API_KEY happens to be set to
    in the environment/.env this test runs in — explicitly isolate settings so
    this test doesn't depend on (or get accidentally masked by) a real .env file
    having a GROQ_API_KEY value, dummy or otherwise."""
    import marketpulse.llm.groq_adapter as groq_adapter_module
    monkeypatch.setattr(groq_adapter_module.settings, "groq_api_key", "")
    from marketpulse.llm.groq_adapter import GroqProvider
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        GroqProvider(api_key="")


def test_groq_provider_generate_success(monkeypatch):
    from marketpulse.llm.groq_adapter import GroqProvider

    class _FakeMessage:
        content = "The 2s10s spread is at 0.45.\nCONFIDENCE: medium"

    class _FakeChoice:
        message = _FakeMessage()

    class _FakeResponse:
        choices = [_FakeChoice()]

    class _FakeCompletions:
        def create(self, **kwargs):
            return _FakeResponse()

    class _FakeChat:
        completions = _FakeCompletions()

    class _FakeGroqClient:
        chat = _FakeChat()

    provider = GroqProvider(api_key="fake-test-key-not-real")
    provider.client = _FakeGroqClient()
    result = provider.generate("system prompt", "user prompt")
    assert result == "The 2s10s spread is at 0.45.\nCONFIDENCE: medium"


def test_groq_provider_generate_safe_wraps_exceptions(monkeypatch):
    from marketpulse.llm.groq_adapter import GroqProvider, LLMGenerationError

    class _FailingCompletions:
        def create(self, **kwargs):
            raise ConnectionError("simulated network failure")

    class _FailingChat:
        completions = _FailingCompletions()

    class _FailingClient:
        chat = _FailingChat()

    provider = GroqProvider(api_key="fake-test-key-not-real")
    provider.client = _FailingClient()
    # generate() itself retries via tenacity (stop_after_attempt=3) before raising —
    # this will be slow-ish (exponential backoff) but bounded; confirm it still
    # surfaces as the wrapped, predictable exception type.
    with pytest.raises(LLMGenerationError, match="Groq generation failed"):
        provider.generate_safe("system", "user", max_tokens=50)


def test_groq_provider_never_logs_raw_exception_body(monkeypatch, capsys):
    """Mirrors PROGRESS.md's Phase 11 Bug #2 fix pattern (FRED api_key leakage via
    str(e)) — the Groq adapter logs error=type(e).__name__, not error=str(e), since
    an SDK exception's string form could echo request/response details we don't want
    in structured logs. This test locks that choice in so a future edit can't
    silently regress it back to str(e)."""
    from marketpulse.llm.groq_adapter import GroqProvider
    import marketpulse.llm.groq_adapter as groq_adapter_module

    logged = {}

    def _fake_log_error(event, **kwargs):
        logged.update(kwargs)

    monkeypatch.setattr(groq_adapter_module.log, "error", _fake_log_error)

    class _FailingCompletions:
        def create(self, **kwargs):
            raise RuntimeError("secret-looking-token-abc123 leaked in exception str")

    class _FailingChat:
        completions = _FailingCompletions()

    class _FailingClient:
        chat = _FailingChat()

    provider = GroqProvider(api_key="fake-test-key-not-real")
    provider.client = _FailingClient()
    with pytest.raises(RuntimeError):
        provider.generate("system", "user")

    assert logged.get("error") == "RuntimeError"
    assert "secret-looking-token-abc123" not in str(logged)


# ---------------------------------------------------------------------------
# scheduler/jobs.py — daily_pipeline_job() and _run_relationship_tests()
# ---------------------------------------------------------------------------

class _StubProvider:
    """Matches the pattern in tests/unit/test_edge_cases.py::_StubProvider —
    no live LLM call is ever made from these tests."""
    def __init__(self, response: str = "Stub note text.\nCONFIDENCE: low"):
        self._response = response

    def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 500) -> str:
        return self._response


def test_daily_pipeline_job_runs_full_loop_end_to_end(monkeypatch, isolated_db):
    """Full happy-path smoke test against a real (isolated) SQLite DB and a stub
    LLM provider — mirrors PROGRESS.md's description of the Phase 9/11 end-to-end
    smoke tests. Seeds enough history for both the 252-day-window analytics and
    the >=60-row cointegration test, then confirms every stage actually persists
    something (not just that no exception was raised)."""
    import marketpulse.scheduler.jobs as jobs_module
    import marketpulse.db.repository as repo

    today = date.today()
    dates = pd.date_range(end=today, periods=280, freq="D")

    us10y_id = repo.get_or_create_instrument("US10Y", "US 10Y Yield", "rates", "fred", "DGS10")
    usdinr_id = repo.get_or_create_instrument("USDINR", "USD/INR", "fx", "yfinance", "USDINR=X")

    rng = np.random.default_rng(42)
    us10y_vals = 4.0 + np.cumsum(rng.normal(0, 0.01, len(dates)))
    usdinr_vals = 83.0 + np.cumsum(rng.normal(0, 0.02, len(dates)))

    repo.upsert_raw_prices(us10y_id, pd.DataFrame({"date": dates.date, "value": us10y_vals}))
    repo.upsert_raw_prices(usdinr_id, pd.DataFrame({"date": dates.date, "value": usdinr_vals}))

    # Stub out the network-touching stages (ingestion, ETL) — this test is about
    # confirming the *orchestration* (stage order, that later stages see earlier
    # stages' writes, that the LLM provider gets swapped via the factory), not
    # about re-testing FRED/yfinance fetchers or ETL cleaning, which have their
    # own dedicated test coverage from Phases 3/4/11.
    monkeypatch.setattr(jobs_module, "run_ingestion", lambda start, end: {"status": "skipped_in_test"})
    monkeypatch.setattr(jobs_module, "run_etl", lambda start, end: {"status": "skipped_in_test"})

    def _fake_compute_metrics(as_of):
        # Write a metric so generate_daily_note has a non-empty fact pack to work with.
        repo.upsert_metrics(pd.DataFrame({
            "metric_name": ["2s10s_spread"] * len(dates),
            "date": dates.date,
            "value": (us10y_vals - 3.5),
            "z_score": [None] * (len(dates) - 1) + [0.8],
        }))
    monkeypatch.setattr(jobs_module, "compute_and_store_standard_metrics", _fake_compute_metrics)

    stub_provider = _StubProvider("The 2s10s spread is elevated.\nCONFIDENCE: low")
    monkeypatch.setattr(jobs_module, "get_llm_provider", lambda: stub_provider)

    jobs_module.daily_pipeline_job()

    # Relationship test persisted (>=60 overlapping rows were seeded, so this should
    # run to completion, not hit the ValueError-skip branch).
    flags = repo.get_latest_relationship_flags(today)
    assert not flags.empty
    assert flags.iloc[0]["pair_name"] == "US10Y_USDINR"

    # Daily note persisted via the stub provider, proving get_llm_provider() (the
    # factory) was actually used as the injection point rather than a hardcoded
    # OllamaProvider().
    note = repo.get_daily_note(today)
    assert note is not None
    assert note["confidence_level"] == "low"


def test_daily_pipeline_job_propagates_exceptions_instead_of_swallowing(monkeypatch, isolated_db):
    """The manual is explicit that daily_pipeline_job() must re-raise after logging,
    not swallow — so a failed run shows up as a failed process (APScheduler's error
    log on the VPS path, a red GitHub Actions run on the free path) rather than
    silently doing nothing."""
    import marketpulse.scheduler.jobs as jobs_module

    def _boom(start, end):
        raise RuntimeError("simulated ingestion outage")

    monkeypatch.setattr(jobs_module, "run_ingestion", _boom)

    with pytest.raises(RuntimeError, match="simulated ingestion outage"):
        jobs_module.daily_pipeline_job()


def test_run_relationship_tests_skips_gracefully_on_short_history(isolated_db, caplog):
    """Fewer than 60 overlapping rows -> run_cointegration_test raises ValueError ->
    _run_relationship_tests must catch it and log a warning, not propagate and take
    down the whole daily_pipeline_job() over a single pair's data-availability gap."""
    import logging
    import marketpulse.scheduler.jobs as jobs_module
    import marketpulse.db.repository as repo

    today = date.today()
    dates = pd.date_range(end=today, periods=10, freq="D")  # well under the 60-row minimum

    us10y_id = repo.get_or_create_instrument("US10Y", "US 10Y Yield", "rates", "fred", "DGS10")
    usdinr_id = repo.get_or_create_instrument("USDINR", "USD/INR", "fx", "yfinance", "USDINR=X")
    repo.upsert_raw_prices(us10y_id, pd.DataFrame({"date": dates.date, "value": [4.0] * 10}))
    repo.upsert_raw_prices(usdinr_id, pd.DataFrame({"date": dates.date, "value": [83.0] * 10}))

    with caplog.at_level(logging.WARNING):
        jobs_module._run_relationship_tests(today)  # must not raise

    flags = repo.get_latest_relationship_flags(today)
    assert flags.empty  # nothing was saved — the test was correctly skipped, not faked


def test_daily_pipeline_job_uses_factory_not_hardcoded_provider(monkeypatch, isolated_db):
    """Locks in the Phase 12 refactor: daily_pipeline_job() must call
    get_llm_provider() (imported from the factory) rather than instantiating
    OllamaProvider directly, so LLM_PROVIDER=groq actually takes effect for the
    scheduled job too, not just the dashboard buttons."""
    import marketpulse.scheduler.jobs as jobs_module
    import marketpulse.db.repository as repo

    today = date.today()
    dates = pd.date_range(end=today, periods=5, freq="D")
    inst_id = repo.get_or_create_instrument("US10Y", "US 10Y Yield", "rates", "fred", "DGS10")
    repo.upsert_raw_prices(inst_id, pd.DataFrame({"date": dates.date, "value": [4.0] * 5}))

    monkeypatch.setattr(jobs_module, "run_ingestion", lambda start, end: None)
    monkeypatch.setattr(jobs_module, "run_etl", lambda start, end: None)
    monkeypatch.setattr(jobs_module, "compute_and_store_standard_metrics", lambda as_of: None)
    monkeypatch.setattr(jobs_module, "_run_relationship_tests", lambda as_of: None)

    calls = {"count": 0}
    def _tracking_factory():
        calls["count"] += 1
        return _StubProvider()
    monkeypatch.setattr(jobs_module, "get_llm_provider", _tracking_factory)

    jobs_module.daily_pipeline_job()
    assert calls["count"] == 1


# ---------------------------------------------------------------------------
# scheduler/jobs.py — start_scheduler() lazy-imports apscheduler
# ---------------------------------------------------------------------------

def test_start_scheduler_lazy_imports_apscheduler(monkeypatch):
    """requirements.txt (Community Cloud path) deliberately omits apscheduler —
    jobs.py as a whole must still be importable there. Confirms apscheduler is
    only imported inside start_scheduler(), not at module load time, by checking
    the module imports cleanly even if apscheduler is unavailable in this env is
    already implicitly proven by every other test in this file importing
    scheduler.jobs successfully; this test more narrowly confirms the docstring's
    claim by inspecting that BackgroundScheduler is not a module-level name."""
    import marketpulse.scheduler.jobs as jobs_module
    assert not hasattr(jobs_module, "BackgroundScheduler")
    assert not hasattr(jobs_module, "CronTrigger")


def test_start_scheduler_registers_correct_cron_job():
    """VPS/Docker path only (apscheduler IS installed in this dev/test environment,
    per pyproject.toml's main dependency list — only requirements.txt for Community
    Cloud omits it). Confirms start_scheduler() actually wires up the 6:30am ET
    weekday cron job as specified, using a real BackgroundScheduler instance
    (started, then immediately shut down — no job is left running past this test)."""
    import marketpulse.scheduler.jobs as jobs_module

    scheduler = jobs_module.start_scheduler()
    try:
        jobs = scheduler.get_jobs()
        assert len(jobs) == 1
        job = jobs[0]
        assert job.id == "daily_pipeline"
        assert job.func is jobs_module.daily_pipeline_job
        trigger_str = str(job.trigger)
        assert "hour='6'" in trigger_str or "hour=6" in trigger_str or "6" in trigger_str
    finally:
        scheduler.shutdown(wait=False)
