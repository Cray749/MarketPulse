"""
Plotly chart builders for the MarketPulse quant panel.

Each function returns a plotly Figure styled to match the dashboard's design tokens
(--ink-elevated background, --signal-lime / --flux-violet / --risk-coral accent colours,
JetBrains Mono for axis tick labels, Inter for everything else).

All input DataFrames are expected with columns [date, value] and optionally [z_score],
matching the shape returned by db.repository.get_metric() and get_raw_prices().
Empty / all-NaN inputs return a placeholder figure (no crash, no silent wrong chart).
"""

from __future__ import annotations

import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots


# ── Design tokens (must stay in sync with theme.py) ─────────────────────────
_INK = "#0B0E14"
_INK_ELEVATED = "#151922"
_PAPER = "#F5F3EC"
_PAPER_DIM = "rgba(245, 243, 236, 0.45)"
_SIGNAL_LIME = "#C6FF3D"
_FLUX_VIOLET = "#8B7FFF"
_RISK_CORAL = "#FF6B5B"
_CALM_TEAL = "#3ECF8E"
_BORDER = "rgba(245, 243, 236, 0.08)"
_FONT_DATA = "JetBrains Mono, monospace"
_FONT_BODY = "Inter, sans-serif"


def _base_layout(title: str, height: int = 320) -> dict:
    """Shared Plotly layout dict that applies the design-token theme to every chart."""
    return dict(
        height=height,
        title=dict(
            text=title,
            font=dict(family=_FONT_DATA, size=12, color=_PAPER_DIM),
            x=0,
            xanchor="left",
            pad=dict(l=4, t=4),
        ),
        paper_bgcolor=_INK_ELEVATED,
        plot_bgcolor=_INK_ELEVATED,
        margin=dict(l=48, r=16, t=40, b=40),
        font=dict(family=_FONT_BODY, color=_PAPER_DIM, size=11),
        xaxis=dict(
            gridcolor=_BORDER,
            linecolor=_BORDER,
            tickfont=dict(family=_FONT_DATA, size=10, color=_PAPER_DIM),
            showgrid=True,
            zeroline=False,
        ),
        yaxis=dict(
            gridcolor=_BORDER,
            linecolor=_BORDER,
            tickfont=dict(family=_FONT_DATA, size=10, color=_PAPER_DIM),
            showgrid=True,
            zeroline=False,
        ),
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            font=dict(family=_FONT_BODY, size=10, color=_PAPER_DIM),
        ),
        hovermode="x unified",
        hoverlabel=dict(
            bgcolor=_INK_ELEVATED,
            font=dict(family=_FONT_BODY, size=11, color=_PAPER),
            bordercolor=_BORDER,
        ),
    )


def _empty_figure(message: str = "No data yet", height: int = 320) -> go.Figure:
    """Returned for empty/unusable inputs — shows a clean placeholder, never crashes."""
    fig = go.Figure()
    fig.update_layout(
        **_base_layout("", height=height),
        annotations=[dict(
            text=message,
            xref="paper", yref="paper",
            x=0.5, y=0.5, showarrow=False,
            font=dict(family=_FONT_BODY, size=13, color=_PAPER_DIM),
        )],
    )
    return fig


def _clean(df: pd.DataFrame | None, value_col: str = "value") -> pd.DataFrame | None:
    """Validates + coerces a metric DataFrame. Returns None if unusable."""
    if df is None or df.empty:
        return None
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df[value_col] = pd.to_numeric(df[value_col], errors="coerce")
    df = df.dropna(subset=["date", value_col]).sort_values("date")
    return df if not df.empty else None


# ── Public chart builders ────────────────────────────────────────────────────

def yield_curve_spreads_chart(
    spread_2s10s: pd.DataFrame | None,
    spread_5s30s: pd.DataFrame | None,
    lookback_days: int = 365,
) -> go.Figure:
    """
    Dual-series line chart of 2s10s and 5s30s yield spreads with a shaded zero-line
    region so inversions (< 0) pop immediately.
    """
    s1 = _clean(spread_2s10s)
    s2 = _clean(spread_5s30s)

    if s1 is None and s2 is None:
        return _empty_figure("Yield spread data not yet loaded")

    fig = go.Figure()

    cutoff = pd.Timestamp.now() - pd.Timedelta(days=lookback_days)

    for df, name, color in [
        (s1, "2s10s Spread", _SIGNAL_LIME),
        (s2, "5s30s Spread", _FLUX_VIOLET),
    ]:
        if df is None:
            continue
        df_cut = df[df["date"] >= cutoff]
        fig.add_trace(go.Scatter(
            x=df_cut["date"],
            y=df_cut["value"],
            name=name,
            mode="lines",
            line=dict(color=color, width=1.8),
            hovertemplate=f"<b>{name}</b>: %{{y:.2f}}%<extra></extra>",
        ))

    # Zero line — inversion alert
    fig.add_hline(
        y=0,
        line=dict(color=_RISK_CORAL, width=1, dash="dot"),
        annotation_text="0 (inversion)",
        annotation_font=dict(family=_FONT_DATA, size=9, color=_RISK_CORAL),
        annotation_position="bottom right",
    )

    fig.update_layout(**_base_layout("YIELD CURVE SPREADS (%)"))
    return fig


def zscore_heatmap_chart(
    metrics: dict[str, pd.DataFrame | None],
    lookback_days: int = 90,
) -> go.Figure:
    """
    Heatmap of rolling z-scores across all metrics for the last `lookback_days`.
    Rows = metrics, columns = dates. Red = high positive z, blue = high negative z,
    white-ish = near zero.

    metrics: {label: DataFrame with [date, value, z_score]}
    """
    cutoff = pd.Timestamp.now() - pd.Timedelta(days=lookback_days)
    rows, labels, dates_union = [], [], None

    for label, df in metrics.items():
        df = _clean(df)
        if df is None or "z_score" not in df.columns:
            continue
        df_z = df[df["date"] >= cutoff][["date", "z_score"]].dropna()
        if df_z.empty:
            continue
        s = df_z.set_index("date")["z_score"].rename(label)
        rows.append(s)
        labels.append(label)
        dates_union = s.index if dates_union is None else dates_union.union(s.index)

    if not rows:
        return _empty_figure("Z-score data not yet available (need ≥60 days of history)")

    matrix = pd.DataFrame(rows).reindex(columns=dates_union).ffill(axis=1).fillna(0)

    fig = go.Figure(go.Heatmap(
        z=matrix.values,
        x=[d.strftime("%b %d") for d in dates_union],
        y=list(matrix.index),
        colorscale=[
            [0.0, _RISK_CORAL],
            [0.35, "rgba(21,25,34,1)"],
            [0.5, _INK_ELEVATED],
            [0.65, "rgba(21,25,34,1)"],
            [1.0, _SIGNAL_LIME],
        ],
        zmid=0,
        zmin=-3,
        zmax=3,
        colorbar=dict(
            title=dict(text="z-score", font=dict(family=_FONT_DATA, size=10, color=_PAPER_DIM)),
            tickfont=dict(family=_FONT_DATA, size=9, color=_PAPER_DIM),
            bgcolor=_INK_ELEVATED,
            outlinewidth=0,
            thickness=10,
        ),
        hovertemplate="<b>%{y}</b> on %{x}<br>z-score: %{z:.2f}<extra></extra>",
    ))

    fig.update_layout(
        **_base_layout("Z-SCORE HEATMAP (last 90 days)", height=280),
        xaxis=dict(
            tickangle=-45,
            tickfont=dict(family=_FONT_DATA, size=8, color=_PAPER_DIM),
            showgrid=False,
            linecolor=_BORDER,
            # Only show every ~10th label to avoid crowding
            nticks=12,
        ),
        yaxis=dict(
            tickfont=dict(family=_FONT_DATA, size=10, color=_PAPER_DIM),
            showgrid=False,
            linecolor=_BORDER,
        ),
    )
    return fig


def volatility_chart(
    usdinr_vol: pd.DataFrame | None,
    us10y_vol: pd.DataFrame | None,
    lookback_days: int = 252,
) -> go.Figure:
    """
    Area chart of USDINR and US10Y rolling volatilities, side-by-side on the same axis.
    """
    v1 = _clean(usdinr_vol)
    v2 = _clean(us10y_vol)

    if v1 is None and v2 is None:
        return _empty_figure("Volatility data not yet loaded")

    cutoff = pd.Timestamp.now() - pd.Timedelta(days=lookback_days)
    fig = go.Figure()

    for df, name, color, fill_color in [
        (v1, "USDINR Vol", _SIGNAL_LIME, "rgba(198,255,61,0.08)"),
        (v2, "US10Y Vol", _FLUX_VIOLET, "rgba(139,127,255,0.08)"),
    ]:
        if df is None:
            continue
        df_cut = df[df["date"] >= cutoff]
        fig.add_trace(go.Scatter(
            x=df_cut["date"],
            y=df_cut["value"],
            name=name,
            mode="lines",
            fill="tozeroy",
            fillcolor=fill_color,
            line=dict(color=color, width=1.6),
            hovertemplate=f"<b>{name}</b>: %{{y:.3f}}<extra></extra>",
        ))

    fig.update_layout(**_base_layout("ROLLING VOLATILITY (annualised)"))
    return fig


def backtest_pnl_chart(signal_df: pd.DataFrame | None) -> go.Figure:
    """
    Cumulative return + drawdown subplots for the 2s10s curve signal backtest.

    signal_df: DataFrame with columns [date, cumulative_return, drawdown, position]
    (the shape returned by signal.backtest.run_backtest / stored in signal_performance).
    """
    if signal_df is None or signal_df.empty:
        return _empty_figure("Backtest not yet run — trigger the pipeline to compute signal performance")

    df = signal_df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").dropna(subset=["cumulative_return"])

    if df.empty:
        return _empty_figure("No backtest data with valid returns")

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        row_heights=[0.65, 0.35],
        vertical_spacing=0.06,
    )

    # Cumulative return line
    fig.add_trace(go.Scatter(
        x=df["date"],
        y=(df["cumulative_return"] * 100),
        name="Cum. Return %",
        mode="lines",
        line=dict(color=_CALM_TEAL, width=2),
        hovertemplate="<b>Return</b>: %{y:.2f}%<extra></extra>",
    ), row=1, col=1)

    # Zero line for reference
    fig.add_hline(y=0, line=dict(color=_BORDER, width=1), row=1, col=1)

    # Drawdown area (always negative — fill towards zero)
    fig.add_trace(go.Scatter(
        x=df["date"],
        y=(df["drawdown"] * 100),
        name="Drawdown %",
        mode="lines",
        fill="tozeroy",
        fillcolor="rgba(255,107,91,0.15)",
        line=dict(color=_RISK_CORAL, width=1.2),
        hovertemplate="<b>Drawdown</b>: %{y:.2f}%<extra></extra>",
    ), row=2, col=1)

    # Position dots on the return chart (tiny markers to show when the signal was active)
    if "position" in df.columns:
        active = df[df["position"] != 0]
        if not active.empty:
            fig.add_trace(go.Scatter(
                x=active["date"],
                y=(active["cumulative_return"] * 100),
                name="Active signal",
                mode="markers",
                marker=dict(size=3, color=_SIGNAL_LIME, opacity=0.6),
                hovertemplate="<b>Position</b>: %{customdata:.0f}<extra></extra>",
                customdata=active["position"],
            ), row=1, col=1)

    layout = _base_layout("2s10s CURVE SIGNAL — CUMULATIVE RETURN & DRAWDOWN", height=380)
    layout["yaxis"] = {**layout["yaxis"], "ticksuffix": "%", "title": dict(
        text="Return", font=dict(family=_FONT_DATA, size=10, color=_PAPER_DIM)
    )}
    layout["yaxis2"] = {
        "gridcolor": _BORDER,
        "linecolor": _BORDER,
        "tickfont": dict(family=_FONT_DATA, size=10, color=_PAPER_DIM),
        "ticksuffix": "%",
        "showgrid": True,
        "zeroline": False,
        "title": dict(text="DD", font=dict(family=_FONT_DATA, size=10, color=_PAPER_DIM)),
    }
    fig.update_layout(**layout)
    return fig


def raw_price_chart(
    prices: dict[str, pd.DataFrame | None],
    lookback_days: int = 180,
    title: str = "RAW PRICES",
) -> go.Figure:
    """
    Generic multi-series line chart for raw instrument prices (yields, FX, commodities).

    prices: {label: DataFrame with [date, value]}
    """
    cutoff = pd.Timestamp.now() - pd.Timedelta(days=lookback_days)
    colours = [_SIGNAL_LIME, _FLUX_VIOLET, _CALM_TEAL, _RISK_CORAL,
               "#F5A623", "#4EC5F1", "#A8FF78"]
    fig = go.Figure()
    has_data = False

    for i, (label, df) in enumerate(prices.items()):
        df = _clean(df)
        if df is None:
            continue
        df_cut = df[df["date"] >= cutoff]
        colour = colours[i % len(colours)]
        fig.add_trace(go.Scatter(
            x=df_cut["date"],
            y=df_cut["value"],
            name=label,
            mode="lines",
            line=dict(color=colour, width=1.6),
            hovertemplate=f"<b>{label}</b>: %{{y:.4f}}<extra></extra>",
        ))
        has_data = True

    if not has_data:
        return _empty_figure(f"{title} — no data yet")

    fig.update_layout(**_base_layout(title))
    return fig
