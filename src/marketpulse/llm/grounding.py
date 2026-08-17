import math
from datetime import date
import json
from marketpulse.db.repository import get_metric, get_latest_relationship_flags
from marketpulse.events.tagging import tag_event_window
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def build_daily_fact_pack(as_of: date) -> dict:
    """
    The ONLY object the LLM is ever shown for daily-note generation.
    Every field here traces to a Python computation with its own test (Phases 5-8).
    If a value isn't in this dict, the LLM has no way to reference it — this is the enforcement
    mechanism, not a suggestion in the prompt.
    """
    spread_2s10s = get_metric("2s10s_spread", start=as_of.replace(day=1))
    spread_5s30s = get_metric("5s30s_spread", start=as_of.replace(day=1))
    usdinr_vol = get_metric("usdinr_volatility", start=as_of.replace(day=1))

    relationship_flags = get_latest_relationship_flags(as_of)
    event_context = tag_event_window(as_of, window_days=1)

    fact_pack = {
        "date": str(as_of),
        "2s10s_spread": _latest_row(spread_2s10s),
        "5s30s_spread": _latest_row(spread_5s30s),
        "usdinr_volatility": _latest_row(usdinr_vol),
        "relationship_flags": _sanitize_records(relationship_flags),
        "macro_event_context": event_context,
    }
    log.info("fact_pack_built", date=str(as_of), fields=list(fact_pack.keys()))
    return fact_pack


def _is_nan(x) -> bool:
    """True for NaN/None. Deliberately permissive on type: pandas/numpy scalars pulled
    from SQL can be float, numpy.float64, or None depending on the column and dialect."""
    if x is None:
        return True
    try:
        return isinstance(x, float) and math.isnan(x)
    except TypeError:
        return False


def _latest_row(df) -> dict | None:
    if df is None or df.empty:
        return None
    row = df.iloc[-1]
    z = row.get("z_score")
    z = None if _is_nan(z) else float(z)

    confidence = None
    if z is not None:
        abs_z = abs(z)
        confidence = "high" if abs_z >= 2.0 else ("medium" if abs_z >= 1.0 else "low")

    value = row.get("value")
    if _is_nan(value):
        # A stored-but-NaN value would otherwise leak a non-JSON-standard "NaN" token
        # straight into the prompt. Surface it as an explicit null instead — the note
        # generator's system prompt already knows how to say "data unavailable" for null.
        log.warning("fact_pack_nan_value_suppressed", date=str(row.get("date")))
        return {"date": str(row["date"]), "value": None, "z_score": None, "confidence": None}

    return {
        "date": str(row["date"]),
        "value": round(float(value), 4),
        "z_score": round(z, 3) if z is not None else None,
        "confidence": confidence,
    }


def _sanitize_records(df) -> list[dict]:
    """Same NaN -> null normalization for the relationship-flags table, which can contain
    NaN in `rolling_correlation` for pairs still warming up their rolling window."""
    if df is None or df.empty:
        return []
    records = df.to_dict("records")
    clean = []
    for rec in records:
        clean.append({k: (None if _is_nan(v) else v) for k, v in rec.items()})
    return clean


def fact_pack_to_prompt_json(fact_pack: dict) -> str:
    """Deterministic, sorted JSON so prompts are reproducible and diffable in logs.
    allow_nan=False makes any NaN that slips past the sanitizers above a loud, immediate
    ValueError at prompt-build time instead of a silently malformed prompt sent to the LLM."""
    return json.dumps(fact_pack, indent=2, sort_keys=True, default=str, allow_nan=False)
