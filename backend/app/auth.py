"""Optional Supabase authentication.

Why this exists: `affected_count` drives `priority_score`, which drives City Pulse — the
numbers the product asks citizens and judges to trust. Today the only identity is
`anon_key`, a localStorage UUID that stops honest double-clicks and nothing else.
`docs/TECH_STACK.md` calls auth "required before priority scores can be treated as
evidence", and this is that.

Deliberately *optional*, in two senses:

  * If `SUPABASE_JWT_SECRET` is unset, auth is off and every request is anonymous. The
    zero-credential local path documented in the README keeps working unchanged; a
    teammate can still clone and run in two minutes.
  * Even with auth on, endpoints do not require a token. A signed-in citizen gets a
    durable identity (`user_id`, which survives clearing browser storage and cannot be
    forged); an anonymous one still gets `anon_key`. Requiring a phone number to report
    a pothole would cost more reports than it would save in vote quality.

Supabase signs its access tokens HS256 with the project's JWT secret and sets
`aud: "authenticated"`, so verification needs no network call and no Supabase SDK.
"""
from __future__ import annotations

from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException

from .config import get_settings

# Supabase's audience claim for a signed-in end user (as opposed to anon/service keys).
EXPECTED_AUDIENCE = "authenticated"


@dataclass(frozen=True)
class AuthedUser:
    """The subset of a verified Supabase token this app actually uses."""

    id: str
    phone: str | None
    email: str | None

    @property
    def contact(self) -> str | None:
        return self.phone or self.email


def auth_enabled() -> bool:
    return bool(get_settings().supabase_jwt_secret)


def _decode(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience=EXPECTED_AUDIENCE,
            # Signature, expiry and audience are all mandatory. A token that merely
            # decodes is not a token that authenticates.
            options={"require": ["exp", "sub"], "verify_signature": True},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(401, f"Invalid or expired session: {exc}") from exc


def optional_user(authorization: str | None = Header(default=None)) -> AuthedUser | None:
    """Verify a bearer token if one is present. Absence is not an error.

    A *malformed or expired* token is still a 401 — silently downgrading it to anonymous
    would hide a broken sign-in from the citizen and quietly split their identity in two.
    """
    if authorization is None:
        return None

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Authorization header must be 'Bearer <token>'.")

    if not auth_enabled():
        # A token arrived but the server cannot check it. Failing loudly beats accepting
        # an unverified identity that would then be written into the vote record.
        raise HTTPException(
            503, "Authentication is not configured on this server (SUPABASE_JWT_SECRET unset)."
        )

    claims = _decode(token)
    return AuthedUser(
        id=str(claims["sub"]),
        phone=claims.get("phone") or None,
        email=claims.get("email") or None,
    )


def required_user(user: AuthedUser | None = Depends(optional_user)) -> AuthedUser:
    """For endpoints that must not be anonymous. Nothing uses this yet — it is here so
    the first such endpoint does not have to invent its own convention."""
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user
