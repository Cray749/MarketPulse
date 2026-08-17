from datetime import date
from sqlalchemy import (
    String, Float, Date, Boolean, ForeignKey, Text, UniqueConstraint, Index
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Instrument(Base):
    __tablename__ = "instruments"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)   # e.g. 'US10Y'
    name: Mapped[str] = mapped_column(String(128))
    category: Mapped[str] = mapped_column(String(16))   # 'yield' | 'fx' | 'commodity'
    source: Mapped[str] = mapped_column(String(16))      # 'FRED' | 'YFINANCE'
    source_ticker: Mapped[str] = mapped_column(String(64))  # the raw ticker at the source

    raw_prices: Mapped[list["RawPrice"]] = relationship(back_populates="instrument")


class RawPrice(Base):
    __tablename__ = "raw_prices"
    __table_args__ = (
        UniqueConstraint("instrument_id", "date", name="uq_raw_price_instrument_date"),
        Index("ix_raw_prices_instrument_date", "instrument_id", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    date: Mapped[date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Float)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False)   # set by data-quality checks

    instrument: Mapped["Instrument"] = relationship(back_populates="raw_prices")


class Metric(Base):
    __tablename__ = "metrics"
    __table_args__ = (
        UniqueConstraint("metric_name", "date", name="uq_metric_name_date"),
        Index("ix_metrics_name_date", "metric_name", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    metric_name: Mapped[str] = mapped_column(String(64))   # '2s10s_spread', 'pca_slope_factor'
    date: Mapped[date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Float)
    z_score: Mapped[float | None] = mapped_column(Float, nullable=True)


class RelationshipTest(Base):
    __tablename__ = "relationship_tests"
    __table_args__ = (
        Index("ix_relationship_tests_pair_date", "pair_name", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    pair_name: Mapped[str] = mapped_column(String(64))   # 'US10Y_IN10Y'
    date: Mapped[date] = mapped_column(Date)
    test_statistic: Mapped[float] = mapped_column(Float)
    p_value: Mapped[float] = mapped_column(Float)
    is_cointegrated: Mapped[bool] = mapped_column(Boolean)
    rolling_correlation: Mapped[float | None] = mapped_column(Float, nullable=True)


class SignalPerformance(Base):
    __tablename__ = "signal_performance"
    __table_args__ = (
        UniqueConstraint("strategy_name", "date", name="uq_signal_strategy_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    strategy_name: Mapped[str] = mapped_column(String(64))
    date: Mapped[date] = mapped_column(Date)
    position: Mapped[float] = mapped_column(Float)
    daily_return: Mapped[float] = mapped_column(Float)
    cumulative_return: Mapped[float] = mapped_column(Float)
    rolling_sharpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    drawdown: Mapped[float] = mapped_column(Float)


class MacroEvent(Base):
    __tablename__ = "macro_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    event_name: Mapped[str] = mapped_column(String(128))
    region: Mapped[str] = mapped_column(String(16))


class DailyNote(Base):
    __tablename__ = "daily_notes"
    __table_args__ = (UniqueConstraint("date", name="uq_daily_note_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date)
    note_text: Mapped[str] = mapped_column(Text)
    confidence_level: Mapped[str] = mapped_column(String(8))   # 'high' | 'medium' | 'low'
    fact_pack_json: Mapped[str] = mapped_column(Text)  # exact numbers the LLM was given — audit trail


class PipelineRun(Base):
    """Engineering-rigor table: every pipeline execution logged here, queryable."""
    __tablename__ = "pipeline_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[date] = mapped_column(Date)
    stage: Mapped[str] = mapped_column(String(32))   # 'ingestion' | 'etl' | 'analytics' | ...
    status: Mapped[str] = mapped_column(String(16))  # 'success' | 'failed' | 'partial'
    detail: Mapped[str] = mapped_column(Text)
    duration_seconds: Mapped[float] = mapped_column(Float)
