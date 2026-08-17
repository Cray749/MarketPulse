"""
Theme injection for the MarketPulse dashboard — "Terminal, not Template."

Design tokens: --ink (near-black base), --paper (warm off-white), --signal-lime (the one
loud accent, reserved for "this moved / this is live"), --flux-violet (secondary accent,
used ONLY for AI/LLM-generated content so users learn "violet = the model said this"),
--risk-coral (negative/risk-off), --calm-teal (positive/risk-on). Numbers render in
JetBrains Mono everywhere (data reads as data, not prose); sentences render in Inter.
"""

DESIGN_TOKENS_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700;800&family=Inter:wght@400;500;600;700&display=swap');

:root {
    --ink: #0B0E14;
    --ink-elevated: #151922;
    --paper: #F5F3EC;
    --signal-lime: #C6FF3D;
    --flux-violet: #8B7FFF;
    --flux-violet-dim: rgba(139, 127, 255, 0.12);
    --risk-coral: #FF6B5B;
    --calm-teal: #3ECF8E;
    --border-subtle: rgba(245, 243, 236, 0.08);
    --font-data: 'JetBrains Mono', monospace;
    --font-body: 'Inter', sans-serif;
}

/* Kill Streamlit chrome */
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding-top: 1.5rem; max-width: 1400px; }

html, body, [class*="css"] { font-family: var(--font-body); }

/* ---------- Instrument ticker cards ---------- */
.mp-card {
    background: var(--ink-elevated);
    border: 1px solid var(--border-subtle);
    border-radius: 14px;
    padding: 16px 18px;
    transition: transform 0.18s ease, border-color 0.18s ease;
}
.mp-card:hover {
    transform: translateY(-3px);
    border-color: rgba(198, 255, 61, 0.35);
}
.mp-card__label {
    font-family: var(--font-body);
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: rgba(245, 243, 236, 0.55);
}
.mp-card__value {
    font-family: var(--font-data);
    font-size: 28px;
    font-weight: 700;
    margin-top: 4px;
    color: var(--paper);
}
.mp-card__delta {
    font-family: var(--font-data);
    font-size: 13px;
    font-weight: 500;
    margin-top: 2px;
}
.mp-card__delta--up { color: var(--calm-teal); }
.mp-card__delta--down { color: var(--risk-coral); }

/* ---------- AI-generated content panel (violet = "the model said this") ---------- */
.mp-ai-panel {
    background: var(--flux-violet-dim);
    border: 1px solid rgba(139, 127, 255, 0.3);
    border-left: 3px solid var(--flux-violet);
    border-radius: 12px;
    padding: 20px 22px;
    font-family: var(--font-body);
    line-height: 1.6;
    color: var(--paper);
}
.mp-ai-panel__label {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--flux-violet);
    margin-bottom: 10px;
}

/* ---------- Confidence pill (the signature element) ---------- */
.mp-confidence {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-family: var(--font-data);
    font-size: 11px;
    font-weight: 600;
    padding: 3px 10px 3px 8px;
    border-radius: 999px;
    background: rgba(245, 243, 236, 0.06);
}
.mp-confidence__bar {
    width: 28px;
    height: 5px;
    border-radius: 3px;
    background: rgba(245, 243, 236, 0.15);
    position: relative;
    overflow: hidden;
}
.mp-confidence__bar::after {
    content: '';
    position: absolute;
    left: 0; top: 0; bottom: 0;
    border-radius: 3px;
    animation: mp-fill 0.6s ease-out forwards;
}
.mp-confidence--high .mp-confidence__bar::after { width: 100%; background: var(--signal-lime); }
.mp-confidence--medium .mp-confidence__bar::after { width: 60%; background: var(--flux-violet); }
.mp-confidence--low .mp-confidence__bar::after { width: 25%; background: var(--risk-coral); }
@keyframes mp-fill { from { width: 0; } }

/* ---------- Relationship-flag banner ---------- */
.mp-flag {
    border-radius: 10px;
    padding: 12px 16px;
    font-family: var(--font-body);
    font-size: 14px;
    display: flex;
    align-items: center;
    gap: 10px;
    border: 1px solid;
    margin-bottom: 8px;
}
.mp-flag--breakdown { background: rgba(255, 107, 91, 0.08); border-color: rgba(255, 107, 91, 0.3); color: var(--risk-coral); }
.mp-flag--stable { background: rgba(62, 207, 142, 0.08); border-color: rgba(62, 207, 142, 0.3); color: var(--calm-teal); }

/* ---------- Section headers ---------- */
.mp-section-header {
    font-family: var(--font-data);
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: rgba(245, 243, 236, 0.5);
    border-bottom: 1px solid var(--border-subtle);
    padding-bottom: 8px;
    margin: 28px 0 14px 0;
}
</style>
"""


def inject_theme() -> str:
    """Call once at the top of the Streamlit app:
    st.markdown(inject_theme(), unsafe_allow_html=True)

    CSS-only — deliberately does NOT include the count-up <script> the manual originally
    bundled in here (see `count_up_animator_html()` below for why that has to live
    somewhere else). Style rules inserted via unsafe_allow_html DO take effect — browsers
    only special-case <script> tags injected via innerHTML/dangerouslySetInnerHTML,
    not <style> tags — so this part of the manual's approach is fine as-is.
    """
    return DESIGN_TOKENS_CSS


# ---------------------------------------------------------------------------
# Count-up animation
# ---------------------------------------------------------------------------
# DEVIATION FROM THE MANUAL (documented, not a silent "fix back to broken"):
#
# The manual's original COUNT_UP_JS was a <script> tag bundled inside the same string
# passed to `st.markdown(..., unsafe_allow_html=True)`. That never actually runs: Streamlit's
# frontend renders unsafe_allow_html content via React's dangerouslySetInnerHTML, and browsers
# deliberately do not execute <script> tags inserted that way (a script inserted via innerHTML
# is inert by spec — this is standard DOM behavior, not a Streamlit bug). The manual's own
# verification step ("numbers count up on load") would silently fail — every card would be
# stuck showing "0" forever, which is worse than no animation, since it would look like every
# metric is reading zero.
#
# Fix: the JS instead ships inside `st.components.v1.html()`, which renders in a same-origin
# iframe via `srcdoc` — scripts in `srcdoc` content run normally. Because the numbers it needs
# to animate live in the *parent* Streamlit document (not the iframe), the script reaches out
# via `window.parent.document`, which same-origin policy permits here. This is a standard,
# widely-used pattern for driving DOM effects in the main Streamlit page from a components.html
# call, not a novel hack.
#
# Second fix, for safety: the manual's card markup rendered a literal text node "0" and relied
# entirely on the script to fill in the real number. If the script ever fails to run for any
# reason (embedding context, browser quirk, a future Streamlit sandboxing change), that design
# would leave every card permanently showing "0.00%" — wrong data presented as real data, which
# is a correctness problem, not just a missing animation. `components/cards.py` (this phase)
# instead renders the *correct final value* as the initial text content. The animator below
# only resets an element to "0" at the instant it successfully starts animating it, so the
# worst-case fallback (script blocked) is "no animation, correct number" rather than
# "no animation, wrong number."
COUNT_UP_ANIMATOR_HTML = """
<script>
(function () {
    function mpCountUp() {
        try {
            var doc = window.parent.document;
        } catch (e) {
            return; // cross-origin or embedding context blocks parent access — fail silent, values already correct
        }
        var nodes = doc.querySelectorAll('.mp-countup:not([data-mp-counted="1"])');
        nodes.forEach(function (el) {
            el.setAttribute('data-mp-counted', '1');
            var target = parseFloat(el.dataset.target);
            if (isNaN(target)) return;
            var decimals = parseInt(el.dataset.decimals || '2', 10);
            var suffix = el.dataset.suffix || '';
            var duration = 700;
            var start = null;
            el.textContent = (0).toFixed(decimals) + suffix; // only zero out once we're actually about to animate
            function tick(ts) {
                if (start === null) start = ts;
                var progress = Math.min((ts - start) / duration, 1);
                var eased = 1 - Math.pow(1 - progress, 3);
                var current = target * eased;
                el.textContent = current.toFixed(decimals) + suffix;
                if (progress < 1) window.requestAnimationFrame(tick);
                else el.textContent = target.toFixed(decimals) + suffix; // land exactly on target, no float drift
            }
            window.requestAnimationFrame(tick);
        });
    }
    // Streamlit re-renders the parent page on every interaction/rerun without reloading this
    // iframe, so new .mp-countup nodes can appear at any time — poll briefly rather than
    // relying on a single DOMContentLoaded pass.
    mpCountUp();
    setInterval(mpCountUp, 400);
})();
</script>
"""


def count_up_animator_html() -> str:
    """Returns the HTML/JS to pass to st.components.v1.html(..., height=0), once per page
    render. Call this AFTER the elements with class `mp-countup` have already been written
    to the page with st.markdown, so the very first poll has something to find (though the
    400ms interval means a slightly later call would still self-heal within one tick)."""
    return COUNT_UP_ANIMATOR_HTML
