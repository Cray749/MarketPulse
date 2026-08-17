import math
from marketpulse.dashboard.components.cards import (
    render_instrument_card, render_confidence_pill, render_ai_panel,
    render_relationship_flag, format_relationship_detail,
)


# ---------------------------------------------------------------------------
# XSS defense-in-depth: every dynamic text field must be HTML-escaped before
# it reaches an f-string that becomes raw HTML (see cards.py module docstring).
# ---------------------------------------------------------------------------

def test_instrument_card_escapes_label():
    html_out = render_instrument_card('<script>alert(1)</script>', 0.45, None)
    assert '<script>alert(1)</script>' not in html_out
    assert '&lt;script&gt;' in html_out


def test_ai_panel_escapes_llm_body_text():
    """The one field that's genuinely LLM-authored (post Phase 9 grounding). Even though
    the grounding architecture already constrains what the model can say, this must be
    neutralized as defense in depth."""
    malicious = "The spread moved. <img src=x onerror=alert(1)>"
    html_out = render_ai_panel("Answer", malicious, "high")
    assert "<img src=x onerror=alert(1)>" not in html_out
    assert "&lt;img" in html_out


def test_ai_panel_preserves_newlines_as_br_not_raw_html():
    html_out = render_ai_panel("Note", "Line one.\nLine two.", "medium")
    assert "Line one.<br>Line two." in html_out
    # no other raw tags should have been introduced by the newline conversion
    assert "<br><br><br>" not in html_out


def test_relationship_flag_escapes_pair_name_and_detail():
    html_out = render_relationship_flag('<b>2s10s</b>', True, '<script>x</script>')
    assert "<b>2s10s</b>" not in html_out
    assert "<script>x</script>" not in html_out


# ---------------------------------------------------------------------------
# Confidence pill: must always resolve to a known class, never echo arbitrary
# input straight into a CSS class name (which would be an injection vector
# via `mp-confidence--{level}`).
# ---------------------------------------------------------------------------

def test_confidence_pill_clamps_unknown_level_to_low():
    html_out = render_confidence_pill("n/a")
    assert "mp-confidence--low" in html_out
    assert "mp-confidence--n/a" not in html_out


def test_confidence_pill_rejects_injected_class_name():
    html_out = render_confidence_pill('high"><script>alert(1)</script>')
    assert "<script>" not in html_out
    assert "mp-confidence--low" in html_out


# ---------------------------------------------------------------------------
# NaN-safety: a NaN/None metric value must render a clean placeholder, never a
# literal "nan" leaking into the UI (see grounding.py's Phase 9 NaN-safety fix
# for the same class of bug on the data layer).
# ---------------------------------------------------------------------------

def test_instrument_card_handles_nan_value_with_placeholder():
    html_out = render_instrument_card("2s10s SPREAD", float("nan"), None)
    assert "nan" not in html_out.lower()
    assert "—" in html_out


def test_instrument_card_handles_none_value_with_placeholder():
    html_out = render_instrument_card("2s10s SPREAD", None, None)
    assert "—" in html_out


def test_instrument_card_ignores_nan_delta_but_keeps_value():
    html_out = render_instrument_card("2s10s SPREAD", 0.45, float("nan"))
    assert "mp-card__delta" not in html_out
    assert "0.45" in html_out


def test_instrument_card_initial_text_is_correct_value_not_zero():
    """The count-up animation must be progressive enhancement, not the only source of
    truth (see theme.py's COUNT_UP_ANIMATOR_HTML docstring): if the JS never runs, the
    server-rendered text content must already be the correct final value."""
    html_out = render_instrument_card("2s10s SPREAD", 0.4567, None, decimals=2, suffix="%")
    assert '>0.46%</div>' in html_out
    assert 'data-target="0.4567"' in html_out


def test_format_relationship_detail_handles_nan_correlation():
    detail = format_relationship_detail(0.012, float("nan"))
    assert detail == "p=0.012, corr=n/a"


def test_format_relationship_detail_handles_none_correlation():
    detail = format_relationship_detail(0.012, None)
    assert detail == "p=0.012, corr=n/a"


def test_format_relationship_detail_formats_real_correlation():
    detail = format_relationship_detail(0.012, 0.873456)
    assert detail == "p=0.012, corr=0.873"
