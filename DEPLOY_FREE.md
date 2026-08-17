# MarketPulse — Free Deployment Guide (Groq + Neon + Streamlit Community Cloud)

This is the exact path built in Phase 12, following the build manual's **Phase 12
Addendum** ($0 deployment path). Total cost: $0/month. Total time: ~20 minutes if
you already have a GitHub account.

Read this once end to end before starting — steps 4 and 6 both need you to have
already completed step 3.

---

## What you'll end up with

A live URL like `https://marketpulse-yourname.streamlit.app` that your boss can
open in any browser. The dashboard loads real market data, a daily AI-generated
research note, relationship-breakdown flags, and a chat panel — all backed by a
free Postgres database and a free LLM API, refreshed automatically every weekday
morning via GitHub Actions.

**Honest tradeoff** (stated in the manual, worth repeating): your computed market
data (not personal data — there isn't any in this app) leaves your machine and
goes to Groq's servers when generating notes/answers. For a research tool built
on public FRED/Yahoo Finance data, this is a reasonable trade for $0/month.

---

## Step 1 — Get a free Groq API key

1. Go to https://console.groq.com/keys
2. Sign up (no credit card required)
3. Create an API key, copy it somewhere safe — you'll paste it twice (Streamlit
   secrets in Step 5, GitHub Actions secrets in Step 6)

## Step 2 — Get a free hosted Postgres database (Neon)

1. Go to https://neon.tech and sign up free (no credit card for the free tier)
2. Create a new project — name it `marketpulse`
3. Copy the connection string it gives you. It looks like:
   ```
   postgresql://user:password@ep-xxxx.region.aws.neon.tech/marketpulse?sslmode=require
   ```
4. **Important:** change the prefix from `postgresql://` to `postgresql+psycopg://`
   — this codebase uses the modern `psycopg3` driver (see `requirements.txt`'s
   header comment for why), and SQLAlchemy needs the driver named explicitly in
   the URL. Your final `DATABASE_URL` should look like:
   ```
   postgresql+psycopg://user:password@ep-xxxx.region.aws.neon.tech/marketpulse?sslmode=require
   ```

You do **not** need to run a separate migration command — `init_db()` (called
automatically every time the dashboard or the scheduled pipeline job starts) uses
SQLAlchemy's `Base.metadata.create_all()`, which creates every table on first
connection if they don't already exist. The first time your live app boots
against this fresh Neon database, the schema is created for you.

## Step 3 — Get a free FRED API key (if you don't already have one)

1. Go to https://fred.stlouisfed.org/docs/api/api_key.html
2. Sign up free, request a key — approved instantly

## Step 4 — Push this repository to GitHub

```bash
cd marketpulse

# Confirm .env is gitignored — never commit real secrets
git status --ignored | grep .env

git add .
git commit -m "Phase 12: free deployment path (Groq + Neon + Community Cloud)"
git remote add origin https://github.com/<your-username>/marketpulse.git
git push -u origin main
```

If this repo doesn't have a GitHub remote yet, create an empty repository first
at https://github.com/new (don't initialize it with a README — you already have
one), then run the commands above.

## Step 5 — Deploy on Streamlit Community Cloud

1. Go to https://share.streamlit.io and sign in with GitHub
2. Click **New app**, select your `marketpulse` repo, branch `main`
3. Set the entrypoint file to:
   ```
   src/marketpulse/dashboard/app.py
   ```
4. Before clicking Deploy, open **Advanced settings → Secrets** and paste (TOML
   format — this is Community Cloud's equivalent of a `.env` file):

   ```toml
   DATABASE_URL = "postgresql+psycopg://user:password@ep-xxxx.region.aws.neon.tech/marketpulse?sslmode=require"
   FRED_API_KEY = "your_real_fred_key"
   LLM_PROVIDER = "groq"
   GROQ_API_KEY = "your_real_groq_key"
   GROQ_MODEL = "llama-3.1-8b-instant"
   LOG_LEVEL = "INFO"
   ENVIRONMENT = "production"
   ```

5. Click **Deploy**. First build takes 2-5 minutes.

At this point the dashboard is live, but the database is empty — no price history
yet, so the instrument cards will show `—` placeholders and there'll be no daily
note. That's expected; Step 7 backfills history.

## Step 6 — Set up the free scheduler (GitHub Actions)

This replaces the VPS-based scheduler from the manual's main Phase 12 — it runs
the same `daily_pipeline_job()` function, just triggered externally on a cron
schedule instead of by a long-running process (Community Cloud can't run one).

1. In your GitHub repo, go to **Settings → Secrets and variables → Actions**
2. Add these four repository secrets (same values as Step 5's Streamlit secrets,
   pasted here separately — this is a different secrets store):
   - `DATABASE_URL`
   - `FRED_API_KEY`
   - `GROQ_API_KEY`

The workflow file is already in this repo at
`.github/workflows/daily_pipeline.yml` — nothing else to configure. It runs
automatically every weekday at 6:30am ET, and you can also trigger it manually
any time from the **Actions** tab → **Daily MarketPulse Pipeline** → **Run
workflow**.

## Step 7 — Backfill 2 years of history (run once)

The dashboard and daily note need historical data to compute 252-day z-score
windows and run the cointegration test (which needs 60+ overlapping days). Run
this **once**, from your own machine, pointed at your live Neon database:

```bash
cd marketpulse
export DATABASE_URL="postgresql+psycopg://user:password@ep-xxxx.region.aws.neon.tech/marketpulse?sslmode=require"
export FRED_API_KEY="your_real_fred_key"

uv run python -c "
from datetime import date, timedelta
from marketpulse.db.engine import init_db
from marketpulse.ingestion.orchestrate import run_ingestion
from marketpulse.events.seed_calendar import seed_macro_events
init_db()
run_ingestion(date.today() - timedelta(days=730), date.today())
seed_macro_events()
print('Backfill complete')
"
```

(Or `pip install -e ".[dev]"` first if you're not using `uv`.)

After this finishes, go to **Actions** tab on GitHub, run the
**Daily MarketPulse Pipeline** workflow manually once (don't wait for tomorrow's
cron) so the daily note, standard metrics, and relationship flags are populated
immediately.

## Step 8 — Verify

Visit your `*.streamlit.app` URL:
- [ ] Instrument cards show real numbers with a count-up animation, not `—`
- [ ] "Today's Research Note" panel shows a generated note with a confidence pill
- [ ] "Relationship Monitor" shows the US10Y/USDINR cointegration flag
- [ ] Chat panel: type a question like *"what's the 2s10s spread doing?"* and get
      a grounded, confidence-tagged answer

Share the `*.streamlit.app` URL with your boss — that's the live link.

---

## What happens after this

- The app sleeps after ~12 hours with no visitors and takes 30-60 seconds to wake
  on the next visit (a "waking up" screen shows first). This is a Community Cloud
  free-tier behavior, not a bug — see A.8 in the build manual for the tradeoff.
- Your data is safe across sleep/wake cycles and redeploys — it lives in Neon,
  not on Community Cloud's ephemeral filesystem.
- The GitHub Action keeps refreshing data every weekday morning regardless of
  whether anyone has visited the app recently.

## Known gap, stated plainly

Phase 2.4 of the build manual calls for Alembic-managed migrations. That was
never built in Phases 1-11 (no `migrations/env.py`, no `alembic.ini` — confirmed
in `PROGRESS.md`), and this deployment doesn't add it either — `init_db()`'s
`Base.metadata.create_all()` is sufficient to stand up a brand-new schema on a
fresh Neon database, which is exactly this situation. If the schema ever needs
to *change* after you have real production data in it (adding a column, e.g.),
`create_all()` won't handle that safely — that's the point at which setting up
real Alembic migrations (Phase 2.4 in the manual) becomes necessary, not before.
