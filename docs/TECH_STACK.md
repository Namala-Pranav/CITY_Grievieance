# AskMyCity — Tech Stack

Versions are what is actually installed and verified working, not aspirational pins.
Last verified: 21 August 2026.

The governing constraint is a 72-hour build window followed by a public launch. Every choice
below optimises for *time to a working, demonstrable, honest product* over long-term
elegance — where that trade was made, it is marked and the replacement is named.

---

## At a glance

| Layer | Choice | Version |
|---|---|---|
| Frontend framework | React | 18.3.1 |
| Build tool | Vite | 6.4.3 |
| Styling | Tailwind CSS | 3.4.19 |
| Routing | React Router | 6.30.6 |
| Maps | Leaflet + React-Leaflet | 1.9.4 / 4.2.1 |
| Backend framework | FastAPI | 0.115.6 |
| ASGI server | Uvicorn (standard) | 0.34.0 |
| ORM | SQLAlchemy | 2.0.36 |
| Validation | Pydantic | 2.10.4 |
| Database | PostgreSQL via Supabase | — *(not yet provisioned)* |
| Local dev database | SQLite | bundled |
| Object storage | Supabase Storage | — *(not yet provisioned)* |
| Vision AI | Claude via Anthropic SDK | 1.0.0 |
| Geocoding | OpenStreetMap Nominatim | public API |
| Runtime | Python / Node | 3.11.9 / 24.11.1 |

---

## Frontend

### React 18 + Vite

Vite over Create React App or Next.js. CRA is effectively unmaintained. Next.js would give
SSR — genuinely useful later for public issue pages, since a shareable civic issue wants to
render an OG preview in a WhatsApp group, which is the plan's primary viral loop. It was
rejected for now because it adds a server runtime, a deploy target, and a routing model to
learn, none of which move the 72-hour deliverable.

**Revisit when:** shareable issue pages need OG image previews and search indexing. That is a
real migration, not a config flag — plan it as a task, not an afternoon.

### Tailwind CSS 3

Chosen for speed of iteration and because the design system is small enough to live entirely in
`tailwind.config.js`. Tailwind 3 rather than 4: v4 changed the config format and PostCSS
integration, and the ecosystem examples the team will search for are still predominantly v3.

Design tokens are defined once in the config: `asphalt`, `paint`, `chevron`, `signal`,
`verdigris`, plus three font roles (`display` / `body` / `data`) and custom `opacity` steps 12
and 15 that Tailwind does not ship by default. Components reference tokens, never raw hex.

### Leaflet + React-Leaflet

Over Mapbox GL or Google Maps: no API key, no billing account, no usage cap, and OpenStreetMap
tiles are free. For plotting a few hundred markers on a city map this is entirely sufficient.

**Revisit when:** marker counts reach the low thousands and canvas rendering or clustering
becomes necessary.

### React Router 6

Client-side routing only. No auth guards yet because there is no auth.

### Deliberately not used

No state management library. Server state is fetched per-page with `useEffect`, and there is no
meaningful cross-page client state — the only persisted client value is an anonymous identity
UUID in `localStorage`. Adding Redux, Zustand, or TanStack Query now would be infrastructure
without a problem. **Revisit when:** the same data is needed by three or more unrelated views,
or refetch/caching behaviour starts being hand-rolled.

No component library (MUI, shadcn, Chakra). The product needed a distinctive visual identity
rather than a recognisable one, and the component surface is small.

No TypeScript. This is the most debatable call in the stack. JS was chosen to keep the team
unblocked in a short window, but the API contract between the FastAPI backend and the React
frontend is exactly where types pay for themselves, and Pydantic already defines that contract
on one side. **Revisit immediately after the hackathon** — the schemas can generate TS types.

---

## Backend

### FastAPI + Uvicorn

Async by default, which matters because a single report request makes two external calls — the
vision model and the geocoder — that are latency-bound, not CPU-bound. Pydantic validation and
OpenAPI docs come for free, and `/docs` has been the primary manual test surface during the
build.

### SQLAlchemy 2.0 (ORM, no migrations)

Used with the 2.0 typed `Mapped[]` declarative style. The `Uuid` type maps to native Postgres
`uuid` and to `CHAR(32)` on SQLite, which is what lets one model layer serve both the hosted
database and the zero-setup local one.

**`backend/sql/schema.sql` is the authoritative DDL.** `app/models.py` is a hand-maintained
mirror. `Base.metadata.create_all()` exists only to make the local SQLite path work.

This is the stack's largest deliberate shortcut. Two definitions of the same schema kept in
sync by hand is workable for four days and untenable after.

**Replace with:** Alembic, immediately post-hackathon.

### Pydantic 2 + pydantic-settings

Three distinct roles, intentionally kept separate:

- `app/schemas.py` — HTTP request/response contracts
- `app/ai/base.py` — the `CivicAnalysis` model that every AI provider must return
- `app/config.py` — environment configuration, typed and validated at startup

### PostgreSQL via Supabase

**Not yet provisioned.** Requires the repository owner's account.

Supabase over raw managed Postgres because it bundles the database, object storage, and
phone-OTP auth — and auth is the top production gap, since anonymous identity is what makes the
priority score inflatable. Getting all three from one provider avoids stitching together three
vendors under deadline.

PostGIS is available but **not used**. Duplicate detection prefilters with a lat/long bounding
box and scores in Python, which keeps the local SQLite path viable and avoids an extension
dependency. **Revisit when:** the bounding-box prefilter starts returning enough rows that
loading them into Python is the bottleneck.

Local development defaults to SQLite so a teammate can clone and run with zero credentials.

### Supabase Storage

**Not yet provisioned.** Falls back to writing to `backend/uploads/` and serving it at
`/uploads` when credentials are absent. Requires a **public** bucket named by
`SUPABASE_BUCKET`.

Not yet handled: image PII. Indian street photography routinely captures faces and vehicle
number plates, and these images are published publicly. Face and plate redaction is required
before real users, not optional.

### httpx

Async HTTP client for the Nominatim calls. Already a FastAPI transitive dependency, so it costs
nothing extra.

---

## AI

### Anthropic SDK 1.0.0 — Claude, default `claude-opus-5`

Vision plus **structured outputs**: the request pins a JSON schema via
`output_config.format`, so the response is guaranteed-valid JSON matching `CivicAnalysis`. No
prompt-and-hope parsing, no regex over prose. `effort: "low"` keeps classification inside the
few-seconds budget the report flow is designed around.

The schema in `anthropic_provider.py` is hand-written rather than derived from the Pydantic
model, because structured outputs require `additionalProperties: false` and an explicit
`required` list, and the schema is part of the API contract and should be readable at the call
site.

### OpenRouter — `stealth/ox-alpha`

An alternative backend for both LLM calls, reached over the OpenAI-compatible
chat-completions endpoint with plain `httpx` rather than a second SDK. Verified against
`/api/v1/models`: input modalities are text, image and video, context is 1M, and pricing
is currently zero.

Three properties of the model drove the adapter:

- **Reasoning is mandatory and defaults to `max`.** Unpinned, a single classification
  would far exceed the seconds-level budget the two-call report flow assumes.
  `reasoning_effort` is set low.
- **It is a stealth listing.** Unreleased models published anonymously for evaluation get
  withdrawn or renamed without notice, so `OPENROUTER_MODEL` is configurable and a
  withdrawn model surfaces as a recognisable 404.
- **`is_moderated: false`, and the endpoint is free.** Free evaluation endpoints generally
  retain prompts. AskMyCity uploads photographs of Indian streets that routinely contain
  faces and vehicle number plates — see the PII decision below before pointing real
  citizen traffic at it.

#### Measured behaviour, 24 Aug 2026

Run against the live endpoint with a real key, `reasoning_effort: low`:

| Probe | Result |
|---|---|
| Mid-grey 8×8 square | `pothole`, `high`, **conf 0.95**, invented "filled with rainwater… risk to two-wheelers" | 
| Blank white 64×64 | `is_civic_issue: false`, `other`, conf 0.9, "entirely blank/white; no identifiable scene" |
| Latency | **48 s** and **21 s** |

Two things follow, and the second is the one that matters.

**It does not honour strict schema mode.** Sent `response_format: json_schema` with
`strict: true` and all seven fields in `required`, it returned an object with `title`
absent, which Pydantic rejected and turned into a 502 over a missing label. `_repair` in
the adapter now fills the fields that can be filled honestly — `title` from the category,
`severity` to `medium`, off-list `category` to `other` — and deliberately lets
`confidence`, `description` and `is_civic_issue` fail loudly rather than be invented.

**Latency makes it unsuitable for this flow as it stands.** 21–48 s against a design that
assumes seconds. It is a reasoning model built for long-horizon agentic work, not a vision
classifier, and mandatory reasoning at its lowest effort is still this slow. The blank-image
probe shows judgement is sound where the image is unambiguous; on an ambiguous one it
over-commits with confident invented detail, which is the worse failure for a product whose
premise is honest AI output.

**Recommendation:** keep the adapter — it is provider-generic and `OPENROUTER_MODEL` is one
env var — but benchmark a purpose-built vision model on OpenRouter against real Hyderabad
photographs before pointing citizens at it. `mock` remains the default so nothing ships
accidentally.

**Revisit when:** the listing disappears, or the model leaves stealth and acquires
pricing.

### Provider-agnostic by design

`app/ai/base.py` defines the `CivicVisionProvider` interface. Routing, duplicate detection,
priority scoring, and City Pulse never learn which model produced an analysis. Adding OpenAI or
Gemini is one new file plus a line in `app/ai/factory.py`.

The interface exists because the model choice was genuinely undecided at build time, and
because a civic classifier is exactly the kind of workload where a cheaper tier may prove
sufficient. Benchmark on real Hyderabad photographs before switching — misrouting a complaint
is the failure mode that costs a citizen something.

### `MockVisionProvider` — the default

Does no vision. Hashes the image bytes to select one of six hardcoded fixtures; a `note`
containing a category name overrides that selection; the confidence value is another byte of
the same hash.

It exists so the entire pipeline runs, is testable, and is demonstrable without an API key —
and it is why a teammate can clone the repository and be productive in two minutes. It is not a
classifier. Its output must never be presented as one.

### No embeddings

The duplicate engine uses `difflib.SequenceMatcher` over descriptions, weighted against
geographic proximity (`0.65 * proximity + 0.35 * text_similarity`, threshold `0.55`, radius
150 m). Semantic embeddings would match paraphrases better, but they add a vector store, an
embedding provider, and per-report latency. Two reports of the same pothole are usually within
tens of metres, and proximity is the dominant signal.

**Revisit when:** measured false-negative rates justify the added infrastructure — not before.

---

## Supporting services

### OpenStreetMap Nominatim

Free reverse geocoding, no key. It rate-limits at roughly one request per second and requires a
real contact string in the `User-Agent` per its usage policy — set `NOMINATIM_USER_AGENT` to a
genuine address before any public traffic.

It **will** fail during a live demo, so `services/geocode.py` falls back to a bundled city
bounding-box table covering the three registry cities. Without that fallback, `city` resolves to
null and authority routing silently drops.

**Replace with:** a keyed provider (Mapbox, LocationIQ, Google) at real traffic. Nominatim's
policy does not accommodate a production consumer app.

---

## Decisions still open

| Decision | Status |
|---|---|
| Supabase project | Not created — blocks real database and storage |
| Anthropic API key | Not configured — classification is mocked until it is |
| **Image PII redaction** | **Open, and it blocks launch.** Approach undecided — see below |
| Repository visibility | Currently public, including `docs/PLAN.md` |
| Deployment targets | Resolved — Dockerfiles + `render.yaml` + compose; Render is the assumed host |
| TypeScript migration | Still recommended; the API contract is where types would pay |
| Alembic migrations | **Done** — `backend/migrations`, `alembic upgrade head` |
| Auth (Supabase phone OTP) | **Built, optional.** Set `SUPABASE_JWT_SECRET` to enable |

### Authentication, as built

Supabase signs access tokens HS256 with the project JWT secret, so verification is local —
no network call, no Supabase SDK. Auth is *optional in two senses*: unset the secret and the
whole app runs anonymously (the zero-credential path still works), and even with it set,
endpoints do not require a token. A signed-in citizen is deduplicated on `user_id`, which
survives clearing browser storage; everyone else on `anon_key`, which does not.

That distinction is the point. `anon_key` alone lets one person inflate `affected_count`
indefinitely by clearing storage — and `affected_count` drives `priority_score`, which drives
City Pulse. Until sign-in is common, treat those numbers as indicative, not as evidence.

### Image PII redaction — the open decision

Issue photos are published publicly. Indian street photography routinely captures faces and
vehicle number plates, so this is a launch blocker rather than a nice-to-have. Four options,
none free:

- **Local model** (ONNX/YOLO face + plate): no per-image cost, no third vendor, but adds a
  large dependency and CPU time to the request path, and detection quality varies.
- **Cloud vision API** (Rekognition, Google Vision): best accuracy, per-image cost, another
  vendor and another credential to hold.
- **Claude vision bounding boxes**: reuses a dependency already present, but LLM box
  precision is not reliable enough to trust for redaction — a missed plate is a real harm.
- **Do not publish the photo**: keep the image private to the report and the authority
  submission. Costs nothing, ships today, and removes the harm entirely — at the price of the
  public issue page losing its most persuasive element.

## Explicitly out of scope for the hackathon

Per `docs/PLAN.md` §12: native mobile apps, 20+ city coverage, real government system
integrations, contractor accountability databases, image similarity models, automated
submission to authorities, and complex authentication. Mobile is planned only after web
traction.
