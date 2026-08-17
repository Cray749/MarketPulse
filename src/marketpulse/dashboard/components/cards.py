"""
Reusable HTML fragment builders for the MarketPulse dashboard.

Every function below embeds dynamic text into an f-string that becomes raw HTML rendered
via `st.markdown(..., unsafe_allow_html=True)`. That combination is exactly how XSS bugs
happen in Streamlit apps, so the rule enforced in every function here is: **all dynamic
text is passed through `html.escape()` before it touches an HTML string.** This holds even
for values that come from our own registry or Python computations today — treating all
interpolated text as untrusted is the correct default habit, and it's what makes it safe
to later plug in a field that *does* come from less-trusted input without re-auditing
every call site.

The one exception, by design, is `body_text` in `render_ai_panel`: it's LLM output. Phase 9's
grounding architecture already constrains what the model can say, but this is defense in
depth — even if a model ever emitted literal `<script>` tags, `html.escape()` neutralizes
them into inert text before they reach the page.
"""
import html
import math


def _is_finite_number(x) -> bool:
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def render_instrument_card(label: str, value: float, delta: float | None, decimals: int = 2, suffix: str = "") -> str:
    """label and any text fields are HTML-escaped — even though these come from our own registry
    today, treating all interpolated text as untrusted is the correct default habit.

    The count-up target element's initial text content is the real formatted value, not a
    placeholder "0" — see theme.py's COUNT_UP_ANIMATOR_HTML docstring for why: if the
    animation script never runs for any reason, this card must still show the correct
    number, not zero.
    """
    safe_label = html.escape(str(label))
    safe_suffix = html.escape(str(suffix))

    if not _is_finite_number(value):
        # NaN/inf/None would otherwise render as the literal text "nan" — show a clean
        # placeholder instead of leaking a Python float repr into the UI.
        return f"""
    <div class="mp-card">
        <div class="mp-card__label">{safe_label}</div>
        <div class="mp-card__value">—</div>
    </div>
    """

    value = float(value)
    delta_html = ""
    if delta is not None and _is_finite_number(delta):
        direction = "up" if delta >= 0 else "down"
        arrow = "▲" if delta >= 0 else "▼"
        delta_html = f'<div class="mp-card__delta mp-card__delta--{direction}">{arrow} {abs(delta):.{decimals}f}{safe_suffix}</div>'

    return f"""
    <div class="mp-card">
        <div class="mp-card__label">{safe_label}</div>
        <div class="mp-card__value mp-countup" data-target="{value}" data-decimals="{decimals}" data-suffix="{safe_suffix}">{value:.{decimals}f}{safe_suffix}</div>
        {delta_html}
    </div>
    """


def render_confidence_pill(level: str) -> str:
    level = level if level in ("high", "medium", "low") else "low"
    return f"""
    <span class="mp-confidence mp-confidence--{level}">
        <span class="mp-confidence__bar"></span>
        {level.upper()} CONFIDENCE
    </span>
    """


def render_ai_panel(label: str, body_text: str, confidence: str) -> str:
    """body_text is HTML-escaped, then we allow only newline->br — never raw HTML from the LLM."""
    safe_body = html.escape(str(body_text)).replace("\n", "<br>")
    pill = render_confidence_pill(confidence)
    return f"""
    <div class="mp-ai-panel">
        <div class="mp-ai-panel__label">✨ {html.escape(str(label))} {pill}</div>
        <div>{safe_body}</div>
    </div>
    """


def render_relationship_flag(pair_name: str, is_breakdown: bool, detail: str) -> str:
    css_class = "breakdown" if is_breakdown else "stable"
    icon = "⚠" if is_breakdown else "✓"
    text = f"{html.escape(str(pair_name))}: {html.escape(str(detail))}"
    return f'<div class="mp-flag mp-flag--{css_class}">{icon} {text}</div>'


def format_relationship_detail(p_value: float, rolling_correlation: float | None) -> str:
    """Builds the human-readable detail string for a relationship-test row, with an
    explicit N/A for missing/NaN rolling correlation (pairs still warming up their rolling
    window) instead of letting Python's `nan`/`None` reprs leak into the UI verbatim."""
    p_str = f"{p_value:.3f}" if _is_finite_number(p_value) else "n/a"
    corr_str = f"{float(rolling_correlation):.3f}" if _is_finite_number(rolling_correlation) else "n/a"
    return f"p={p_str}, corr={corr_str}"
