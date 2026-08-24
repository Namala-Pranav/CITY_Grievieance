# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

AskMyCity — an AI civic intelligence layer that turns one photo of a civic problem into a
classified, geolocated, authority-routed, duplicate-checked public issue. Built for the
DoraHacks 2.0 hackathon; pilot city Hyderabad, with Bengaluru and Delhi as beta.

`docs/PLAN.md` is the product spec and the source of truth for scope, positioning, and the
data-honesty rules below. Read it before changing product behaviour.

## Commands

### Backend (FastAPI, Python 3.11+)

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate              # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

cp ../.env.example .env             # runs as-is: mock AI + local SQLite (DATABASE_URL
                                    # is commented out so the SQLite default applies)
alembic upgrade head                # create/upgrade the schema
python -m app.seed                  # Authority Registry only
python -m app.seed --demo           # registry + labelled demo issues
uvicorn app.main:app --reload --port 8000
```

Interactive API docs at `/docs`. Health at `/api/health` reports the active AI provider and
storage backend — check it first when behaviour looks wrong.

### Frontend (React 18 + Vite + Tailwind 3 + Leaflet)

```bash
cd frontend
npm install
npm run dev      # port 5173; proxies /api and /uploads to :8000, so no CORS in dev
npm run build
```

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest
```

80 tests covering the priority curve, duplicate matching boundaries, SLA state
transitions, JWT verification, and vote identity. They run against in-memory SQLite —
no credentials, nothing left on disk.

### Database

**Alembic owns the schema.** Change `app/models.py`, then:

```bash
alembic revision --autogenerate -m "what changed"
alembic upgrade head
```

Two things autogenerate cannot see, so check them by hand: expression indexes (the
`lower(city)` ones — SQLite cannot reflect them, so write raw `op.execute` DDL) and any
data backfill. `backend/sql/schema.sql` is now a reference copy only, not the source of
truth. `Base.metadata.create_all()` in `seed.py` remains only for throwaway local SQLite.

## Architecture

### The report flow is two calls, not one

`POST /api/reports/analyze` **persists nothing except the uploaded image.** It runs the whole
interpretation chain and returns the result for the citizen to confirm or correct:

```
image + lat/lng  ->  reverse_geocode()      (city/ward, feeds the model as context)
                 ->  provider.analyze()      (category, description, severity, confidence)
                 ->  store_image()
                 ->  resolve_authority()     (city + category -> department)
                 ->  find_duplicates()       (nearby open issues of the same category)
```

The client then either `POST /api/issues` with the confirmed (possibly edited) fields, or
`POST /api/issues/{id}/support` to join an existing issue. This split is what makes duplicate
consolidation possible — never collapse it into a single create call.

### AI providers are swappable and everything downstream is provider-blind

`app/ai/base.py` defines `CivicVisionProvider`, the `CivicAnalysis` result, and the shared
`ANALYSIS_SCHEMA`. Routing, duplicates, priority, and City Pulse never learn which model
produced an analysis. To add a provider: implement `analyze()` in a new file under
`app/ai/`, register it in `app/ai/factory.py`, done.

Three vision providers ship: `mock` (default), `anthropic`, and `openrouter`. The same
three-way split exists for AI Follow-up via `get_followup_provider()`.

**OpenRouter** (`AI_PROVIDER=openrouter`) talks to the OpenAI-compatible
chat-completions endpoint over plain httpx — no extra SDK. Default model is
`stealth/ox-alpha`: free, accepts images, 1M context. Two things to know about it.
Reasoning is *mandatory* on that model and defaults to `max`, so `reasoning_effort` is
pinned low or a classification overruns the report flow's latency budget. And it is a
**stealth listing** — an unreleased model published anonymously for evaluation — so it can
be withdrawn or renamed without notice; `OPENROUTER_MODEL` is configurable for exactly
that reason. JSON parsing is deliberately tolerant of fences and prose, because stealth
endpoints do not reliably honour strict `response_format`.

**`MockVisionProvider` is the default and does no vision at all.** It hashes the image bytes to
pick one of six hardcoded fixtures, and a `note` containing a category name overrides that pick.
Its `confidence` is also derived from the hash. It exists so the pipeline runs without an API
key — never present its output as classification, and never diagnose classification quality
without first confirming `AI_PROVIDER=anthropic`.

The Claude adapter uses structured outputs (`output_config.format` with a hand-written JSON
schema, `effort: "low"`) so the response is guaranteed-valid JSON. Default model `claude-opus-5`.

### Priority is recomputed, never incremented

`services/priority.py:refresh_priority()` recalculates the whole score from the issue's current
state and writes both `priority_score` and a per-component `priority_breakdown` JSON blob. Call
it after **any** change to support rows, status, or severity. The breakdown is what the UI's
priority meter renders, so a stale breakdown is a visibly wrong explanation, not just a wrong
number.

Weights use deliberate diminishing returns on affected count — the 2nd citizen is worth far
more than the 31st. Do not tune this to make a demo number jump; the breakdown is on screen and
the components have to sum to the total.

### Duplicate detection is intentionally simple

Bounding-box prefilter in SQL, then haversine + `difflib.SequenceMatcher` in Python.
Score is `0.65 * proximity + 0.35 * text_similarity`, threshold `0.55`, radius 150 m. No
embeddings and no PostGIS — this is a deliberate choice for hackathon scale, documented in
`services/duplicates.py`. It loads every bounding-box row into Python, which is the first thing
to replace when issue volume grows.

### Graceful degradation is load-bearing, not defensive padding

- `services/geocode.py` falls back to a bundled city bounding-box table when Nominatim fails.
  Nominatim rate-limits at roughly 1 req/sec and **will** fail during a live demo; without the
  fallback, `city` is null and authority routing silently drops.
- `services/storage.py` writes to `backend/uploads/` and serves it at `/uploads` when Supabase
  credentials are absent.

Both keep the app fully demonstrable with zero credentials. Preserve that property.

### Vote dedup is enforced at two layers

`UniqueConstraint` on `IssueSupport` plus an explicit pre-check in `routers/issues.py`, because
NULL identities slip past a UNIQUE index in both Postgres and SQLite. Identity is `anon_key`, a
localStorage UUID — this stops honest double-clicks, not determined abuse. Since
`affected_count` drives the priority score which drives City Pulse, real auth is the top
production gap.

### Category list is duplicated in three places

Keep in sync when adding a category:

1. `backend/app/ai/base.py` → `CATEGORIES` (also the model's enum constraint)
2. `backend/app/data/authorities.json` → `issue_category` values
3. `frontend/src/lib/format.js` → `CATEGORY_LABELS`

A category missing from the registry falls back to that city's `other` row rather than failing.

### Frontend

`src/lib/api.js` is the only place that calls `fetch` — add endpoints there, not in components.
Design tokens live in `tailwind.config.js` (asphalt/paint/chevron/signal/verdigris, plus custom
`opacity` steps 12 and 15 that Tailwind does not ship). `PriorityMeter` is the signature
component: each filled segment is one scoring component at its true proportion of 100.

## Credentials

Real values go in `backend/.env`, which is gitignored. `.env.example` documents *shape*
only and must never carry a value — that mistake has been made twice here, once with an
OpenRouter key and once with a Supabase URL and publishable key.

A pre-commit hook guards it. Install once per clone:

```bash
python scripts/no_secrets.py --install
```

It scans staged content for known credential prefixes (`sk-or-v1-`, `sk-ant-`,
`sb_secret_`, `sb_publishable_`, JWTs, password-bearing database URLs) and for any
non-empty assignment to a credential-shaped variable inside a `.env*.example` file.
Placeholders such as `PROJECT` or `PASSWORD` pass. Override with `--no-verify` only when
you are certain it is a false positive.

## Data-honesty rules

These are product requirements from `docs/PLAN.md`, enforced in code. Do not weaken them:

- Seeded rows carry `is_demo` and are labelled "Demo data" wherever they appear, and counted
  separately in City Pulse.
- Every AI output shows its confidence and an inline edit path.
- The authority panel shows the `source` string the row was verified from, or states plainly
  that the city is not covered. **All 17 seeded rows are currently marked
  `SEED - NEEDS TEAM VERIFICATION` and that string renders in the UI.**
- The app never claims government affiliation, never submits on a citizen's behalf, and never
  promises a resolution. The complaint footer and site footer both say so.
- Never fabricate metrics.

## Known gaps

No auth, tests, migrations, rate limiting, image PII redaction (Indian street photos contain
faces and number plates), pagination, or PWA manifest. SLA Watch and AI Follow-up from the plan
are unbuilt.
