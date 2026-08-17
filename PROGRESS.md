# MarketPulse — Build Progress

## Status: Phases 1–12 complete and verified (92/92 tests passing)

Built against `MarketPulse_Production_Build_Manual.md`. Each container session
starts empty, so Phases 1–5 were faithfully reconstructed from the manual
before Phases 6, 7, and 8 were built new on top.

## To resume in a new session
1. Upload this whole folder + the original build manual.
2. Say: "Continue from Phase 13" (there is no Phase 13 in the manual — all 12
   phases are complete; further work would be enhancements beyond the manual).
3. Point Claude at this PROGRESS.md so it knows what's already done and
   what deviations from the manual were made (see below) — don't let it
   redo earlier phases from scratch or silently "fix" the deviations back to
   the buggy/incomplete original.

## Setup to run locally
```bash
cd marketpulse
uv sync --all-extras          # or: pip install -e ".[dev]"
cp .env.example .env
# edit .env:
#   - add a real FRED_API_KEY (free at https://fred.stlouisfed.org/docs/api/api_key.html)
#   - choose LLM_PROVIDER=ollama (local, free, private) or LLM_PROVIDER=groq (hosted,
#     free tier, no local model — needs a free key from https://console.groq.com/keys)
uv run pytest tests/ -v       # expect 92 passed
uv run streamlit run src/marketpulse/dashboard/app.py   # open http://localhost:8501
# If LLM_PROVIDER=ollama: run `ollama serve` in another terminal first, with a model
# pulled (e.g. `ollama pull llama3.1:8b-instruct-q4_K_M`). Without it, the dashboard
# still loads fine — the note/chat panels show a friendly "Ollama isn't running"
# message instead of crashing. If LLM_PROVIDER=groq, no local process is needed.
```

## Deploying for free (live link, $0/month)
See `DEPLOY_FREE.md` for the complete step-by-step guide: Groq (free LLM API) +
Neon (free Postgres) + Streamlit Community Cloud (free hosting) + GitHub Actions
(free scheduler replacement). This is the path actually built and verified in
Phase 12 — see that section below for what was built, why, and how it was tested.

For a self-hosted alternative with local Ollama (needs a paid VPS with 8GB+ RAM —
no free tier can run Ollama), `Dockerfile` and `docker-compose.yml` implement the
manual's main Phase 12 path instead. Not currently deployed; kept in the repo for
if/when always-on hosting becomes worth the ~$5-6/mo.

## Deviations from the manual's literal text (bug fixes, documented inline in code)

1. **`quant/cointegration.py`** — the manual names the function `test_cointegration()`.
   Because it starts with `test_` and the test file imports it, pytest auto-collects
   it as a test and errors trying to treat `series_a`/`series_b` as fixtures.
   **Fixed:** renamed to `run_cointegration_test()`. Updated the one call site in
   `tests/unit/test_quant.py`. **Not yet updated:** Phases 11 and 12 of the manual
   also reference the old name `test_cointegration` — when building those phases,
   use `run_cointegration_test` instead.

2. **`quant/var.py` — `historical_var()`** — the manual uses `np.percentile()` with
   default linear interpolation. On small samples with one dominant tail observation,
   linear interpolation lands *inside* the second-worst cluster instead of at the
   real tail loss, understating VaR (manual's own test failed: expected ~$50,000,
   got -$9,400). **Fixed:** switched to `np.percentile(..., method="lower")`, which
   always resolves to an actually-observed return — never less conservative than the
   nearest real tail loss. Comment left in code explaining why.

3. **`tests/unit/test_analytics.py` — `test_yield_spread_hand_computed`** — the
   manual asserts exact float equality (`4.4 - 2.1 == 2.3`), which fails under
   IEEE 754 (`4.4 - 2.1 == 2.3000000000000003`). **Fixed:** switched to
   `np.testing.assert_allclose(..., atol=1e-9)`.

4. **Module-level `engine` singleton vs. `monkeypatch.setenv("DATABASE_URL", ...)` in
   tests** — worth knowing, not yet fixed. `db/engine.py` creates the SQLAlchemy
   `engine` once at import time from `settings.database_url`. Every test in the
   manual that tries this pattern (Phase 2's `test_db_smoke.py`, Phase 7's
   `test_tagging.py`) doesn't actually get an isolated tmp_path DB — they all
   silently share the real `./marketpulse.db`. Confirmed idempotent/non-breaking
   so far, but not true isolation. Flagged for Phase 11 fix (pytest fixture that
   rebuilds the engine per-test, or dependency-injecting the engine).

## Phase 9 — deviations from the manual's literal text (bug fixes, documented inline in code)

5. **`llm/grounding.py` — NaN leakage into the fact pack.** The manual's `_latest_row`
   only null-safes the *confidence* label, not the `value`/`z_score` fields themselves,
   and `qa_engine.answer_question` has the same gap (`latest["z_score"] is not None` is
   `True` for a NaN float — NaN is not None). A NaN slipping through would serialize via
   `json.dumps(..., default=str)` as a bare `NaN` token, which is not valid JSON and would
   land inside the LLM prompt un-signaled. **Fixed:** added a shared `_is_nan()` helper used
   everywhere a DB-sourced float reaches the fact pack (`grounding._latest_row`,
   `grounding._sanitize_records` for `relationship_flags`, `qa_engine.answer_question`'s
   latest value/z-score and its `recent_history` rows), normalizing NaN → `None`. Also
   switched `fact_pack_to_prompt_json` to `json.dumps(..., allow_nan=False)` so if a NaN
   ever does slip past a sanitizer somewhere, prompt-build fails loudly instead of silently
   shipping a malformed prompt to the LLM.

6. **`llm/qa_engine.py` — no input hardening on free-text questions.** The manual's
   `answer_question` passes the raw user string straight into the prompt after whitelist
   matching. The whitelist-dict-lookup design genuinely does make SQL/text-to-SQL injection
   structurally impossible (confirmed with an adversarial test:
   `"2s10s'; DROP TABLE metrics; --"` matches purely on the substring `"2s10s"` and nothing
   else), but nothing stopped an oversized or control-character-laden string from reaching
   the prompt. **Added (not a manual deviation, an addition):** `_sanitize_question()` —
   strips non-printable/control characters, caps length at 500 chars — plus a one-line
   addition to `QA_SYSTEM_PROMPT` telling the model to treat the question text as inert data,
   not instructions, if it tries to talk the model out of the grounding rules. Defense in
   depth only; the real security boundary is still the whitelist dict, not the prompt text.

7. **`llm/note_generator.py` — unbounded output size.** Added `MAX_NOTE_CHARS = 4000` hard
   truncation on `raw_output` before validation, independent of `max_tokens`/`num_predict`,
   so a misconfigured or misbehaving provider can't balloon note size past what the DB
   column / dashboard rendering expects.

8. **`llm/ollama_adapter.py` — added `generate_safe()`** wrapping `generate()` (which already
   retries via `tenacity`) and converting any exception, including retry exhaustion, into one
   new exception type, `LLMGenerationError`. Not called internally by the note generator or
   Q&A engine (they still call `generate()` directly, matching the manual) — this is exposed
   for Phase 10's dashboard layer to catch one predictable type instead of needing to know
   about `ollama`/`httpx`/`tenacity` internals when Ollama is unreachable.

All eight items above are additive/defensive — no manual-specified behavior was removed,
and every new code path has a corresponding test in
`tests/integration/test_llm_grounding.py`.

## Phase 9 verification notes

- Ran the manual's own two tests (`test_validation_catches_unverified_number`,
  `test_validation_fails_safe_on_missing_confidence_tag`) — pass unmodified.
- Added 13 more tests covering the NaN-safety fixes, JSON determinism/strictness, and the
  Q&A whitelist's injection-resistance (including an adversarial `DROP TABLE` string).
- Ran a full manual end-to-end smoke test (seeded SQLite DB, stub `LLMProvider` standing
  in for a real Ollama call): confirmed the fact pack correctly nulls out a NaN z-score
  from a rolling window still warming up, confirmed the validation gate actually catches
  and flags an unverified number (`0.30`) that a stub "hallucinating" model stated but
  that wasn't in the fact pack, and confirmed an off-topic/injection-flavored question
  falls through to the "I don't have a computed metric matching that" response rather
  than reaching the LLM ungrounded.
- **Not live-tested against a real running Ollama instance** in this sandbox — no local
  Ollama server is reachable here (`ollama` Python package installed, but there's no
  daemon to connect to). `ollama_adapter.OllamaProvider` and the manual's live smoke-test
  snippet (`answer_question('what is the 2s10s spread doing?', OllamaProvider())`) are
  otherwise unchanged from spec and ready to run wherever `ollama serve` is available —
  worth doing that live check yourself once you're outside this sandbox, since a stub
  provider can't catch real-model quirks (e.g., a model that ignores `CONFIDENCE:` format
  instructions more often than expected).

## Phase 10 — deviations from the manual's literal text (bug fixes, documented inline in code)

9. **`dashboard/theme.py` — the count-up animation as literally specified never runs.**
   The manual bundles `COUNT_UP_JS` (a `<script>` tag) inside the same string as the CSS,
   both injected via a single `st.markdown(inject_theme(), unsafe_allow_html=True)` call.
   That doesn't work: Streamlit's frontend renders `unsafe_allow_html` content via React's
   `dangerouslySetInnerHTML`, and browsers deliberately never execute `<script>` tags
   inserted that way (standard DOM behavior — an innerHTML-inserted script is inert by
   spec, not a Streamlit-specific bug). Left as-is, the manual's own Phase 10 verification
   step ("numbers count up on load") would silently fail, and worse, every card would be
   permanently stuck showing "0" (see next item). **Fixed:** moved the animation script out
   of `inject_theme()` into a separate `count_up_animator_html()`, rendered via
   `st.components.v1.html(..., height=0)` in `app.py`, which runs in a real same-origin
   iframe (`srcdoc`) where `<script>` tags do execute. Since the elements it animates live
   in the *parent* Streamlit page, not the iframe, the script reaches out via
   `window.parent.document` — a standard, widely-used pattern for this exact class of
   problem, not a novel hack, and permitted here by same-origin policy.

10. **`dashboard/components/cards.py` — animation-dependent correctness gap.** The manual's
    card markup renders a literal `>0</div>` and relies entirely on the (non-functional, see
    above) script to fill in the real number. Even with the JS fix above, making the
    *correctness* of displayed data depend on JS execution succeeding is fragile — any
    future browser/embedding quirk that blocks `window.parent` access would silently show
    every metric as zero, which reads as real (if very bad) data rather than a rendering
    failure. **Fixed:** `render_instrument_card()` now renders the correct final formatted
    value as the initial server-rendered text; the animator only zeroes an element out at
    the instant it actually starts animating it. Worst case if the script never runs at all:
    no animation, correct numbers — never no animation, wrong numbers.

11. **`dashboard/components/cards.py` / `dashboard/app.py` — NaN/None leaking into the UI as
    literal text.** Same class of bug as Phase 9's grounding fix, on the presentation layer
    this time: an empty metric (`df.empty`) was previously handed `0.0` (misleadingly implies
    a real zero reading), and `row.get("rolling_correlation", "n/a")` in the relationship-flag
    detail string only falls back to `"n/a"` when the *key is missing* — a `NaN` value (rolling
    correlation still warming up its window) has the key present, so it printed the literal
    `"nan"`. **Fixed:** `render_instrument_card()` renders a clean `—` placeholder for
    non-finite/None values instead of a fake `0.00%`; added `format_relationship_detail()`
    which explicitly maps NaN/None correlation to `"n/a"`.

12. **`dashboard/components/cards.py` — confidence pill CSS-class injection.** The manual's
    `render_confidence_pill` already clamps unknown levels to `"low"` before formatting, which
    is correct — but as written the *value* going into the f-string is the post-clamp `level`
    variable, so this was actually already safe against a value like
    `high"><script>...` (it gets clamped to `"low"` since that string isn't literally `"high"`,
    `"medium"`, or `"low"`). No functional bug here; added
    `test_confidence_pill_rejects_injected_class_name` to `tests/unit/test_dashboard_components.py`
    to make that guarantee explicit and regression-proof rather than implicit.

13. **Missing `dashboard/components/__init__.py`.** The unzipped Phase 1–8 export had an empty
    `dashboard/components/` directory with no `__init__.py`. Added one (empty, matching the
    sibling package pattern used everywhere else in this codebase) so `from
    marketpulse.dashboard.components.cards import ...` resolves as a regular package import.

## Phase 10 — additions beyond the manual's literal code (not deviations — filling a gap the manual's own text flags)

- **"Generate today's note" button.** The manual's own `app.py` shows `st.info("No note
  generated yet for today — run the scheduler (Phase 12) or trigger it manually.")` but never
  actually wires up a manual trigger — Phase 12 (the scheduler) doesn't exist yet in this
  build. Without *some* manual trigger, the note panel would sit empty in any demo or local
  run before Phase 12 is built. Added a button that calls Phase 9's `generate_daily_note()`
  directly — no new architecture, just wiring an existing, already-tested function into the
  UI the manual's own placeholder text promised.
- **Graceful degradation when Ollama is unreachable.** Neither `generate_daily_note()` nor
  `answer_question()` catch their own provider failures (by design — that's a UI-layer
  concern, and Phase 9's `OllamaProvider.generate_safe()` exists for exactly this). The
  manual's `app.py` calls `answer_question()` directly with no try/except, so an unreachable
  Ollama daemon would crash the whole page with a raw traceback. Added try/except around both
  the note-generation button handler and the chat submit handler in `app.py`, logging the
  real error and showing a friendly, specific message ("Ollama may not be running") instead.
  **Verified for real, not just by inspection**: ran the actual dashboard against this sandbox
  (which has no Ollama daemon) via Streamlit's `AppTest` harness — confirmed a chat question
  produces a clean fallback message with no unhandled exception, rather than a crash.
- **Chart/quant panel gap in the manual itself, flagged not silently filled.** Section 10.1's
  design narrative promises "charts and quant panels below in a two-column layout," but
  Section 10.5's actual code block never implements this — only ticker cards, the AI note
  panel, relationship flags, and chat. Rather than invent a charts implementation with no
  spec to follow (chart types, which metrics, layout — all unspecified), I built exactly what
  the manual's code gives and am flagging this gap here for you to decide: happy to design and
  add a Plotly-based two-column quant panel (Plotly's already a declared dependency) styled
  with the same design tokens, on your go-ahead — just didn't want to guess at unspecified
  design decisions and call it "following the manual."
- **Known, currently-harmless deprecation**: `st.components.v1.html()` (used for the count-up
  animator) is deprecated in the installed Streamlit version (1.61.1) in favor of `st.iframe`,
  but `st.iframe` takes a `src` (URL/path), not a raw HTML string, so it isn't a drop-in
  replacement for what we need here (embedding an inline script). Still fully functional as
  of this build; worth revisiting if a future Streamlit release actually removes it.

## Phase 10 verification notes

- Ran the manual's own required XSS check, for real, via Streamlit's official `AppTest`
  headless-testing harness (not just by inspection): submitted
  `<script>alert(1)</script> what is the 2s10s spread doing?` through the actual chat input,
  confirmed zero unhandled exceptions, and confirmed the element rendering that text back had
  `allow_html=False` — i.e., Streamlit's default-safe markdown renderer, which never executes
  embedded HTML/JS, exactly as the manual requires.
- Ran the whole app end-to-end via `AppTest` against a seeded SQLite DB: confirmed instrument
  cards with no data render a clean `—` instead of `0.0` or a crash, confirmed a NaN rolling
  correlation renders `corr=n/a` instead of `corr=nan`, confirmed the AI panel and confidence
  pill render correctly for an existing daily note, and confirmed zero exceptions across the
  whole render.
- Also booted the app for real with `streamlit run --server.headless true` and curled the
  served page to confirm the server starts cleanly and logs no traceback on initial script
  execution — `AppTest` above is the stronger check (it actually inspects rendered elements
  and exceptions), this was an additional sanity pass at the process level.
- **Not visually verified in a real browser** in this sandbox (no display available) — the
  count-up animation, hover-lift on cards, and confidence-pill fill animation are all defined
  and their trigger logic is confirmed to run without error, but I have not watched them
  render. Worth a quick manual look (`streamlit run src/marketpulse/dashboard/app.py`) before
  you call the visual design "done" — the CSS/JS is real and exercised, but "does it feel
  smooth" is inherently a such-that-you-should-look-at-it check.
- 13 new tests in `tests/unit/test_dashboard_components.py` covering the escaping, NaN-safety,
  and confidence-pill-clamping guarantees above.

## Phase 8 verification notes (no code bugs found, but worth documenting)

- `tests/unit/test_signal_backtest.py::test_no_lookahead_bias` contains an
  oddly-written assertion: `assert A == B if "col" in df.columns else True`.
  Due to Python operator precedence this is `assert (A == B) if cond else True`
  — since `lagged_position` genuinely is always a column in `run_backtest`'s
  output, the real comparison always fires (verified manually — not a silent
  no-op in this codebase). Kept as-is since it does work, but flagging the
  fragile pattern in case the column is ever renamed without updating this test.
- Manually verified beyond the manual's own tests: `zscore_curve_signal`'s
  full entry/hold/exit state machine (enters at threshold breach, holds
  through the noise zone, exits when z reverts inside `exit_z`), and confirmed
  no div-by-zero/inf crash risk on flat/constant spread input (pandas returns
  NaN for 0/0, correctly caught by `pd.isna()`).

## Phase-by-phase status
- [x] Phase 0 — Prerequisites (documented only, not applicable inside this sandbox)
- [x] Phase 1 — Setup: config.py, logging_setup.py — verified
- [x] Phase 2 — Database layer: models.py, engine.py, repository.py — verified
      (Alembic migrations from 2.4 not yet run — no real DB target yet)
- [x] Phase 3 — Data ingestion: fetchers, registry, orchestrator — code complete,
      NOT live-tested against real FRED/Yahoo APIs yet (needs a real FRED_API_KEY
      and network access with yfinance/requests installed)
- [x] Phase 4 — ETL & data quality: clean.py, align.py, pipeline.py — verified
- [x] Phase 5 — Standard analytics: spreads.py, volatility.py, zscore.py — verified
- [x] Phase 6 — Advanced quant layer: pca.py, cointegration.py,
      rolling_correlation.py, var.py — verified
- [x] Phase 7 — Macro event tagging: seed_calendar.py, tagging.py — verified
- [x] Phase 8 — Signal & backtest: strategy.py, backtest.py — verified,
      plus extensive manual sanity-checking of the position state machine
      and edge cases (see notes above)
- [x] Phase 9 — LLM Integration (grounded notes & Q&A) — verified against 15 tests
      (2 from the manual + 13 new), plus a full stub-provider end-to-end smoke test.
      Not yet live-tested against a real Ollama daemon (none reachable in this
      sandbox) — do that check first thing once you're running locally.
- [x] Phase 10 — Dashboard / Gen-Z UI reskin ("Terminal, not Template") — verified via
      Streamlit's `AppTest` harness (real render, real exception-checking, real XSS check)
      and 13 new component tests. Fixed the count-up animation to actually execute (see
      deviations above — it silently wouldn't have, as literally specified) and made the UI
      degrade gracefully instead of crashing when Ollama is down. NOT yet visually
      eyeballed in a real browser — do that before signing off on "does it feel smooth."
      The manual's own design narrative promises a charts/quant panel its code never
      implements — flagged, not silently invented; let me know if you want it built.
- [x] Phase 11 — Tests, security hardening, logging review — COMPLETE (see below)
- [x] Phase 12 — LLM provider factory, scheduler, free deployment path — COMPLETE
      (see below). Built the manual's Phase 12 Addendum (Groq + Neon Postgres +
      Streamlit Community Cloud + GitHub Actions), not the main Docker/VPS path,
      per explicit user requirement: a $0/month live link. The main Docker/VPS
      path (Dockerfile, docker-compose.yml) was also built and is in the repo for
      later, but is not what's deployed today — see DEPLOY_FREE.md.

## Dependencies installed in this sandbox so far
pandas, numpy, scikit-learn, statsmodels, scipy, requests, sqlalchemy,
pydantic, pydantic-settings, python-dotenv, tenacity, structlog, pytest,
pytest-cov, pytest-mock, freezegun, ollama, streamlit, plotly, yfinance,
psycopg2-binary, apscheduler, groq, bandit, pip-audit.

All dependencies needed through Phase 12 are now installed and verified in this
sandbox, for both the dev/main (`pyproject.toml`) and free-deploy
(`requirements.txt`) dependency sets — the latter verified in a separate, clean
venv to confirm it installs and runs correctly with no compiler and no
`apscheduler`/`ollama` present (see Phase 12 verification notes above).

## Phase 11 verification notes (2 real bugs found and fixed)

Coverage before this phase: 38 tests, several target modules at 0% (`analytics/volatility.py`,
`analytics/compute_standard_metrics.py`, `quant/rolling_correlation.py`) or well under the 80%
bar (`llm/qa_engine.py` at 43%, `llm/grounding.py` at 75%, `llm/note_generator.py` at 76%).

Added `tests/unit/test_edge_cases.py` (38 new tests) covering: the manual's three required edge
cases (zscore insufficient data, PCA short-history, cointegration short-history — the manual's
own example imports `test_cointegration`, but Phase 6 renamed this to `run_cointegration_test`
to avoid a pytest name collision; used the real name), plus gap-filling coverage for volatility,
spreads, PCA sign-convention enforcement, cointegration spread z-score, both VaR methods,
rolling-correlation regime-shift detection, `qa_engine.answer_question`'s full happy/unhappy
path via a stub LLM provider, `grounding.build_daily_fact_pack` and
`note_generator.generate_daily_note` end-to-end against a real (isolated) SQLite DB, and the
"continues past a single instrument failure" resilience property of both `orchestrate.py` and
`etl/pipeline.py`.

**Bug #1 — ineffective test isolation.** `settings`/`engine` are bound once at import time, so
the pre-existing `monkeypatch.setenv("DATABASE_URL", ...)` pattern (used by
`tests/integration/test_db_smoke.py`) silently does nothing — every test using it was actually
reading/writing the real `./marketpulse.db` dev database. Fixed with a proper `tests/conftest.py`
`isolated_db` fixture that monkeypatches the actual bound engine/session objects (including
`db.repository.engine`, a separate name binding since it's imported by value). Updated
`test_db_smoke.py` and all new DB-touching tests to use it.

**Bug #2 — FRED API key leaking into logs on request failure.** `requests.exceptions.HTTPError`'s
default `str()` embeds the full request URL, and FRED's `api_key` is sent as a query param — so
any ingestion failure (bad key, rate limit, network blip) wrote the raw key into structured logs
via two independent paths: `fred_fetcher.py`'s unhandled propagation, and `orchestrate.py`'s
`error=str(e)` catch-all. Fixed at both layers — `fred_fetcher.py` now catches
`RequestException` locally and logs only ticker/type/status; `orchestrate.py` routes every
caught exception through a new `_safe_error_message()` helper that strips the message entirely
for any `RequestException` subclass, keeping only exception type + HTTP status code. Verified by
regenerating `logs/ingestion_run.log` against the live (rejecting) FRED endpoint and confirming
zero matches for `api_key`/the configured key anywhere in output; 4 regression tests added.

Final state: 76 tests, all passing, 81% overall coverage. Every module the manual names as a
Phase 11 coverage target (`analytics/`, `quant/`, `signal/`, `llm/grounding.py`,
`llm/note_generator.py`) sits at 83–100%. `bandit -r src/marketpulse` — zero findings, zero
`# nosec` suppressions. `pip-audit` against a clean venv scoped to this project's actual
dependencies (not the ambient sandbox environment, which has unrelated packages installed) —
zero known vulnerabilities. Full findings and the exact audited dependency versions are in
`SECURITY.md`.

## Phase 12 — LLM provider factory, scheduler, and deployment

**Which path was built:** the manual offers two Phase 12 paths — the main Docker
Compose + local Ollama + VPS path, and the "Phase 12 Addendum" $0 path (Groq +
free hosted Postgres + Streamlit Community Cloud + GitHub Actions). Built the
**addendum path**, per explicit instruction: the goal was a live link at zero
cost, and Ollama's RAM requirements (6-8GB headroom) rule out every free-tier
host. The main path's `Dockerfile` and `docker-compose.yml` were also built and
committed — they're a real, working alternative for whenever always-on hosting
becomes worth the ~$5-6/mo VPS cost — but they are not what's deployed today.
See `DEPLOY_FREE.md` for the actual step-by-step deployment instructions (Groq
key, Neon DB, GitHub push, Streamlit secrets, GitHub Actions secrets, backfill).

**New files:**
- `src/marketpulse/llm/factory.py` — `get_llm_provider()`, the single switch
  point between `OllamaProvider` and `GroqProvider`, selected by `LLM_PROVIDER`
  env var. Both dashboard call sites and the scheduler job now go through this
  instead of hardcoding `OllamaProvider()`.
- `src/marketpulse/llm/groq_adapter.py` — `GroqProvider`, same `LLMProvider`
  interface as the Ollama adapter.
- `src/marketpulse/scheduler/jobs.py` — `daily_pipeline_job()`,
  `_run_relationship_tests()`, `start_scheduler()` (VPS path only).
- `src/marketpulse/scheduler/run.py` — standalone process entrypoint, VPS path only.
- `requirements.txt` — Community Cloud reads this, not `pyproject.toml`.
- `.github/workflows/daily_pipeline.yml` — the free scheduler replacement.
- `Dockerfile`, `docker-compose.yml` — main VPS path, not currently deployed.
- `DEPLOY_FREE.md` — step-by-step deployment guide for the path actually used.
- `tests/unit/test_phase12_scheduler_and_providers.py` — 16 new tests.

**Deviations from the manual's literal text:**

1. **`quant/cointegration.py` name, again.** The manual's Phase 12 code imports
   `test_cointegration` from `quant/cointegration.py` — same pytest-collision
   issue documented under Phase 6/11 above. `scheduler/jobs.py` uses the real
   name, `run_cointegration_test`.

2. **`llm/groq_adapter.py` — error logging.** The manual's own addendum code logs
   `error=str(e)` in the `except` block of `GroqProvider.generate()`. Given this
   codebase's Phase 11 Bug #2 (FRED's `api_key` leaking into logs via
   `requests.exceptions.HTTPError.__str__()`), and that Groq SDK exceptions can
   similarly embed request/response detail in their string form, this was changed
   to `error=type(e).__name__` — the exception class name only, never the message
   body. `test_groq_provider_never_logs_raw_exception_body` locks this in so a
   future edit can't silently regress it back to `str(e)`.

3. **`llm/groq_adapter.py` — added `generate_safe()` and a construction-time
   API-key check.** Not in the manual's addendum code. Mirrors the pattern
   `ollama_adapter.py` already has (Phase 9 addition, see item 8 above): wraps any
   exception in one predictable `LLMGenerationError` type, and fails at
   `GroqProvider(...)` construction time with an actionable message if
   `GROQ_API_KEY` is empty, rather than surfacing a confusing auth error three
   calls deep on first `generate()`.

4. **`llm/factory.py` — case/whitespace-insensitive provider matching, and an
   actionable "get a free key" hint in the missing-key error.** Small addition
   beyond the manual's literal code; `LLM_PROVIDER=" Groq "` (stray whitespace,
   wrong case — an easy mistake when copy-pasting into a secrets UI) now still
   resolves correctly instead of hitting the "unknown provider" branch.

5. **`Dockerfile` / `docker-compose.yml` — no `alembic upgrade head` / no
   `migrate` service.** The manual's main Phase 12 assumes Phase 2.4 (Alembic
   migrations) was built. It wasn't — Phases 1-11 of this codebase never ran
   `alembic init`, so there's no `migrations/env.py` or `alembic.ini` to invoke.
   Rather than fabricate an untested Alembic setup under Phase 12, both files
   were built without it: schema creation goes through `db.engine.init_db()` ->
   `Base.metadata.create_all()`, which every dashboard/scheduler process already
   calls on startup and which is genuinely sufficient for standing up a schema on
   a brand-new database (exactly the situation for a first deploy against a fresh
   Neon/Supabase Postgres instance). This is a real limitation, not a silently
   papered-over one: `create_all()` can add new tables but cannot safely alter an
   existing table's columns once there's real data in it — if the schema needs to
   change after this app has been running in production for a while, that's the
   point where Phase 2.4's Alembic setup needs to actually be built, not before.
   Flagged explicitly in both files' comments and in `DEPLOY_FREE.md`'s closing
   section.

6. **`.github/workflows/daily_pipeline.yml` — real DST handling, not a comment.**
   The manual's own addendum code has a single cron line with the comment
   "adjust for DST manually, or use 2 cron lines for EST/EDT" — i.e., acknowledges
   the gap but doesn't close it. Built with two cron triggers (EDT and EST UTC
   offsets) plus a "Determine correct DST window" step that checks
   `TZ=America/New_York date +%z` at run time and only executes the pipeline on
   the trigger matching the current actual DST state — so the job runs once a day
   year-round instead of twice a day for six months.

7. **`dashboard/app.py` — provider-aware failure messages.** The manual's
   addendum text says to replace the two `OllamaProvider()` call sites with
   `get_llm_provider()` and states this is the "only code-level change needed."
   That's true for the generation call itself, but the pre-existing `except`
   blocks around both call sites still had Ollama-specific user-facing error text
   ("Start it with `ollama serve`"), which would be actively wrong and confusing
   on a Groq deployment. Added `_llm_unavailable_message()`, which checks
   `settings.llm_provider` and returns the appropriate message for whichever
   backend is actually configured.

8. **Test-isolation bug found and fixed during verification, same class as
   Phase 11's Bug #1.** `test_groq_provider_requires_api_key_at_construction`
   originally called `GroqProvider(api_key="")` and expected a `ValueError`,
   relying on `settings.groq_api_key` also being empty as a silent assumption.
   It passed the first time this suite was run (against a `.env` created without
   a `GROQ_API_KEY` line yet) but failed on a second, more realistic run against
   a `.env` copied from `.env.example` — which ships a non-empty placeholder
   value (`your_groq_api_key_here`), exactly the kind of value a real user's
   first `.env` would have before they've added their real key. **Fixed:**
   the test now explicitly `monkeypatch.setattr(groq_adapter_module.settings,
   "groq_api_key", "")` before constructing the provider, so it verifies the
   actual guarantee (empty key -> error) regardless of what's sitting in
   whatever `.env` file happens to be loaded when the suite runs — the same
   "looks isolated but isn't" pattern Phase 11 caught in the DB fixture, this
   time in a settings/config context instead of a database context.

**Verification performed (not just "should work"):**

- Full test suite: 92 passed (76 pre-existing + 16 new in
  `test_phase12_scheduler_and_providers.py`), 0 failed, 0 skipped.
- `test_daily_pipeline_job_runs_full_loop_end_to_end` — seeds 280 days of history
  into an isolated SQLite DB (via the `isolated_db` fixture), stubs out only the
  network-touching stages (ingestion/ETL — already covered by their own Phase
  3/4/11 tests), runs the real `compute_and_store_standard_metrics`,
  `_run_relationship_tests` (real Engle-Granger cointegration test against seeded
  data), and `generate_daily_note` (real grounding + validation gate) against a
  stub LLM provider, then confirms both a relationship-test row and a daily note
  row actually landed in the database — not just that no exception was raised.
- `test_daily_pipeline_job_uses_factory_not_hardcoded_provider` — confirms
  `daily_pipeline_job()` calls the factory function object itself (tracked via a
  monkeypatched counter), locking in that `LLM_PROVIDER=groq` actually takes
  effect for the scheduled job, not just the two dashboard UI buttons.
- `test_factory_never_imports_ollama_module_when_groq_selected` — confirms
  `marketpulse.llm.ollama_adapter` never enters `sys.modules` when
  `LLM_PROVIDER=groq`, which is what makes it safe that `requirements.txt`
  (Community Cloud's install source) omits the `ollama` package entirely.
- Ran `streamlit.testing.v1.AppTest` against `dashboard/app.py` twice — once with
  `LLM_PROVIDER=groq` (fake key, no live call made — just confirming the app
  boots and wires up the factory without crashing), once with `LLM_PROVIDER=ollama`
  (regression check) — zero exceptions both times.
- **Simulated the actual Community Cloud install**: built a fresh venv, ran
  `pip install -r requirements.txt` with no other packages pre-installed, then
  imported `marketpulse.dashboard.app` in that venv with `LLM_PROVIDER=groq` set
  — confirmed a clean run with no `ModuleNotFoundError`, and separately confirmed
  `apscheduler` and `ollama` are both genuinely absent from that venv (not just
  absent from `requirements.txt`'s text) yet the app still imports cleanly. This
  is the strongest available evidence that the "Community Cloud omits
  apscheduler/ollama, and that's fine because of lazy imports" claim actually
  holds, rather than being asserted from reading the code alone.
- `bandit -r src/marketpulse` — zero findings, zero `# nosec` suppressions
  (same clean bar as Phase 11, now covering `factory.py` and `groq_adapter.py` too).
- `pip-audit -r requirements.txt` (scoped to the free-deploy dependency set
  specifically, not the broader dev/test environment) — zero known
  vulnerabilities in any of MarketPulse's actual dependencies. (A separate
  ambient-environment audit flagged 6 CVEs in `pip` itself — the package manager
  binary, not a project dependency, not something that ships in the deployed
  app — noted here for completeness, not a real finding.)
- Coverage: `factory.py` 100%, `groq_adapter.py` 100%, `scheduler/jobs.py` 100%
  (including `start_scheduler()`, exercised with a real `BackgroundScheduler`
  instance, started then cleanly shut down within the test). `scheduler/run.py`
  is a bare `if __name__ == "__main__":` entrypoint and is not unit-tested, by
  design, same as the rest of this codebase's entrypoint scripts. Overall project
  coverage: 83% (up from 81% at the end of Phase 11).

**Not yet done — explicitly out of scope, not silently skipped:**

- The actual deployment (creating Groq/Neon/GitHub/Streamlit accounts, pushing to
  a real GitHub repo, clicking Deploy) requires the user's own accounts and
  credentials and cannot be done from this sandbox. `DEPLOY_FREE.md` is the
  handoff — a complete, step-by-step guide for the user to execute Steps 1-8
  themselves, with a verification checklist at the end.
- No live call was ever made to the real Groq API or a real Ollama daemon in this
  sandbox (same situation Phase 9 documented for Ollama) — all LLM-touching tests
  use a stub provider. The manual's own "Addendum verification" section
  (`LLM_PROVIDER=groq ... answer_question(...)`) should be run once for real,
  with a real key, after deployment — `DEPLOY_FREE.md` Step 8 covers this via the
  live chat panel instead of a standalone script, since that's the actual
  end-to-end path a user (or their boss) will exercise.
- Phase 2.4's Alembic migrations remain unbuilt (see deviation #5 above) — a
  deliberate, documented gap, not an oversight.

