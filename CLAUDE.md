# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

AskMyCity — an AI civic intelligence layer that turns one photo of a civic problem into a
classified, geolocated, authority-routed, duplicate-checked public issue. Built for the
DoraHacks 2.0 hackathon; pilot city Hyderabad, with Bengaluru and Delhi as beta.

Three docs carry state this file does not repeat:

- `docs/PLAN.md` — product spec and source of truth for scope, positioning, and the
  data-honesty rules below. Read it before changing product behaviour.
- `docs/TECH_STACK.md` — why each dependency was chosen and what replaces it later.
- `docs/PROGRESS.md` — current findings, open decisions, and a live dead-code list.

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

### Frontend (React 18 + Vite + Tailwind 3 + MapLibre)

```bash
cd frontend
npm install
npm run dev      # port 5173; proxies /api and /uploads to :8000, so no CORS in dev
npm run build
```

There is no linter and no frontend test runner. `npm run build` is the only frontend gate,
and it is what CI runs.

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest
pytest tests/test_priority.py::test_affected_diminishing_returns   # a single test
pytest -k duplicate                                                # by keyword
```

Covers the priority curve, duplicate matching boundaries, SLA state transitions, JWT
verification, vote identity, and rate limiting. `tests/conftest.py` builds an in-memory
SQLite database from the ORM metadata per test — no credentials, nothing left on disk, and
migrations are **not** exercised by the suite (CI does that separately).

### Full stack / deploy

`docker-compose up` runs Postgres + backend + frontend (nginx on :8080). It uses Postgres
rather than SQLite on purpose: the expression indexes and jsonb behave differently.
`render.yaml` is the deploy blueprint. CI (`.github/workflows/ci.yml`) runs pytest, then
`alembic upgrade head && downgrade base && upgrade head`, then `alembic check` — that last
one fails the build if `app/models.py` changed without a migration.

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
consolidation possible — never collapse it into a single create call. Its cost: `store_image`
runs before confirmation, so abandoned reports leave orphaned files behind.

### AI providers are swappable and everything downstream is provider-blind

There are two provider contracts, both with a credential-free default:

- `app/ai/base.py` — `CivicVisionProvider` / `CivicAnalysis` for photo interpretation.
- `app/ai/followup.py` — `FollowUpProvider` / `FollowUp` for drafting overdue-issue
  follow-ups.

Routing, duplicates, priority, and City Pulse never learn which model produced an analysis.
To add a provider: implement the method in a new file under `app/ai/`, register it in
`app/ai/factory.py`, done.

`app/ai/base.py` also holds the shared `ANALYSIS_SCHEMA`, so no provider has to
import another provider's SDK to reuse it.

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

`TemplateFollowUpProvider` is the opposite case and the distinction matters: a follow-up is a
letter, not a classification, so the template output is genuinely fit to send.

Both Claude adapters use structured outputs (`output_config.format` with a hand-written JSON
schema, `effort: "low"`) so the response is guaranteed-valid JSON. Default model
`claude-opus-5`.

### Priority is recomputed, never incremented

`services/priority.py:refresh_priority()` recalculates the whole score from the issue's current
state and writes both `priority_score` and a per-component `priority_breakdown` JSON blob. Call
it after **any** change to support rows, status, or severity. The breakdown is what the UI's
priority meter renders, so a stale breakdown is a visibly wrong explanation, not just a wrong
number.

Weights use deliberate diminishing returns on affected count — the 2nd citizen is worth far
more than the 31st. Do not tune this to make a demo number jump; the breakdown is on screen and
the components have to sum to the total. (`docs/PLAN.md` §18's demo script assumes a 72 → 87
jump on one click at 31 supporters; the real curve does not do that, and the curve is right.)

### Duplicate detection is intentionally simple

Bounding-box prefilter in SQL, then haversine + `difflib.SequenceMatcher` in Python.
Score is `0.65 * proximity + 0.35 * text_similarity`, threshold `0.55`, radius 150 m. No
embeddings and no PostGIS — this is a deliberate choice for hackathon scale, documented in
`services/duplicates.py`. It loads every bounding-box row into Python, which is the first thing
to replace when issue volume grows.

`SEARCH_RADIUS_M = 150` is the prefilter, not the match distance. Identical text survives to
~104 m, unrelated text to ~23 m; below ~23 m proximity alone clears the threshold, so text can
never veto. Both properties are pinned by tests — changing a weight will break them, which is
the intent.

### Civic SLA Watch interprets, it never promises

`services/sla.py` compares issue age against the authority's published `sla_days` and returns
one of `closed` / `unknown` / `within_window` / `due_soon` / `overdue`. `follow_up_appropriate`
is true only in `overdue`, and `POST /api/issues/{id}/follow-up` is gated on it — an
always-available "nag the council" button is a different, worse product. Every string is
phrased as what the authority states, because the seeded `sla_days` values are placeholders on
the same unverified footing as the rest of the registry row.

### Graceful degradation is load-bearing, not defensive padding

- `services/geocode.py` falls back to a bundled city bounding-box table when Nominatim fails.
  Nominatim rate-limits at roughly 1 req/sec and **will** fail during a live demo; without the
  fallback, `city` is null and authority routing silently drops.
- `services/storage.py` writes to `backend/uploads/` and serves it at `/uploads` when Supabase
  credentials are absent.

Both keep the app fully demonstrable with zero credentials. Preserve that property.

### Auth is optional in two senses, and that is deliberate

`app/auth.py` verifies Supabase HS256 access tokens locally — no network call, no Supabase SDK.
Unset `SUPABASE_JWT_SECRET` and auth is off entirely; the zero-credential path keeps working.
Even with it set, endpoints do not *require* a token: a signed-in citizen gets a durable
`user_id`, an anonymous one still gets `anon_key`. Failure modes are loud on purpose — a
malformed token is a 401 (never a silent downgrade to anonymous), and a token arriving at a
server with no secret configured is a 503. `required_user` exists but nothing uses it yet.
Nothing issues tokens either: there is no sign-in UI.

### Vote dedup is enforced at two layers

Two `UniqueConstraint`s on `IssueSupport` (one per identity kind) plus an explicit pre-check in
`routers/issues.py`, because NULL identities slip past a UNIQUE index in both Postgres and
SQLite. Anonymous identity is `anon_key`, a localStorage UUID — this stops honest double-clicks,
not determined abuse. Since `affected_count` drives the priority score which drives City Pulse,
treat those numbers as indicative until sign-in is common.

`_local_user()` mirrors a verified Supabase identity into the local `users` table so
`created_by` and `issue_support.user_id` have something to reference; the id is Supabase's, so
they cannot drift. `users.contact` is UNIQUE and recycled phone numbers are real, so a clashing
contact is dropped rather than failing the citizen's report.

### Rate limiting is the only thing in front of the write endpoints

`app/middleware.py` — outermost middleware, writes only, in-process fixed-window counter, no
Redis. Per-path budgets: `/api/reports/analyze` 20/h (each call costs a vision request),
`/api/issues` 60/h, `/api/feedback` 30/h, everything else 300/h. It resets per process, so it
does **not** hold across multiple workers or instances. `RATE_LIMIT_ENABLED=false` only for load
testing.

### GHMC auto-filer: three endpoints, and the citizen presses submit

`services/ghmc_agent.py` drives Hyderabad's grievance portal (`igs.ghmc.gov.in`) with
Playwright. The split matters and is not an accident:

```
POST .../ghmc/send-otp      verifies the mobile number on the portal
POST .../ghmc/verify-otp    fills the form, screenshots it, SUBMITS NOTHING
POST .../ghmc/submit        only ever reached from an explicit citizen action
```

`verify-otp` returns `prepared` — read back off the page with `_selected_label()` /
`_input_value()`, never what we *meant* to type, so the screenshot and the values can never
disagree — plus `available_wards` read live from GHMC's own dropdown. Ward and Citizen Name
are required by GHMC and cannot be inferred (we hold no ward map, and GHMC's "Know Your
Ward" map is broken on their side with `BillingNotEnabledMapError`), so the citizen supplies
both on the review screen.

`GET .../ghmc/handoff` and `POST .../ghmc/record-id` are the manual path, and are
deliberately browser-free so they work before OTP, after a refusal, and when the portal is
down. The handoff serves the same `build_grievance_text()` the agent types — a test pins
this, because a handoff that drifts from the automation is worse than none. A pasted-back
complaint ID is recorded `source="citizen"` and labelled not verified by us; the agent's own
filings use `source="ghmc_agent"`.

Four things that will bite anyone editing this file:

- **Playwright runs on its own event loop thread.** `uvicorn --reload` installs
  `WindowsSelectorEventLoopPolicy`, where asyncio cannot spawn the browser subprocess at
  all — it fails as a bare `NotImplementedError` with an *empty* message. `_in_pw_loop()`
  marshals every browser call onto a ProactorEventLoop in a background thread.
- **`GHMC_MOCK_MODE` comes from `Settings`, not `os.getenv`.** `.env` is read by
  pydantic-settings and never reaches `os.environ`. `/api/health` reports `ghmc_mode` so
  "will this file a real complaint" is answerable before testing.
- **The portal has duplicate element ids** (two `<button id="btn">` on one page) and two
  Submit buttons — the Citizen Entry Form's and the Grievance Status panel's.
  `_click_entry_form_submit()` anchors on the description textarea and walks *up* to the
  submit in its own card. Selecting by id or "first `input[type=submit]`" clicks the wrong
  panel, which is a real bug this code already had once.
- **Success and validation both arrive as SweetAlert2 modals**; the portal never navigates.
  `extract_complaint_id()` returns `None` when there is no reference — never a
  plausible-looking number.

### Category list is duplicated in four places

Keep in sync when adding a category:

1. `backend/app/ai/base.py` → `CATEGORIES` (also the model's enum constraint)
2. `backend/app/data/authorities.json` → `issue_category` values
3. `backend/app/services/complaint.py` → `CATEGORY_LABELS` (prose form, used in the generated
   complaint and the AI follow-up)
4. `frontend/src/lib/format.js` → `CATEGORY_LABELS` (also drives the map and report filters)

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
  that the city is not covered. **All 25 seeded rows are currently marked
  `SEED - NEEDS TEAM VERIFICATION` and that string renders in the UI.** Verifying them is human
  work against official sources — it must not be generated.
- The app never claims government affiliation, never submits on a citizen's behalf, and never
  promises a resolution. The complaint footer and site footer both say so.
- Never fabricate metrics. `/api/feedback/summary` returns `useful_rate: null` rather than `0.0`
  when there are no responses, because "nobody answered" and "nobody found it useful" are
  different claims.

## Known gaps

- **Image PII redaction — blocks launch.** Photos are published publicly and Indian street
  photography routinely captures faces and number plates. Options are written up in
  `docs/TECH_STACK.md`.
- No pagination on issue listing; no service worker (the manifest alone is not a PWA).
- No frontend sign-in flow, so the auth backend has no client.
- Orphaned uploads are never cleaned up.
- `docs/PROGRESS.md` → "Known dead code" tracks unreachable statuses and uncalled endpoints;
  check it before assuming something is wired up.
