# AskMyCity — Work Progress

**Last updated:** 21 August 2026
**Baseline:** commit `b231f0f` (Day-1 foundation + docs)

A running record of what is built, what is verified, what is deliberately not built, and
what to pick up next. `docs/PLAN.md` remains the product source of truth; this file tracks
execution against it.

---

## Status at a glance

| Plan differentiator | State | Notes |
|---|---|---|
| 1. Civic Portal Finder / Authority Registry | Built | 25 rows, 3 cities — **all unverified** |
| 2. AI Civic Interpreter | Built | Running on `mock`; Claude **and** OpenRouter adapters ready, need a key |
| 3. Duplicate Issue Engine | Built | Effective radius is narrower than advertised — see below |
| 4. Community Verification | Built | All 5 signal types wired to priority and status |
| 5. Civic Priority Score | Built | Explainable breakdown; components sum to the total |
| 6. Civic SLA Watch | Built | Per-authority window, 5 states, gated AI follow-up |

Supporting: City Pulse, complaint generator, public issue page, status timeline, map,
feedback, share, optional auth, rate limiting, migrations, tests, deploy config, PWA manifest.

**Test suite:** 137 tests, all passing. **Migrations:** apply clean from scratch;
`alembic check` reports no drift. **Frontend:** all 17 sources parse.

---

## What changed since the Day-1 foundation

### Integrity fixes

- **Vote inflation closed.** `anon_key` was optional, and a `null` value skipped both the
  dedup pre-check *and* the UNIQUE constraint (NULL ≠ NULL in Postgres and SQLite), so
  `affected_count` — which feeds `priority_score`, which feeds City Pulse — could be
  incremented without bound. It is now a required, non-empty field.
- **`.env.example` actually runs credential-free.** It shipped a placeholder Supabase
  `DATABASE_URL` that overrode the SQLite default, so the documented "runs as-is" setup
  failed to connect. `DATABASE_URL` is now commented out.
- **ORM mirrors the DDL.** Four indexes and the `authorities` unique constraint existed in
  `schema.sql` but not in `models.py`, so the local SQLite database was built without them —
  including the geo index the duplicate prefilter depends on.
- **Storage failures return 502, not 500.** `store_image` sat outside the try/except.
- **Blocking I/O off the event loop.** `store_image`, `resolve_authority` and
  `find_duplicates` are synchronous but were called directly from an `async def` endpoint.
- **Map recentres.** React-Leaflet reads `center` once at mount, so the computed centroid was
  dead code and the map never moved off its fallback coordinate.
- **`anthropic` pinned** to `1.0.0`; it was the only unpinned dependency, and unpinned across
  the 0.x → 1.x major boundary.
- **Priority docstring corrected.** It claimed `2→8, 5→15, 10→20, 30+→25`; the real curve is
  `2→4, 5→10, 10→15, 30→21`, asymptotic, reaching 25 only near ~295 citizens.

### Features

- **Feedback** (plan §16, listed P0, previously no code): table, `POST /api/feedback`,
  `GET /api/feedback/summary`, and a prompt shown only to the citizen who just filed or
  joined. The summary returns `useful_rate: null` rather than `0.0` when there are no
  responses — "nobody answered" and "nobody found it useful" are different claims.
- **Share**: Web Share API with a copy-link fallback, on the issue page and the complaint panel.
- **Authority provenance on the public page**: `source` and `last_verified` now render on
  `/issue/:id`, not only on the confirm screen.
- **SLA Watch** (`app/services/sla.py`): `sla_days` per registry row; states `within_window`,
  `due_soon`, `overdue`, `closed`, `unknown`.
- **AI Follow-up** (`app/ai/followup.py`): provider-split like the vision side, with a
  deterministic template provider as the default. Returns **409 until the published window
  has actually passed**.
- **Priority staleness fixed**: the age component recomputes on read.
- **Optional Supabase auth** (`app/auth.py`): HS256 verification, no network call. Off unless
  `SUPABASE_JWT_SECRET` is set. Signed-in citizens dedup on `user_id`; everyone else on
  `anon_key`.
- **Rate limiting** (`app/middleware.py`): in-process, per-client, writes only.
- **Pagination**: `offset` on `GET /api/issues`, with `id` as a tiebreaker so rows cannot be
  skipped or duplicated between pages.
- **Refusal fallbacks** on both Claude calls.
- **OpenRouter provider** (`app/ai/openrouter_provider.py`) for both LLM calls, over the
  OpenAI-compatible endpoint with plain httpx. `AI_PROVIDER=openrouter`.

### Infrastructure

- **Alembic** owns the schema. `backend/sql/schema.sql` is now a reference copy only.
- **137 tests** over the priority curve, duplicate boundaries, SLA transitions, JWT
  verification, vote identity, rate limiting, the OpenRouter adapter, and geocode caching/throttling. In-memory
  SQLite and a mocked transport; no credentials, no network, no spend.
- **Deployment**: `backend/Dockerfile`, `frontend/Dockerfile` + nginx SPA rewrite,
  `docker-compose.yml` (Postgres), `render.yaml`, GitHub Actions CI.
- **PWA**: manifest, icons, Open Graph tags.

---

## Findings worth knowing

**The duplicate engine's effective radius is narrower than advertised.**
`SEARCH_RADIUS_M = 150` is the SQL prefilter, not the distance at which things match.
Because proximity is weighted `0.65`:

| Text similarity | Furthest a match survives |
|---|---|
| 1.00 (identical) | ~104 m |
| 0.50 | ~64 m |
| 0.00 | ~23 m |

Below ~23 m, proximity alone (0.65) already clears the 0.55 threshold, so the 35% text
weight cannot veto anything — two unrelated problems at one spot in one category always
flag as duplicates. Both properties are pinned by tests. Neither was changed: the weights
are a product decision, and `services/duplicates.py` documents them as deliberate.

**Every authority row is unverified.** All 25 carry `SEED - NEEDS TEAM VERIFICATION`, and
that string renders in the UI. The 8 rows added for Bengaluru and Delhi *clone* existing
contact details for the same city rather than inventing phone numbers or URLs.
`broken_signal` is deliberately absent for both cities — signal ownership splits between
the municipal body and traffic police differently per city, so falling back to the central
grievance cell is more honest than guessing.

**SLA windows are placeholders.** `sla_days` values are on the same footing as the rest of
each row: unverified, and they need each authority's actual published citizen-charter
timelines before any public claim rests on them.

**Anonymous priority is still inflatable.** Auth exists but is optional and off by default.
Until sign-in is common, treat `affected_count`, `priority_score` and City Pulse as
indicative, not as evidence.

**The plan's demo script cannot happen honestly.** §18 shows priority jumping 72 → 87 on one
"I'm affected" click at 31 supporters. The diminishing-returns curve gives ~21 of a 25-point
cap at 30 supporters. Demo the click on a low-supporter issue, or make the duplicate catch
the hero moment.

---

## Next steps

### 1. Blocks launch

- [ ] **Decide image PII redaction.** Photos are published publicly; Indian street
      photography routinely captures faces and number plates. Four options are written up in
      `docs/TECH_STACK.md` → "Image PII redaction". The cheapest honest option is to stop
      publishing the photo until real redaction exists.

      This now has a second edge: on `AI_PROVIDER=openrouter` those same unredacted
      photographs are sent to a free, anonymous evaluation endpoint that very likely
      retains them. Redaction-before-upload matters more under that provider than under a
      paid one with a stated retention policy.
- [ ] **Verify the Authority Registry.** All 25 rows, against official sources. Replace the
      `SEED - NEEDS TEAM VERIFICATION` marker and set real `last_verified` dates. This is
      human work — it must not be generated.
- [ ] **Verify the SLA windows** against published citizen charters.

### 2. Credentials (Stage E)

- [ ] Create the Supabase project; run `alembic upgrade head` against it.
- [ ] Set `DATABASE_URL` (Session pooler URI, scheme `postgresql+psycopg://`).
- [ ] Create a **public** bucket named by `SUPABASE_BUCKET`; set `SUPABASE_URL` and
      `SUPABASE_SERVICE_KEY`.
- [ ] Set `SUPABASE_JWT_SECRET` to enable auth (Project Settings → API → JWT Secret).
- [ ] Set an LLM key and flip the provider — either `ANTHROPIC_API_KEY` +
      `AI_PROVIDER=anthropic`, or `OPENROUTER_API_KEY` + `AI_PROVIDER=openrouter`
      (default model `stealth/ox-alpha`: free, vision-capable, but a stealth listing
      that can be withdrawn without notice).
- [ ] Set `NOMINATIM_USER_AGENT` to a real contact address — required by Nominatim's policy.
- [ ] Confirm with `GET /api/health`: it must report `ai_provider: anthropic` and
      `storage: supabase`. Per `CLAUDE.md`, never judge classification quality before this.

### 3. Once the key is live

- [ ] **`stealth/ox-alpha` is measured at 21–48 s per classification** against a flow that
      assumes seconds, and it does not honour strict schema mode. Benchmark a purpose-built
      vision model on OpenRouter before real traffic — `OPENROUTER_MODEL` is one env var.
      See `docs/TECH_STACK.md` → "Measured behaviour".

- [ ] Benchmark classification on real Hyderabad photographs before trusting it. Misrouting
      a complaint costs a citizen something.
- [ ] Re-tune `effort` if `low` proves too shallow for street scenes.
- [ ] Build the sign-in UI. The backend accepts tokens; nothing issues them yet.

### 4. Worth doing next

- [ ] Frontend sign-in flow (Supabase phone OTP) — the only thing that makes priority
      scores credible as evidence.
- [ ] Revisit the duplicate weights now that the effective radius is measured.
- [ ] Service worker for genuine offline support; the manifest alone is not a PWA.
- [ ] Per-issue Open Graph images — needs SSR, so it is a migration, not an afternoon.
- [ ] TypeScript across the API boundary; Pydantic already defines that contract on one side.
- [ ] Move rate limiting to a shared store before running more than one instance — the
      current limiter is per-process.
- [x] Cache and throttle Nominatim — **done.** ~11 m coordinate cache, 60 s negative
      cache so an outage does not cost every report another doomed 6 s wait, and a
      slot-reservation throttle that sheds to the bounds fallback rather than making a
      citizen queue behind a rate limit they cannot see.
- [ ] Orphaned upload cleanup: `store_image` runs on every analyze, before the citizen
      confirms, so abandoned reports leave files behind.

### 5. Unused code

- [x] `DuplicatePanel` rendered only `duplicates[0]` — **fixed.** All ranked candidates are
      now selectable, so a citizen whose problem is the second-best match can join it
      instead of filing the duplicate the feature exists to prevent.
- [x] `Report.jsx` stepper index 2 was never active — **fixed.** Step 03 is now the
      analyze call, which is what "What it is" actually describes.
- [x] `api.health()` had no caller — **fixed, and put to work.** The footer now shows the
      live provider and storage backend, and raises a "Demo mode" notice when
      `ai_provider` is `mock`, so stub output cannot be mistaken for classification. That
      is the plan's §11 rule enforced by the UI rather than by memory.
- [ ] `GET /api/authorities` and `/api/authorities/cities` still have no frontend caller.
      A coverage view would use them and would surface registry gaps honestly.
- [x] `awaiting_action` and `rejected` statuses — **not dead code; corrected.** Both are
      forward-looking guards. Removing them would mean a later writer silently drops
      issues from the open count, or starts matching new reports against dismissed ones.
      Now annotated as reserved at each site.

---

## Running it

```bash
# Backend
cd backend
python -m venv .venv && .venv/Scripts/activate
pip install -r requirements-dev.txt
cp ../.env.example .env          # runs as-is: mock AI + local SQLite
alembic upgrade head
python -m app.seed --demo
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend && npm install && npm run dev

# Tests
cd backend && pytest
```
