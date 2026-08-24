"""enable row level security on all application tables

Revision ID: a1c4e7f20b18
Revises: 8b6df31d0bb7
Create Date: 2026-08-24

Tables created through migrations do not get Row Level Security — only tables created via
the Supabase dashboard do. Every table therefore shipped with `rowsecurity = false`, and
Supabase exposes all of them over PostgREST at `/rest/v1/<table>`, authenticated by the
**anon** key. That key is publishable by design: it lives in client-side code and is meant
to be public. RLS off plus a public key means anyone can read and write `civic_issues`,
`users`, `feedback` and the rest directly, bypassing the API entirely — which would make
`affected_count`, `priority_score` and City Pulse trivially forgeable.

Enabling RLS with **no policies** is a deny-all for `anon` and `authenticated`. It is
deliberately not paired with policies: nothing is supposed to reach these tables except
this backend, and the backend connects as `postgres`, which carries `rolbypassrls` (as
does `service_role`, used for Storage). Verified on the live database before writing this.

If a client ever needs direct table access, add explicit policies then — but prefer
routing it through the API, where the vote-dedup and rate-limit rules actually live.
"""
from __future__ import annotations

from alembic import op

revision = "a1c4e7f20b18"
down_revision = "8b6df31d0bb7"
branch_labels = None
depends_on = None

# alembic_version is deliberately excluded: it holds no citizen data, and locking the
# migration bookkeeping table down is a good way to create a confusing outage later.
TABLES = (
    "users",
    "authorities",
    "civic_issues",
    "issue_support",
    "status_events",
    "feedback",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        # SQLite has no RLS. The local development path is a single-user file on disk
        # with no network listener, so there is nothing to deny.
        return
    for table in TABLES:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in TABLES:
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
