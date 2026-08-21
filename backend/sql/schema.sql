-- AskMyCity — schema. Run this once in the Supabase SQL editor.
-- Mirrors Section 10 of docs/PLAN.md.

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------- users
create table if not exists users (
    id          uuid primary key default gen_random_uuid(),
    name        text,
    contact     text unique,               -- phone or email
    city        text,
    created_at  timestamptz not null default now()
);

-- ---------------------------------------------------------- authorities
-- The Authority Registry. Rows are manually verified from official sources;
-- the model retrieves from this table, it never invents a row.
create table if not exists authorities (
    id                 uuid primary key default gen_random_uuid(),
    city               text not null,
    authority_name     text not null,
    department         text not null,
    issue_category     text not null,
    submission_channel text,
    official_url       text,
    phone              text,
    source             text not null,      -- where this row was verified from
    last_verified      date not null,
    unique (city, issue_category, department)
);

create index if not exists authorities_lookup_idx
    on authorities (lower(city), issue_category);

-- --------------------------------------------------------- civic_issues
create table if not exists civic_issues (
    id             uuid primary key default gen_random_uuid(),
    category       text not null,
    title          text not null,
    description    text not null,
    image_url      text,
    latitude       double precision not null,
    longitude      double precision not null,
    address        text,
    city           text,
    ward           text,
    severity       text not null default 'medium',
    ai_confidence  double precision,
    ai_provider    text,
    safety_risk    boolean not null default false,
    priority_score integer not null default 0,
    priority_breakdown jsonb,
    authority_id   uuid references authorities (id),
    status         text not null default 'reported',
    affected_count integer not null default 1,
    is_demo        boolean not null default false,   -- seeded rows are labelled, never passed off as real
    created_by     uuid references users (id),
    created_at     timestamptz not null default now(),
    updated_at     timestamptz not null default now()
);

-- Duplicate detection prefilters on a lat/long bounding box before scoring in
-- Python, so a plain btree index is enough — no PostGIS dependency.
create index if not exists civic_issues_geo_idx on civic_issues (latitude, longitude);
create index if not exists civic_issues_city_idx on civic_issues (lower(city), status);

-- -------------------------------------------------------- issue_support
-- One row per citizen interaction: "I'm affected" plus verification signals.
create table if not exists issue_support (
    id                uuid primary key default gen_random_uuid(),
    issue_id          uuid not null references civic_issues (id) on delete cascade,
    user_id           uuid references users (id),
    anon_key          text,               -- browser-local id when unauthenticated
    verification_type text not null,      -- affected | still_there | work_started | resolved | incorrect
    created_at        timestamptz not null default now()
);

-- One signal of each type per person per issue. NULL identities slip past a
-- UNIQUE index, so the API also pre-checks before inserting.
alter table issue_support
    drop constraint if exists issue_support_anon_uq,
    drop constraint if exists issue_support_user_uq;
alter table issue_support
    add constraint issue_support_anon_uq unique (issue_id, anon_key, verification_type),
    add constraint issue_support_user_uq unique (issue_id, user_id, verification_type);

-- -------------------------------------------------------- status_events
create table if not exists status_events (
    id         uuid primary key default gen_random_uuid(),
    issue_id   uuid not null references civic_issues (id) on delete cascade,
    status     text not null,
    source     text not null default 'system',   -- system | citizen | authority
    notes      text,
    created_at timestamptz not null default now()
);

create index if not exists status_events_issue_idx on status_events (issue_id, created_at);
