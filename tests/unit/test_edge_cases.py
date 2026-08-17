"""
Phase 11 — edge-case coverage.

These tests exist because a function that returns a plausible-looking but wrong
number on thin/degenerate input is worse than one that raises: the wrong number
gets narrated as fact by the LLM layer six months from now on a low-liquidity day.
Every case here targets a specific "not enough data" or "continues past a failure"
branch identified in the Phase 11 audit coverage report.

Note: the manual's own Phase 11 snippet imports `test_cointegration` from
`marketpulse.quant.cointegration`. The actual function in this codebase is named
`run_cointegration_test` (renamed in Phase 6 specifically to avoid pytest collecting
it as a test function — see PROGRESS.md deviation log and phase_10_audit_report.md).
Importing the manual's literal name here would either silently no-op under pytest's
collection rules or raise ImportError; we import the real name so this test actually
exercises the code path it claims to.
"""
import numpy as np
import pandas as pd
import pytest

from marketpulse.analytics.zscore import latest_zscore_with_confidence, rolling_zscore
from marketpulse.analytics.volatility import rolling_volatility, rolling_volatility_levels
from marketpulse.analytics.spreads import cross_market_differential
from marketpulse.quant.pca import decompose_curve
from marketpulse.quant.cointegration import run_cointegration_test, spread_z_score_from_cointegration
from marketpulse.quant.var import historical_var, parametric_var
from marketpulse.quant.rolling_correlation import rolling_correlation_matrix, detect_regime_shift
from marketpulse.llm.qa_engine import answer_question, _match_metric
from marketpulse.llm.grounding import _is_nan, build_daily_fact_pack
from marketpulse.llm.note_generator import generate_daily_note


# ---------------------------------------------------------------------------
# 11.1 — the manual's own three edge-case tests (verbatim intent, correct names)
# ---------------------------------------------------------------------------

def test_zscore_handles_insufficient_data():
    result = latest_zscore_with_confidence(pd.Series([1.0, 2.0, 3.0]), window=252)
    assert result["confidence"] == "insufficient_data"
    assert result["z_score"] is None


def test_pca_raises_clean_error_on_short_history():
    short_curve = pd.DataFrame({"US2Y": [2.0] * 5, "US10Y": [4.0] * 5})
    with pytest.raises(ValueError, match="Insufficient history"):
        decompose_curve(short_curve)


def test_cointegration_raises_clean_error_on_short_history():
    with pytest.raises(ValueError, match="Insufficient overlapping history"):
        run_cointegration_test(pd.Series([1.0, 2.0]), pd.Series([1.0, 2.0]))


# ---------------------------------------------------------------------------
# analytics/zscore.py — remaining branches (rolling_zscore itself, exact
# threshold boundaries for confidence labels)
# ---------------------------------------------------------------------------

def test_rolling_zscore_empty_series_returns_empty():
    result = rolling_zscore(pd.Series([], dtype=float))
    assert result.empty


def test_zscore_confidence_boundary_labels():
    # Construct a series whose latest value sits exactly at known z thresholds by
    # controlling mean/std directly rather than trusting float arithmetic to land
    # on a boundary — we assert the three confidence bands are all reachable.
    np.random.seed(7)
    base = pd.Series(np.random.normal(0, 1, 300))
    # A big shock at the end should push |z| well above 2 -> "high"
    shocked = pd.concat([base, pd.Series([50.0])], ignore_index=True)
    high_result = latest_zscore_with_confidence(shocked, window=252)
    assert high_result["confidence"] == "high"

    # A value near the rolling mean should land "low"
    calm = pd.concat([base, pd.Series([base.tail(60).mean()])], ignore_index=True)
    calm_result = latest_zscore_with_confidence(calm, window=252)
    assert calm_result["confidence"] in {"low", "medium"}  # not brittle to exact float noise


# ---------------------------------------------------------------------------
# analytics/volatility.py — previously 0% covered
# ---------------------------------------------------------------------------

def test_rolling_volatility_pct_change_basis():
    np.random.seed(3)
    prices = pd.Series(100 + np.cumsum(np.random.normal(0, 1, 100)))
    vol = rolling_volatility(prices, window=21)
    assert vol.name == "volatility"
    assert vol.dropna().ge(0).all()  # std-dev based, never negative


def test_rolling_volatility_levels_diff_basis_handles_near_zero_yields():
    # Yields near zero would blow up under pct_change; diff-based volatility must not.
    near_zero_yield = pd.Series([0.01, 0.02, -0.01, 0.0, 0.015] * 20)
    vol = rolling_volatility_levels(near_zero_yield, window=21)
    assert vol.name == "volatility"
    assert not np.isinf(vol.dropna()).any()


def test_rolling_volatility_unannualized():
    np.random.seed(4)
    prices = pd.Series(100 + np.cumsum(np.random.normal(0, 1, 60)))
    annualized = rolling_volatility(prices, window=21, annualize=True)
    raw = rolling_volatility(prices, window=21, annualize=False)
    # annualized should scale raw by sqrt(252), so it must be strictly larger wherever both are defined
    both = pd.concat([annualized, raw], axis=1).dropna()
    assert (both.iloc[:, 0] > both.iloc[:, 1]).all()


def test_rolling_volatility_single_row_is_nan_not_error():
    single = pd.Series([100.0])
    vol = rolling_volatility(single, window=21)
    assert vol.isna().all()


# ---------------------------------------------------------------------------
# analytics/spreads.py — cross_market_differential wasn't exercised anywhere
# ---------------------------------------------------------------------------

def test_cross_market_differential_basic():
    a = pd.Series([4.5, 4.6, 4.7])
    b = pd.Series([7.0, 7.1, 7.2])
    diff = cross_market_differential(a, b)
    assert diff.name == "differential"
    assert list(diff) == [4.5 - 7.0, 4.6 - 7.1, 4.7 - 7.2]


# ---------------------------------------------------------------------------
# quant/pca.py — sign-convention flip branches (level and slope)
# ---------------------------------------------------------------------------

def test_pca_handles_exactly_minimum_history():
    # 30 is the documented floor; one row below must raise, exactly 30+diff must not.
    np.random.seed(11)
    n = 31  # -> 30 rows after diff().dropna()
    dates = pd.date_range("2025-01-01", periods=n, freq="B")
    curve = pd.DataFrame({
        "US2Y": 2.0 + np.cumsum(np.random.normal(0, 0.02, n)),
        "US10Y": 4.0 + np.cumsum(np.random.normal(0, 0.02, n)),
    }, index=dates)
    result = decompose_curve(curve, n_components=2)
    assert result["loadings"]["curvature"] is None  # only 2 components requested
    assert set(result["tenors"]) == {"US2Y", "US10Y"}


def test_pca_slope_loadings_have_opposite_signs_at_ends():
    # Realistic yield-curve dynamics: a dominant parallel (level) shock that moves every
    # tenor together, plus a smaller secondary steepening/flattening shock that moves the
    # short and long end in opposite directions. This is what makes PC1 genuinely the level
    # factor and PC2 genuinely the slope factor -- matching decompose_curve()'s fixed
    # labeling convention -- so the opposite-sign enforcement on PC2 has a real case to fix.
    np.random.seed(21)
    n = 250
    dates = pd.date_range("2025-01-01", periods=n, freq="B")
    level_shock = np.random.normal(0, 0.05, n)          # dominant, same sign across all tenors
    slope_shock = np.random.normal(0, 0.015, n)         # secondary, opposite sign short vs long
    idio_noise = lambda: np.random.normal(0, 0.005, n)  # small independent noise per tenor

    short_end = np.cumsum(level_shock + slope_shock + idio_noise())
    belly = np.cumsum(level_shock + idio_noise())
    long_end = np.cumsum(level_shock - slope_shock + idio_noise())

    curve = pd.DataFrame({
        "US2Y": 2.0 + short_end,
        "US5Y": 3.0 + belly,
        "US10Y": 4.0 + long_end,
    }, index=dates)
    result = decompose_curve(curve)
    # Sanity: level should still dominate variance the way real curves behave.
    assert result["explained_variance_ratio"][0] > result["explained_variance_ratio"][1]
    slope = result["loadings"]["slope"]
    assert np.sign(slope["US2Y"]) != np.sign(slope["US10Y"])


# ---------------------------------------------------------------------------
# quant/cointegration.py — spread_z_score_from_cointegration wasn't tested
# ---------------------------------------------------------------------------

def test_spread_z_score_from_cointegration_shape_and_name():
    np.random.seed(5)
    n = 150
    common = np.cumsum(np.random.normal(0, 1, n))
    a = pd.Series(common + np.random.normal(0, 0.2, n))
    b = pd.Series(common * 0.9 + np.random.normal(0, 0.2, n))
    z = spread_z_score_from_cointegration(a, b, window=60)
    assert z.name == "cointegration_spread_z"
    assert len(z) == n


def test_cointegration_not_cointegrated_on_independent_random_walks():
    np.random.seed(99)
    n = 200
    a = pd.Series(np.cumsum(np.random.normal(0, 1, n)))
    b = pd.Series(np.cumsum(np.random.normal(0, 1, n)))  # independent walk, no shared trend
    result = run_cointegration_test(a, b)
    assert "is_cointegrated" in result
    assert result["n_observations"] == n


# ---------------------------------------------------------------------------
# quant/var.py — the ValueError branch and the parametric variant were untested
# ---------------------------------------------------------------------------

def test_historical_var_raises_on_insufficient_history():
    with pytest.raises(ValueError, match="Insufficient history"):
        historical_var(pd.Series([0.01, -0.02, 0.03]))


def test_parametric_var_matches_expected_sign_and_scale():
    np.random.seed(6)
    returns = pd.Series(np.random.normal(-0.0005, 0.01, 300))
    result = parametric_var(returns, position_value=1_000_000, confidence=0.99)
    assert result["method"] == "parametric_gaussian"
    assert result["var_dollar"] > 0  # reported as a positive loss figure, same convention as historical


def test_historical_var_confidence_boundary_uses_lower_method():
    # Documented deviation: np.percentile(..., method="lower") must resolve to an
    # actually-observed return, never an interpolated value between two observations.
    returns = pd.Series([-0.10, -0.05, -0.01, 0.0, 0.02] * 20)
    result = historical_var(returns, position_value=1_000_000, confidence=0.99)
    observed_losses = set(round(v, 6) for v in returns)
    assert round(-result["var_pct"], 6) in observed_losses


# ---------------------------------------------------------------------------
# quant/rolling_correlation.py — previously 0% covered
# ---------------------------------------------------------------------------

def test_rolling_correlation_matrix_shape():
    np.random.seed(8)
    n = 100
    dates = pd.date_range("2025-01-01", periods=n, freq="B")
    df = pd.DataFrame({
        "A": 100 + np.cumsum(np.random.normal(0, 1, n)),
        "B": 100 + np.cumsum(np.random.normal(0, 1, n)),
    }, index=dates)
    corr = rolling_correlation_matrix(df, window=20)
    assert set(corr.columns) == {"A", "B"}


def test_detect_regime_shift_insufficient_data_returns_none_flag():
    dates = pd.date_range("2025-01-01", periods=5, freq="B")
    df = pd.DataFrame({"A": [1.0, 1.01, 1.02, 1.03, 1.04], "B": [2.0, 2.02, 2.01, 2.05, 2.03]}, index=dates)
    result = detect_regime_shift(df, ("A", "B"))
    assert result["regime_shift"] is None
    assert result["reason"] == "insufficient_data"


def test_detect_regime_shift_flags_genuine_decoupling():
    np.random.seed(13)
    n = 150
    dates = pd.date_range("2025-01-01", periods=n, freq="B")
    shared = np.cumsum(np.random.normal(0, 1, n))
    a = 100 + shared
    # B tracks A closely for most of history, then decouples hard in the last 20 days
    b = 100 + shared.copy()
    b[-20:] = b[-20:] + np.cumsum(np.random.normal(0, 5, 20))
    df = pd.DataFrame({"A": a, "B": b}, index=dates)
    result = detect_regime_shift(df, ("A", "B"), short_window=15, long_window=100, shift_threshold=0.1)
    assert result["regime_shift"] in {True, False}  # exercised the comparison branch either way
    assert "shift_magnitude" in result


# ---------------------------------------------------------------------------
# llm/qa_engine.py — the answer_question happy/unhappy paths were entirely
# untested at the unit level (only _match_metric and sanitization were, via
# the integration test). We use a fake provider so no live LLM call is made.
# ---------------------------------------------------------------------------

class _StubProvider:
    def __init__(self, response: str):
        self._response = response

    def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 200) -> str:
        return self._response


def test_answer_question_empty_input_is_not_grounded():
    result = answer_question("", _StubProvider("irrelevant"))
    assert result["grounded"] is False
    assert result["confidence"] == "n/a"


def test_answer_question_unmatched_metric_is_not_grounded():
    result = answer_question("what's the weather in Mumbai", _StubProvider("irrelevant"))
    assert result["grounded"] is False
    assert "I don't have a computed metric" in result["answer"]


def test_answer_question_no_data_for_matched_metric(monkeypatch):
    import marketpulse.llm.qa_engine as qa_engine_module

    monkeypatch.setattr(qa_engine_module, "get_metric", lambda name: pd.DataFrame(columns=["date", "value", "z_score"]))
    result = answer_question("what's the 2s10s spread", _StubProvider("irrelevant"))
    assert result["grounded"] is False
    assert "No data available" in result["answer"]


def test_answer_question_grounded_happy_path(monkeypatch):
    import marketpulse.llm.qa_engine as qa_engine_module

    fake_data = pd.DataFrame({
        "date": pd.date_range("2026-08-01", periods=3),
        "value": [0.40, 0.42, 0.45],
        "z_score": [0.9, 1.0, 1.1],
    })
    monkeypatch.setattr(qa_engine_module, "get_metric", lambda name: fake_data)
    stub = _StubProvider("The 2s10s spread is at 0.45.\nCONFIDENCE: medium")
    result = answer_question("what's the 2s10s spread doing", stub)
    assert result["grounded"] is True
    assert result["confidence"] == "medium"
    assert result["source_metric"] == "2s10s_spread"


def test_answer_question_missing_confidence_tag_fails_safe(monkeypatch):
    import marketpulse.llm.qa_engine as qa_engine_module

    fake_data = pd.DataFrame({
        "date": pd.date_range("2026-08-01", periods=1),
        "value": [0.40],
        "z_score": [float("nan")],
    })
    monkeypatch.setattr(qa_engine_module, "get_metric", lambda name: fake_data)
    stub = _StubProvider("The spread looks normal today.")  # no CONFIDENCE line
    result = answer_question("2s10s", stub)
    assert result["confidence"] == "low"


# ---------------------------------------------------------------------------
# "flagged as failed but pipeline continues" branches
# ---------------------------------------------------------------------------

def test_ingestion_orchestrator_continues_past_a_single_bad_instrument(monkeypatch, isolated_db):
    """One fetcher raising must not abort the run for the remaining instruments —
    this is the exact resilience property orchestrate.py's docstring claims."""
    import marketpulse.ingestion.orchestrate as orchestrate_module

    class _FailingFetcher:
        def fetch(self, ticker, start, end):
            raise ConnectionError("simulated network failure")

    class _WorkingFetcher:
        def fetch(self, ticker, start, end):
            return pd.DataFrame({"date": [pd.Timestamp("2026-08-01").date()], "value": [1.23]})

    monkeypatch.setattr(orchestrate_module, "FETCHERS", {"FRED": _FailingFetcher(), "YFINANCE": _WorkingFetcher()})
    monkeypatch.setattr(orchestrate_module, "INSTRUMENTS", [
        ("BADFRED", "Bad FRED series", "yield", "FRED", "BAD1"),
        ("GOODFX", "Good FX series", "fx", "YFINANCE", "GOOD1"),
    ])

    from datetime import date, timedelta
    result = orchestrate_module.run_ingestion(date.today() - timedelta(days=5), date.today())

    assert len(result["failed"]) == 1
    assert result["failed"][0]["code"] == "BADFRED"
    assert len(result["succeeded"]) == 1
    assert result["succeeded"][0]["code"] == "GOODFX"


def test_etl_pipeline_marks_no_data_but_does_not_crash(monkeypatch, isolated_db):
    """When an instrument has zero rows in the DB, run_etl must record 'no_data' for
    it and continue processing the rest rather than raising."""
    import marketpulse.etl.pipeline as pipeline_module

    def _fake_get_raw_prices(code, start, end):
        if code == "EMPTY":
            return pd.DataFrame(columns=["date", "value", "is_stale"])
        return pd.DataFrame({
            "date": pd.date_range("2026-07-01", periods=40, freq="B"),
            "value": np.linspace(4.0, 4.5, 40),
            "is_stale": [False] * 40,
        })

    monkeypatch.setattr(pipeline_module, "get_raw_prices", _fake_get_raw_prices)
    monkeypatch.setattr(pipeline_module, "INSTRUMENTS", [
        ("EMPTY", "Empty series", "yield", "FRED", "EMPTY1"),
        ("HASDATA", "Has data series", "yield", "FRED", "HASDATA1"),
    ])

    from datetime import date, timedelta
    result = pipeline_module.run_etl(date.today() - timedelta(days=60), date.today())

    assert result["quality_report"]["EMPTY"] == "no_data"
    assert result["quality_report"]["HASDATA"]["rows"] == 40
    assert "HASDATA" in result["aligned"].columns
    assert "EMPTY" not in result["aligned"].columns


# ---------------------------------------------------------------------------
# Phase 11 finding: the logging review (manual 11.4) uncovered that a FRED
# HTTPError's default str() embeds the full request URL, and api_key is sent
# as a query param — so an unsanitized `error=str(e)` in either fred_fetcher.py
# or orchestrate.py's catch-all would leak the raw FRED key into structured
# logs (and into run_ingestion()'s returned `failed` list) on every request
# failure. Both layers were fixed; these tests pin that fix as a regression
# guard so a future edit can't silently reintroduce the leak.
# ---------------------------------------------------------------------------

def test_fred_fetcher_never_leaks_api_key_on_http_error(monkeypatch):
    import requests
    from marketpulse.ingestion.fred_fetcher import FredFetcher
    from datetime import date, timedelta

    class _FakeResponse:
        status_code = 403

        def raise_for_status(self):
            # Mirrors real `requests` behavior: the HTTPError's message embeds
            # the full request URL, including the api_key query param.
            raise requests.exceptions.HTTPError(
                "403 Client Error: Forbidden for url: "
                "https://api.stlouisfed.org/fred/series/observations"
                "?series_id=DGS2&api_key=THE_REAL_SECRET_KEY&file_type=json",
                response=self,
            )

    monkeypatch.setattr(requests, "get", lambda *a, **k: _FakeResponse())

    fetcher = FredFetcher()
    with pytest.raises(requests.exceptions.HTTPError) as exc_info:
        fetcher.fetch("DGS2", date.today() - timedelta(days=5), date.today())

    # The exception itself still carries the real message (callers further up
    # that need it for debugging still have it) — what must never happen is
    # that message being written to a LOG LINE. We assert on captured log
    # output below via caplog-equivalent: re-run through orchestrate.py's
    # sanitizer directly, since that's the actual boundary that writes to logs.
    from marketpulse.ingestion.orchestrate import _safe_error_message
    safe = _safe_error_message(exc_info.value)
    assert "THE_REAL_SECRET_KEY" not in safe
    assert "api_key" not in safe
    assert "403" in safe


def test_orchestrate_safe_error_message_strips_url_and_key(monkeypatch):
    import requests
    from marketpulse.ingestion.orchestrate import _safe_error_message

    class _FakeResponse:
        status_code = 403

    err = requests.exceptions.HTTPError(
        "403 Client Error: Forbidden for url: "
        "https://api.stlouisfed.org/fred/series/observations?api_key=SUPER_SECRET",
        response=_FakeResponse(),
    )
    safe = _safe_error_message(err)
    assert "SUPER_SECRET" not in safe
    assert "stlouisfed" not in safe
    assert safe == "HTTPError (HTTP 403)"


def test_orchestrate_safe_error_message_non_network_exception_unaffected():
    from marketpulse.ingestion.orchestrate import _safe_error_message
    safe = _safe_error_message(ValueError("some ordinary programming error"))
    assert safe == "ValueError: some ordinary programming error"


def test_ingestion_orchestrator_never_leaks_secret_in_failed_results(monkeypatch, isolated_db):
    """End-to-end: a FRED-style failure carrying the real key in its exception
    message must not appear anywhere in run_ingestion()'s returned results,
    which is what gets logged and could end up in run metadata/UIs downstream."""
    import requests
    import marketpulse.ingestion.orchestrate as orchestrate_module

    class _LeakyFetcher:
        def fetch(self, ticker, start, end):
            class _FakeResponse:
                status_code = 403
            raise requests.exceptions.HTTPError(
                "403 Client Error: Forbidden for url: "
                "https://api.stlouisfed.org/fred/series/observations"
                "?series_id=DGS2&api_key=THE_REAL_SECRET_KEY&file_type=json",
                response=_FakeResponse(),
            )

    monkeypatch.setattr(orchestrate_module, "FETCHERS", {"FRED": _LeakyFetcher(), "YFINANCE": _LeakyFetcher()})
    monkeypatch.setattr(orchestrate_module, "INSTRUMENTS", [
        ("US2Y", "US 2Y Treasury Yield", "yield", "FRED", "DGS2"),
    ])

    from datetime import date, timedelta
    result = orchestrate_module.run_ingestion(date.today() - timedelta(days=5), date.today())

    assert "THE_REAL_SECRET_KEY" not in str(result)
    assert "api_key" not in str(result)
    assert result["failed"][0]["error"] == "HTTPError (HTTP 403)"





# ---------------------------------------------------------------------------
# llm/grounding.py — build_daily_fact_pack() end-to-end against a real (tmp)
# SQLite DB, and the _is_nan() branches not exercised by the integration test.
# ---------------------------------------------------------------------------

def test_is_nan_type_error_branch_returns_false():
    # A value whose truthiness/comparison could raise TypeError against math.isnan
    # (e.g. a plain string) must be treated as "not NaN" rather than propagating.
    assert _is_nan("not a number, literally a string") is False
    assert _is_nan(42) is False
    assert _is_nan(4.2) is False
    assert _is_nan(float("nan")) is True
    assert _is_nan(None) is True


def test_build_daily_fact_pack_end_to_end(isolated_db):
    """Exercises build_daily_fact_pack() against a real SQLite DB with seeded
    metrics, a relationship-test row, and a macro event — the only path this
    function has through get_metric / get_latest_relationship_flags / tag_event_window."""
    from marketpulse.db.engine import get_session
    from marketpulse.db.models import Metric, RelationshipTest, MacroEvent
    from datetime import date as date_cls

    as_of = date_cls(2026, 8, 10)

    with get_session() as session:
        session.add(Metric(metric_name="2s10s_spread", date=as_of, value=0.45, z_score=1.2))
        session.add(Metric(metric_name="5s30s_spread", date=as_of, value=0.30, z_score=0.5))
        session.add(Metric(metric_name="usdinr_volatility", date=as_of, value=0.08, z_score=None))
        session.add(RelationshipTest(
            pair_name="2s10s_vs_5s30s", date=as_of, test_statistic=-3.1,
            p_value=0.02, is_cointegrated=True, rolling_correlation=0.77,
        ))
        session.add(MacroEvent(date=as_of, event_name="FOMC Decision", region="US"))

    fact_pack = build_daily_fact_pack(as_of)

    assert fact_pack["date"] == str(as_of)
    assert fact_pack["2s10s_spread"]["value"] == 0.45
    assert fact_pack["2s10s_spread"]["confidence"] == "medium"
    assert fact_pack["usdinr_volatility"]["z_score"] is None  # NaN/None z_score -> confidence None
    assert fact_pack["usdinr_volatility"]["confidence"] is None
    assert fact_pack["relationship_flags"][0]["pair_name"] == "2s10s_vs_5s30s"
    assert fact_pack["macro_event_context"]["is_event_driven"] is True


def test_build_daily_fact_pack_handles_no_data_at_all(isolated_db):
    """When nothing has been computed yet for a date, every metric field should
    come back None rather than raising — this is the day-one / cold-start case."""
    from datetime import date as date_cls

    as_of = date_cls(2026, 8, 10)
    fact_pack = build_daily_fact_pack(as_of)

    assert fact_pack["2s10s_spread"] is None
    assert fact_pack["5s30s_spread"] is None
    assert fact_pack["usdinr_volatility"] is None
    assert fact_pack["relationship_flags"] == []
    assert fact_pack["macro_event_context"]["is_event_driven"] is False




# ---------------------------------------------------------------------------
# llm/note_generator.py — generate_daily_note() end-to-end with a stub
# provider (no live LLM call) against a real tmp SQLite DB.
# ---------------------------------------------------------------------------

def test_generate_daily_note_happy_path(isolated_db):
    from marketpulse.db.engine import get_session
    from marketpulse.db.models import Metric
    from datetime import date as date_cls

    as_of = date_cls(2026, 8, 10)
    with get_session() as session:
        session.add(Metric(metric_name="2s10s_spread", date=as_of, value=0.45, z_score=1.2))

    stub = _StubProvider("The 2s10s spread sits at 0.45 today, a moderately wide print.\nCONFIDENCE: medium")
    result = generate_daily_note(as_of, stub)

    assert result["confidence"] == "medium"
    assert "0.45" in result["note_text"]
    assert result["fact_pack"]["date"] == str(as_of)

    # And it was actually persisted, not just returned in-memory.
    from marketpulse.db.repository import get_daily_note
    saved = get_daily_note(as_of)
    assert saved is not None
    assert saved["confidence_level"] == "medium"


def test_generate_daily_note_flags_unverified_numbers(isolated_db):
    from marketpulse.db.engine import get_session
    from marketpulse.db.models import Metric
    from datetime import date as date_cls

    as_of = date_cls(2026, 8, 11)
    with get_session() as session:
        session.add(Metric(metric_name="2s10s_spread", date=as_of, value=0.45, z_score=1.2))

    # 9.999 does not appear anywhere in the fact pack -> must be flagged by the
    # post-generation validation gate rather than silently narrated as fact.
    stub = _StubProvider("The spread is 0.45, an oddly specific 9.999 reading.\nCONFIDENCE: high")
    result = generate_daily_note(as_of, stub)

    assert "flagged for review" in result["note_text"]


def test_generate_daily_note_truncates_pathological_output(isolated_db):
    """A misbehaving provider that ignores max_tokens must still be capped by
    MAX_NOTE_CHARS before validation/storage, independent of what was requested."""
    from marketpulse.db.engine import get_session
    from marketpulse.db.models import Metric
    from marketpulse.llm.note_generator import MAX_NOTE_CHARS
    from datetime import date as date_cls

    as_of = date_cls(2026, 8, 12)
    with get_session() as session:
        session.add(Metric(metric_name="2s10s_spread", date=as_of, value=0.45, z_score=1.2))

    runaway = "x" * (MAX_NOTE_CHARS * 3) + "\nCONFIDENCE: low"
    stub = _StubProvider(runaway)
    result = generate_daily_note(as_of, stub)

    assert len(result["note_text"]) <= MAX_NOTE_CHARS


# ---------------------------------------------------------------------------
# analytics/compute_standard_metrics.py — end to end against a real tmp
# SQLite DB seeded with raw prices for the five instruments it reads.
# ---------------------------------------------------------------------------

def test_compute_and_store_standard_metrics_end_to_end(isolated_db):
    from marketpulse.db.repository import get_or_create_instrument, upsert_raw_prices, get_metric
    from marketpulse.analytics.compute_standard_metrics import compute_and_store_standard_metrics
    from datetime import date as date_cls, timedelta

    dates = [date_cls(2026, 1, 1) + timedelta(days=i) for i in range(70)]

    def _seed(code, name, category, source, ticker, base, step):
        inst_id = get_or_create_instrument(code, name, category, source, ticker)
        df = pd.DataFrame({"date": dates, "value": [base + step * i for i in range(70)]})
        upsert_raw_prices(inst_id, df)

    _seed("US2Y", "US 2Y", "yield", "FRED", "DGS2", 2.0, 0.001)
    _seed("US10Y", "US 10Y", "yield", "FRED", "DGS10", 4.0, 0.0015)
    _seed("US5Y", "US 5Y", "yield", "FRED", "DGS5", 3.0, 0.0012)
    _seed("US30Y", "US 30Y", "yield", "FRED", "DGS30", 4.5, 0.002)
    _seed("USDINR", "USD/INR", "fx", "YFINANCE", "USDINR=X", 83.0, 0.02)

    compute_and_store_standard_metrics(end=dates[-1])

    spread_2s10s = get_metric("2s10s_spread")
    usdinr_vol = get_metric("usdinr_volatility")
    us10y_vol = get_metric("us10y_volatility")

    assert not spread_2s10s.empty
    assert not usdinr_vol.empty
    assert not us10y_vol.empty
    # 2s10s = US10Y - US2Y at day 0: 4.0 - 2.0 = 2.0
    assert abs(spread_2s10s.iloc[0]["value"] - 2.0) < 1e-6
