from datetime import date
import pandas as pd
from sqlalchemy import select, delete
from sqlalchemy.dialects.sqlite import insert as sqlite_upsert
from sqlalchemy.dialects.postgresql import insert as pg_upsert
from marketpulse.db.engine import get_session, engine
from marketpulse.db.models import (
    Instrument, RawPrice, Metric, RelationshipTest,
    SignalPerformance, MacroEvent, DailyNote, PipelineRun,
)
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def _upsert_builder():
    """Returns the correct upsert() constructor for the active DB dialect."""
    return pg_upsert if engine.dialect.name == "postgresql" else sqlite_upsert


def get_or_create_instrument(code: str, name: str, category: str, source: str, source_ticker: str) -> int:
    with get_session() as session:
        existing = session.execute(
            select(Instrument).where(Instrument.code == code)
        ).scalar_one_or_none()
        if existing:
            return existing.id
        inst = Instrument(code=code, name=name, category=category, source=source, source_ticker=source_ticker)
        session.add(inst)
        session.flush()
        return inst.id


def upsert_raw_prices(instrument_id: int, df: pd.DataFrame) -> int:
    """df must have columns: date, value. Idempotent — safe to re-run for the same range."""
    if df.empty:
        return 0
    upsert = _upsert_builder()
    rows = [
        {"instrument_id": instrument_id, "date": row.date, "value": float(row.value), "is_stale": False}
        for row in df.itertuples(index=False)
    ]
    stmt = upsert(RawPrice).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["instrument_id", "date"],
        set_={"value": stmt.excluded.value, "is_stale": stmt.excluded.is_stale},
    )
    with get_session() as session:
        session.execute(stmt)
    log.info("raw_prices_upserted", instrument_id=instrument_id, rows=len(rows))
    return len(rows)


def get_raw_prices(instrument_code: str, start: date | None = None, end: date | None = None) -> pd.DataFrame:
    query = (
        select(RawPrice.date, RawPrice.value, RawPrice.is_stale)
        .join(Instrument, Instrument.id == RawPrice.instrument_id)
        .where(Instrument.code == instrument_code)
    )
    if start:
        query = query.where(RawPrice.date >= start)
    if end:
        query = query.where(RawPrice.date <= end)
    query = query.order_by(RawPrice.date)
    return pd.read_sql(query, con=engine)


def upsert_metrics(df: pd.DataFrame) -> int:
    """df columns: metric_name, date, value, z_score (z_score may be NaN)."""
    if df.empty:
        return 0
    upsert = _upsert_builder()
    rows = df.where(pd.notnull(df), None).to_dict("records")
    stmt = upsert(Metric).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["metric_name", "date"],
        set_={"value": stmt.excluded.value, "z_score": stmt.excluded.z_score},
    )
    with get_session() as session:
        session.execute(stmt)
    return len(rows)


def get_metric(metric_name: str, start: date | None = None, end: date | None = None) -> pd.DataFrame:
    query = select(Metric.date, Metric.value, Metric.z_score).where(Metric.metric_name == metric_name)
    if start:
        query = query.where(Metric.date >= start)
    if end:
        query = query.where(Metric.date <= end)
    return pd.read_sql(query.order_by(Metric.date), con=engine)


def save_relationship_test(pair_name: str, test_date: date, test_statistic: float,
                            p_value: float, is_cointegrated: bool, rolling_correlation: float | None) -> None:
    with get_session() as session:
        session.add(RelationshipTest(
            pair_name=pair_name, date=test_date, test_statistic=test_statistic,
            p_value=p_value, is_cointegrated=is_cointegrated, rolling_correlation=rolling_correlation,
        ))


def get_latest_relationship_flags(as_of: date) -> pd.DataFrame:
    query = select(RelationshipTest).where(RelationshipTest.date == as_of)
    return pd.read_sql(query, con=engine)


def save_daily_note(note_date: date, note_text: str, confidence_level: str, fact_pack_json: str) -> None:
    upsert = _upsert_builder()
    stmt = upsert(DailyNote).values(
        date=note_date, note_text=note_text, confidence_level=confidence_level, fact_pack_json=fact_pack_json
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["date"],
        set_={"note_text": stmt.excluded.note_text, "confidence_level": stmt.excluded.confidence_level,
              "fact_pack_json": stmt.excluded.fact_pack_json},
    )
    with get_session() as session:
        session.execute(stmt)


def get_daily_note(note_date: date) -> dict | None:
    with get_session() as session:
        note = session.execute(
            select(DailyNote).where(DailyNote.date == note_date)
        ).scalar_one_or_none()
        if not note:
            return None
        return {
            "date": note.date, "note_text": note.note_text,
            "confidence_level": note.confidence_level, "fact_pack_json": note.fact_pack_json,
        }


def log_pipeline_run(stage: str, status: str, detail: str, duration_seconds: float) -> None:
    with get_session() as session:
        session.add(PipelineRun(
            started_at=date.today(), stage=stage, status=status,
            detail=detail, duration_seconds=duration_seconds,
        ))
