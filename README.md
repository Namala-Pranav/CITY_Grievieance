# AskMyCity--

**Tell us the problem. We'll find the right civic path.**

An AI civic intelligence and coordination layer. One photo of a civic problem becomes a
classified, located, authority-routed, duplicate-checked, community-backed public issue.

AskMyCity is an independent civic-technology platform. It is not affiliated with any
government body, does not submit complaints on anyone's behalf, and cannot guarantee a civic
response. The full product plan is in [`docs/PLAN.md`](docs/PLAN.md).

---

## What runs today

All six differentiators from `docs/PLAN.md` are implemented, with a test suite over the
scoring, matching and identity logic:

| Capability | Status |
|---|---|
| Photo upload + GPS capture | Working |
| AI Civic Interpreter (category, description, severity, confidence, safety risk) | Working — mock provider by default, Claude adapter ready |
| Reverse geocoding to city/ward | Working, with a bundled city-bounds fallback |
| Civic Portal Finder / Authority Registry | Working — 25 seeded rows across 3 cities, **all unverified** |
| Duplicate Issue Engine | Working — GPS radius + category + text similarity |
| Community verification + "I'm affected too" | Working, one signal per person per issue |
| Civic Priority Score | Working, explainable breakdown returned with every issue |
| Public issue page + status timeline | Working |
| Complaint generator | Working |
| Map + City Pulse | Working |
| Civic SLA Watch | Working — expected response window, overdue state, per-authority |
| AI Follow-up | Working — gated behind an elapsed window; template provider by default |
| Feedback (plan §16) | Working — thumbs up/down + comment, with a real summary endpoint |
| Share | Working — Web Share API with a copy-link fallback |
| Authentication | Optional Supabase JWT — off unless `SUPABASE_JWT_SECRET` is set |
| Rate limiting | Working — in-process, per-client, writes only |
| Migrations | Alembic; `alembic upgrade head` |
| Tests | 80 tests over priority, duplicates, SLA, auth, identity, rate limiting |
| Deployment | Dockerfiles, docker-compose, Render blueprint, GitHub Actions CI |
| PWA | Manifest + icons + OG tags. No service worker, so no offline support |

**Not built (P2 in the plan):** WhatsApp, email submission, portal automation.

**Known gap that blocks real users:** issue photos are published publicly with no PII
redaction. Indian street photography routinely captures faces and vehicle number
plates. This is required before launch, not optional — see `docs/TECH_STACK.md`.

---

## Quick start

Two terminals.

### 1. Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

cp ../.env.example .env         # runs as-is: mock AI + local SQLite
alembic upgrade head            # create or upgrade the schema
python -m app.seed --demo       # loads the authority registry + labelled demo issues
uvicorn app.main:app --reload --port 8000
```

API docs: <http://localhost:8000/docs>

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

App: <http://localhost:5173> — Vite proxies `/api` and `/uploads` to port 8000, so there is
no CORS setup in dev.

**It runs with zero credentials.** The defaults use the mock vision provider and a local
SQLite file, so a teammate can clone and have the whole flow working in two minutes.

---

## Configuration

Everything lives in `backend/.env`. See `.env.example` for the full annotated list.

### AI provider

```bash
AI_PROVIDER=mock          # deterministic stub, no key needed — the default
```

```bash
AI_PROVIDER=anthropic     # real vision
ANTHROPIC_API_KEY=sk-ant-...
AI_MODEL=claude-opus-5
```

The interpreter is behind an interface (`app/ai/base.py`), so adding OpenAI or Gemini means
writing one file that returns a `CivicAnalysis` and registering it in `app/ai/factory.py`.
Nothing downstream knows which model produced the analysis.

### Database

Default is a local SQLite file, which needs no setup. To use Supabase:

1. Create a project.
2. Run [`backend/sql/schema.sql`](backend/sql/schema.sql) in the SQL editor.
3. Set `DATABASE_URL` to the **Session pooler** URI with the scheme changed to
   `postgresql+psycopg://`.
4. `python -m app.seed --demo`

`sql/schema.sql` is the authoritative DDL; `app/models.py` mirrors it. Change both together.

### Photo storage

Without `SUPABASE_URL` / `SUPABASE_SERVICE_KEY`, photos are written to `backend/uploads/` and
served at `/uploads`. Set both to switch to Supabase Storage — create a **public** bucket
named by `SUPABASE_BUCKET` first.

---

## Before you demo — required

### 1. Verify the Authority Registry

**Every row in `backend/app/data/authorities.json` is marked
`SEED - NEEDS TEAM VERIFICATION`.** The department names, portals and helpline numbers are
plausible starting points, not verified facts. The plan is explicit that this registry is
manually verified from official sources and that the model retrieves from it rather than
inventing entries — that promise only holds if you actually check the rows.

For each row: open the official site, confirm the department owns that category, confirm the
channel and number, then replace `source` with where you verified it and update
`last_verified`. Re-run `python -m app.seed`.

The `source` string is shown to users in the UI, so a demo with `NEEDS TEAM VERIFICATION`
still visible will be noticed.

### 2. One gap between the plan and reality

The plan's demo script (Section 18) shows priority jumping **72 → 87** on a single
"I'm affected too" click, on an issue with 31 affected citizens.

The scoring model deliberately uses diminishing returns — the 2nd citizen matters far more
than the 31st — so on a 30-person issue one more click moves the score by roughly nothing.
A 15-point jump from one click is not something the model can honestly produce.

Two honest options:

- Demo the click on a **newer issue with few supporters**, where 1 → 2 affected moves the
  score by ~8 points and the meter visibly repaints.
- Demo the **duplicate catch** as the hero moment instead: uploading a photo 15 m from the
  seeded KPHB pothole surfaces "This may already be reported · 31 citizens affected", which
  is the stronger differentiator anyway and needs no number to move.

Do not hand-tune the weights to manufacture the jump — the explainable breakdown is on screen,
and the numbers have to add up.

---

## Project layout

```
backend/
  app/
    ai/            provider interface, mock provider, Claude adapter, factory
    services/      geocode, authority resolver, duplicate engine, priority, complaint, storage
    routers/       reports, issues, pulse, authorities
    data/          authorities.json — the Authority Registry seed
    models.py      SQLAlchemy models (mirror of sql/schema.sql)
    seed.py        registry + labelled demo issues
  sql/schema.sql   authoritative DDL — run this in Supabase

frontend/
  src/
    components/    PriorityMeter (the signature element), IssueCard, IssueMap, Chrome
    pages/         Home, Report, Issue, MapPage, Pulse
    lib/           api client, browser identity, formatters
```

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/reports/analyze` | Photo + GPS → analysis, location, authority, duplicates |
| `POST` | `/api/issues` | Create an issue from a confirmed analysis |
| `GET` | `/api/issues` | List/filter by city, category, status |
| `GET` | `/api/issues/{id}` | Issue detail with timeline and verification counts |
| `POST` | `/api/issues/{id}/support` | "I'm affected" and verification signals |
| `GET` | `/api/issues/{id}/complaint` | Generated complaint + submission guidance |
| `GET` | `/api/pulse?city=` | City Pulse aggregate |
| `GET` | `/api/authorities` | Authority Registry lookup |
| `POST` | `/api/issues/{id}/follow-up` | Draft a follow-up — 409 until the window has passed |
| `POST` | `/api/feedback` | "Was AskMyCity useful?" after a report |
| `GET` | `/api/feedback/summary` | Real feedback counts for the metrics panel |

## Design notes

The interface is built as a **municipal survey instrument**, not a social app: road-marking
paint (`#F2F4F1`) on asphalt, hazard yellow (`#E8B21C`) as the primary accent, vermilion for
safety risk and oxidised brass-green for resolved. Archivo for signage, Public Sans for prose,
JetBrains Mono for every measured quantity — coordinates, distances, scores.

The one signature element is the **priority meter**: the score renders as a segmented bar where
each stripe is one scoring component at its true proportion of 100, over a hazard-striped
remainder. The explainability differentiator is the picture, not a footnote under it.

Demo/seed rows carry `is_demo` and are labelled "Demo data" everywhere they appear, per the
plan's rule about never presenting seeded data as real reports.

## Data honesty rules baked in

- Every AI output carries a confidence and an inline edit path.
- The authority panel states where the routing was verified from, or says plainly that the
  city is not covered yet.
- Seeded issues are labelled in the UI and counted separately in City Pulse.
- The complaint footer and site footer both state that AskMyCity is independent and does not
  submit on the citizen's behalf.
