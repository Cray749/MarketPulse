import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import streamlit as st
import streamlit.components.v1 as components
from datetime import date, timedelta
from marketpulse.logging_setup import configure_logging, get_logger
from marketpulse.db.engine import init_db
from marketpulse.dashboard.theme import inject_theme, count_up_animator_html
from marketpulse.dashboard.components.cards import (
    render_instrument_card, render_ai_panel, render_relationship_flag, format_relationship_detail,
)
from marketpulse.dashboard.components.charts import (
    yield_curve_spreads_chart,
    zscore_heatmap_chart,
    volatility_chart,
    backtest_pnl_chart,
    raw_price_chart,
)
from marketpulse.db.repository import (
    get_metric, get_daily_note, get_latest_relationship_flags, get_raw_prices,
)
from marketpulse.llm.factory import get_llm_provider
from marketpulse.llm.qa_engine import answer_question
from marketpulse.llm.note_generator import generate_daily_note
from marketpulse.signal.strategy import zscore_curve_signal
from marketpulse.signal.backtest import run_backtest, summarize_backtest
from marketpulse.analytics.spreads import yield_spread

st.set_page_config(page_title="MarketPulse", page_icon="◆", layout="wide")
configure_logging()
log = get_logger(__name__)
init_db()


def _llm_unavailable_message() -> str:
    """User-facing failure message, tailored to whichever LLM_PROVIDER is configured —
    telling a Groq deployment to run `ollama serve` (or vice versa) would just confuse
    whoever's looking at the live app."""
    from marketpulse.config import settings
    if settings.llm_provider == "groq":
        return (
            "Couldn't reach the AI provider right now — this could be a missing/invalid "
            "GROQ_API_KEY or a temporary rate limit on Groq's free tier. Try again shortly."
        )
    return (
        "Couldn't generate the note right now — the local LLM (Ollama) may not be "
        "running. Start it with `ollama serve` and try again."
    )


def _load_backtest_data():
    """Compute the 2s10s backtest on-the-fly from stored raw prices.
    Returns (backtest_df, summary_dict) or (None, None) if insufficient data."""
    try:
        us2y = get_raw_prices("US2Y")
        us10y = get_raw_prices("US10Y")
        if us2y.empty or us10y.empty:
            return None, None

        us2y_s = us2y.set_index("date")["value"]
        us10y_s = us10y.set_index("date")["value"]

        spread = yield_spread(us2y_s, us10y_s)
        if len(spread.dropna()) < 252:
            return None, None

        position = zscore_curve_signal(spread, window=252)
        bt_df = run_backtest(spread, position)
        bt_df["date"] = bt_df["date"] if "date" in bt_df.columns else bt_df.index
        summary = summarize_backtest(bt_df)
        return bt_df, summary
    except Exception as e:
        log.warning("backtest_chart_failed", error=str(e))
        return None, None


# ══════════════════════════════════════════════════════════════════════════════
# Page render
# ══════════════════════════════════════════════════════════════════════════════

st.markdown(inject_theme(), unsafe_allow_html=True)

st.markdown(
    '<div style="font-family: var(--font-data); font-size: 22px; font-weight: 800; '
    'letter-spacing: -0.02em; margin-bottom: 4px;">◆ MARKETPULSE</div>'
    '<div style="font-family: var(--font-body); color: rgba(245,243,236,0.5); font-size: 13px; margin-bottom: 24px;">'
    'Fixed income &amp; FX research, computed and reasoned — not guessed.</div>',
    unsafe_allow_html=True,
)

# ── Instrument ticker row ────────────────────────────────────────────────────
st.markdown('<div class="mp-section-header">Today\'s Levels</div>', unsafe_allow_html=True)
cols = st.columns(4)
metric_specs = [
    ("2s10s SPREAD", "2s10s_spread", "%"),
    ("5s30s SPREAD", "5s30s_spread", "%"),
    ("USDINR VOL", "usdinr_volatility", "%"),
    ("US10Y VOL", "us10y_volatility", "%"),
]
for col, (label, metric_name, suffix) in zip(cols, metric_specs):
    try:
        df = get_metric(metric_name)
    except Exception:
        log.exception("metric_fetch_failed", metric=metric_name)
        df = None
    with col:
        if df is None or df.empty:
            st.markdown(render_instrument_card(label, float("nan"), None), unsafe_allow_html=True)
        else:
            latest = df.iloc[-1]
            prior = df.iloc[-2] if len(df) > 1 else latest
            delta = float(latest["value"] - prior["value"])
            st.markdown(render_instrument_card(label, float(latest["value"]), delta, suffix=suffix),
                        unsafe_allow_html=True)

# Drives the on-load/on-refresh count-up. Lives in its own iframe (see theme.py for why);
# height=0 keeps it visually invisible while still executing.
components.html(count_up_animator_html(), height=0)

# ── Daily AI note ────────────────────────────────────────────────────────────
st.markdown('<div class="mp-section-header">Today\'s Research Note</div>', unsafe_allow_html=True)
note = get_daily_note(date.today())
if note:
    st.markdown(render_ai_panel("Generated Daily Note", note["note_text"], note["confidence_level"]),
                unsafe_allow_html=True)
else:
    st.info("No note generated yet for today.")
    # The manual's own placeholder text says "trigger it manually" — Phase 12's scheduler
    # doesn't exist yet, so without this button the note panel would just stay empty
    # indefinitely in any demo/manual run of the dashboard. Wired directly to Phase 9's
    # generate_daily_note(), no new architecture invented here.
    if st.button("Generate today's note", type="primary"):
        with st.spinner("Reading today's fact pack and writing the note..."):
            try:
                provider = get_llm_provider()
                result = generate_daily_note(date.today(), provider)
                st.session_state["_last_note_confidence"] = result["confidence"]
                st.rerun()
            except Exception as e:
                # generate_daily_note() calls provider.generate() (already retried internally
                # by the active adapter) and lets failures propagate — a down/unreachable
                # Ollama daemon, a missing/invalid GROQ_API_KEY, or a Groq rate-limit exhaustion
                # must never crash the whole dashboard with a raw traceback, so we catch broadly
                # here at the UI boundary and show a message tailored to the active provider.
                log.error("note_generation_failed_in_ui", error=str(e))
                st.error(_llm_unavailable_message())

# ── Relationship flags ───────────────────────────────────────────────────────
st.markdown('<div class="mp-section-header">Relationship Monitor</div>', unsafe_allow_html=True)
try:
    flags_df = get_latest_relationship_flags(date.today())
except Exception:
    log.exception("relationship_flags_fetch_failed")
    flags_df = None

if flags_df is None or flags_df.empty:
    st.caption("No relationship tests recorded for today yet.")
else:
    flags_html = ""
    for _, row in flags_df.iterrows():
        is_breakdown = not bool(row["is_cointegrated"])
        detail = format_relationship_detail(row["p_value"], row.get("rolling_correlation"))
        flags_html += render_relationship_flag(row["pair_name"], is_breakdown, detail)
    st.markdown(flags_html, unsafe_allow_html=True)

# ════════════════════════════════════════════════════════════════════════════
# ── Quant Charts Panel ───────────────────────────────────────────────────────
# Gap filled: the manual's 10.1 design narrative describes "charts and quant panels
# below in a two-column layout" but 10.5's code block never implements this.
# Built here with Plotly (already a declared dependency) using the same design tokens.
# ════════════════════════════════════════════════════════════════════════════
st.markdown('<div class="mp-section-header">Quant Charts</div>', unsafe_allow_html=True)

# Load all metric data once (re-used across multiple charts)
try:
    df_2s10s = get_metric("2s10s_spread")
    df_5s30s = get_metric("5s30s_spread")
    df_usdinr_vol = get_metric("usdinr_volatility")
    df_us10y_vol = get_metric("us10y_volatility")
except Exception as e:
    log.warning("chart_data_fetch_failed", error=str(e))
    df_2s10s = df_5s30s = df_usdinr_vol = df_us10y_vol = None

# Row 1: Yield curve spreads (left) + Z-score heatmap (right)
chart_col1, chart_col2 = st.columns([1.1, 0.9])

with chart_col1:
    fig_spreads = yield_curve_spreads_chart(df_2s10s, df_5s30s, lookback_days=365)
    st.plotly_chart(fig_spreads, use_container_width=True, config={"displayModeBar": False})

with chart_col2:
    fig_heatmap = zscore_heatmap_chart({
        "2s10s Spread": df_2s10s,
        "5s30s Spread": df_5s30s,
        "USDINR Vol": df_usdinr_vol,
        "US10Y Vol": df_us10y_vol,
    }, lookback_days=90)
    st.plotly_chart(fig_heatmap, use_container_width=True, config={"displayModeBar": False})

# Row 2: Volatility (left) + Backtest P&L (right)
chart_col3, chart_col4 = st.columns(2)

with chart_col3:
    fig_vol = volatility_chart(df_usdinr_vol, df_us10y_vol, lookback_days=252)
    st.plotly_chart(fig_vol, use_container_width=True, config={"displayModeBar": False})

with chart_col4:
    with st.spinner("Computing 2s10s signal backtest..."):
        bt_df, bt_summary = _load_backtest_data()
    fig_bt = backtest_pnl_chart(bt_df)
    st.plotly_chart(fig_bt, use_container_width=True, config={"displayModeBar": False})
    if bt_summary:
        # Inline summary stats below the chart — plain prose, no new UI components needed
        ret_pct = bt_summary["total_return"] * 100
        dd_pct = bt_summary["max_drawdown"] * 100
        sharpe = bt_summary.get("average_rolling_sharpe")
        n_trades = bt_summary.get("n_position_changes", "n/a")
        sharpe_str = f"{sharpe:.2f}" if sharpe is not None else "n/a"
        st.markdown(
            f'<div style="font-family: var(--font-data); font-size: 11px; '
            f'color: rgba(245,243,236,0.45); margin-top: -8px; padding-left: 4px;">'
            f'Total return: {ret_pct:+.2f}%  ·  Max DD: {dd_pct:.2f}%  ·  '
            f'Avg Sharpe: {sharpe_str}  ·  Position changes: {n_trades}'
            f'<br><span style="font-size: 10px;">Spread-level P&L proxy · '
            f'lagged position (no lookahead) · 1bp transaction cost · not a fully margined backtest</span></div>',
            unsafe_allow_html=True,
        )

# Row 3: Raw prices — US yields (left) + FX/Commodities (right)
chart_col5, chart_col6 = st.columns(2)

with chart_col5:
    try:
        raw_us2y = get_raw_prices("US2Y")
        raw_us5y = get_raw_prices("US5Y")
        raw_us10y = get_raw_prices("US10Y")
        raw_us30y = get_raw_prices("US30Y")
    except Exception:
        raw_us2y = raw_us5y = raw_us10y = raw_us30y = None
    fig_yields = raw_price_chart(
        {"US2Y": raw_us2y, "US5Y": raw_us5y, "US10Y": raw_us10y, "US30Y": raw_us30y},
        lookback_days=180,
        title="US TREASURY YIELDS (%)",
    )
    st.plotly_chart(fig_yields, use_container_width=True, config={"displayModeBar": False})

with chart_col6:
    try:
        raw_usdinr = get_raw_prices("USDINR")
        raw_wti = get_raw_prices("WTI")
        raw_gold = get_raw_prices("GOLD")
    except Exception:
        raw_usdinr = raw_wti = raw_gold = None
    fig_fx = raw_price_chart(
        {"USDINR": raw_usdinr, "WTI Crude": raw_wti, "Gold": raw_gold},
        lookback_days=180,
        title="FX & COMMODITIES",
    )
    st.plotly_chart(fig_fx, use_container_width=True, config={"displayModeBar": False})

# ── Chat panel (Q&A) ─────────────────────────────────────────────────────────
st.markdown('<div class="mp-section-header">Ask MarketPulse</div>', unsafe_allow_html=True)
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

for turn in st.session_state.chat_history:
    with st.chat_message(turn["role"]):
        if turn["role"] == "assistant":
            st.markdown(render_ai_panel("Answer", turn["content"], turn.get("confidence", "low")),
                        unsafe_allow_html=True)
        else:
            st.markdown(turn["content"])  # safe rendering — user's own question, no unsafe_allow_html

user_question = st.chat_input("Ask about a spread, correlation, or signal...")
if user_question:
    st.session_state.chat_history.append({"role": "user", "content": user_question})
    with st.spinner("Reasoning over the data..."):
        try:
            provider = get_llm_provider()
            result = answer_question(user_question, provider)
            st.session_state.chat_history.append({
                "role": "assistant", "content": result["answer"], "confidence": result["confidence"],
            })
        except Exception as e:
            # answer_question() only ever reaches the LLM after the whitelist match — this
            # catches a down/unreachable Ollama daemon, a Groq config/auth error, or a
            # rate-limit exhaustion (provider.generate() propagates after its own internal
            # retries), not a data-layer failure, and fails safe with a visible chat bubble
            # instead of an unhandled exception page.
            log.error("qa_failed_in_ui", error=str(e))
            st.session_state.chat_history.append({
                "role": "assistant",
                "content": _llm_unavailable_message(),
                "confidence": "n/a",
            })
    st.rerun()
