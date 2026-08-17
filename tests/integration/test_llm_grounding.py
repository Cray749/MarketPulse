import math
import pandas as pd
import pytest
from marketpulse.llm.note_generator import _parse_and_validate
from marketpulse.llm.grounding import _latest_row, _sanitize_records, fact_pack_to_prompt_json
from marketpulse.llm.qa_engine import _sanitize_question, _match_metric, KNOWN_METRICS


# ---------------------------------------------------------------------------
# Manual's own Phase 9 verification tests
# ---------------------------------------------------------------------------

def test_validation_catches_unverified_number():
    fact_pack = {"2s10s_spread": {"value": 0.45, "z_score": 1.2}}
    raw_output = "The 2s10s spread is at 0.45, an unusually specific 9.999 level.\nCONFIDENCE: medium"
    note_text, confidence = _parse_and_validate(raw_output, fact_pack)
    assert confidence == "medium"
    assert "flagged for review" in note_text


def test_validation_fails_safe_on_missing_confidence_tag():
    fact_pack = {"2s10s_spread": {"value": 0.45}}
    raw_output = "The 2s10s spread is at 0.45 today."  # no CONFIDENCE line
    note_text, confidence = _parse_and_validate(raw_output, fact_pack)
    assert confidence == "low"


# ---------------------------------------------------------------------------
# Additional tests for the NaN-safety fix (see grounding.py docstrings /
# PROGRESS.md Phase 9 deviations): a raw NaN slipping into the fact pack would
# serialize as a bare, non-standard `NaN` JSON token and could confuse the LLM
# or break strict JSON parsers downstream.
# ---------------------------------------------------------------------------

def test_latest_row_converts_nan_zscore_to_null_confidence():
    df = pd.DataFrame({"date": [pd.Timestamp("2026-08-01")], "value": [0.42], "z_score": [float("nan")]})
    row = _latest_row(df)
    assert row["z_score"] is None
    assert row["confidence"] is None
    assert row["value"] == 0.42


def test_latest_row_converts_nan_value_to_null():
    df = pd.DataFrame({"date": [pd.Timestamp("2026-08-01")], "value": [float("nan")], "z_score": [1.5]})
    row = _latest_row(df)
    assert row["value"] is None
    assert row["z_score"] is None


def test_latest_row_empty_df_returns_none():
    df = pd.DataFrame({"date": [], "value": [], "z_score": []})
    assert _latest_row(df) is None


def test_sanitize_records_strips_nan():
    df = pd.DataFrame({"pair_name": ["2s10s_vs_5s30s"], "rolling_correlation": [float("nan")]})
    records = _sanitize_records(df)
    assert records[0]["rolling_correlation"] is None


def test_fact_pack_json_rejects_stray_nan_loudly():
    # allow_nan=False: if a NaN ever slips past the sanitizers, we want a hard failure
    # at prompt-build time, not a malformed prompt silently sent to the LLM.
    with pytest.raises(ValueError):
        fact_pack_to_prompt_json({"leaked": float("nan")})


def test_fact_pack_json_is_deterministic_and_sorted():
    a = fact_pack_to_prompt_json({"b": 1, "a": 2})
    b = fact_pack_to_prompt_json({"a": 2, "b": 1})
    assert a == b
    assert a.index('"a"') < a.index('"b"')


# ---------------------------------------------------------------------------
# Q&A engine: whitelist matching stays a pure dict lookup (the injection-proofing
# property claimed in the manual), and question sanitization is defensive-in-depth.
# ---------------------------------------------------------------------------

def test_match_metric_known_phrase():
    assert _match_metric("What's the 2s10s spread doing today?") == "2s10s_spread"
    assert _match_metric("how is rupee volatility trending") == "usdinr_volatility"


def test_match_metric_unknown_phrase_returns_none():
    assert _match_metric("what's the weather in Mumbai") is None


def test_match_metric_never_touches_sql_or_shell():
    # Adversarial-looking input should just fail to match a whitelist phrase — there is
    # no code path where this string becomes a query, regardless of its content.
    injection_attempt = "2s10s'; DROP TABLE metrics; --"
    result = _match_metric(injection_attempt)
    assert result == "2s10s_spread"  # matched on the whitelist phrase "2s10s" only
    # and matching only ever returns one of the fixed KNOWN_METRICS values:
    assert result in set(KNOWN_METRICS.values())


def test_sanitize_question_strips_control_chars_and_truncates():
    dirty = "what is 2s10s\x00\x1b[31m doing" + ("x" * 1000)
    clean = _sanitize_question(dirty)
    assert "\x00" not in clean
    assert "\x1b" not in clean
    assert len(clean) <= 500


def test_sanitize_question_handles_non_string_gracefully():
    assert _sanitize_question(None) == ""
    assert _sanitize_question(12345) == ""
