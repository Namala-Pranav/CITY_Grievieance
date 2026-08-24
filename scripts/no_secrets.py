#!/usr/bin/env python3
"""Block a commit that would put a real credential into a tracked file.

Why this exists: it has already happened twice on this repo. An OpenRouter key and a
Supabase project URL plus publishable key were both pasted into `.env.example` — the
tracked template — instead of `backend/.env`, and both got committed. GitHub's push
protection caught the first; nothing caught the second.

Two checks run against the *staged* content, so it fires before the commit exists:

  1. Known credential prefixes anywhere in a tracked file.
  2. Any non-empty assignment to a credential-shaped variable in a `.env*.example`
     template. Templates document shape; they must never carry a value. Placeholders
     are allowed, so `PROJECT`, `PASSWORD`, `<...>` and the like pass.

Install:  python scripts/no_secrets.py --install
Bypass:   git commit --no-verify   (do this only if you are certain it is a false positive)
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

# Prefixes that are credentials by construction, not by guesswork.
CREDENTIAL_PATTERNS = [
    (re.compile(r"sk-or-v1-[A-Za-z0-9]{16,}"), "OpenRouter API key"),
    (re.compile(r"sk-ant-[A-Za-z0-9\-_]{16,}"), "Anthropic API key"),
    (re.compile(r"sb_secret_[A-Za-z0-9\-_]{16,}"), "Supabase secret key"),
    (re.compile(r"sb_publishable_[A-Za-z0-9\-_]{16,}"), "Supabase publishable key"),
    (re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}\."), "JWT (Supabase key or token)"),
    (re.compile(r"postgres(?:ql)?(?:\+\w+)?://[^:\s]+:[^@\s]+@(?!localhost|127\.0\.0\.1|db\b)"),
     "database URL with an embedded password"),
]

# Variables whose value is always a credential or an environment-specific endpoint.
# [ 	]* deliberately, never \s*: under re.MULTILINE, \s matches newlines, so
# `KEY=` followed by another line captures that next line as if it were the value.
# This is matched per-line here, so it would be safe either way -- but the pattern is
# copied elsewhere, and that exact mistake has already destroyed a working .env once.
SENSITIVE_VARS = re.compile(
    r"^(?:OPENROUTER_API_KEY|ANTHROPIC_API_KEY|SUPABASE_URL|SUPABASE_SERVICE_KEY"
    r"|SUPABASE_JWT_SECRET|DATABASE_URL|SUPABASE_ANON_KEY)[ 	]*=[ 	]*(\S.*)$"
)

# A value containing any of these reads as a placeholder, not a real credential.
PLACEHOLDER_TOKENS = (
    "PROJECT", "PASSWORD", "REGION", "example.com", "<", "your-", "YOUR_",
    "changeme", "xxx", "XXX", "...",
)

TEMPLATE = re.compile(r"(^|/)\.env[\w.]*\.example$|(^|/)\.env\.sample$")


# Decode explicitly. `text=True` alone uses the locale encoding, which on Windows is
# cp1252 — so any staged file containing a UTF-8 byte outside that range crashed the
# reader thread, left stdout as None, and took the whole hook down with an
# AttributeError. A guard that dies on an em dash blocks every commit, which is worse
# than no guard at all.
def _git(args: list[str]) -> str:
    out = subprocess.run(
        ["git", *args], capture_output=True, encoding="utf-8", errors="replace"
    )
    return out.stdout or "" if out.returncode == 0 else ""


def staged_files() -> list[str]:
    return [line for line in _git(
        ["diff", "--cached", "--name-only", "--diff-filter=ACMR"]
    ).splitlines() if line.strip()]


def staged_content(path: str) -> str:
    return _git(["show", f":{path}"])


def is_placeholder(value: str) -> bool:
    return any(token in value for token in PLACEHOLDER_TOKENS)


def check(path: str, content: str) -> list[str]:
    problems: list[str] = []

    for line_no, line in enumerate(content.splitlines(), start=1):
        for pattern, label in CREDENTIAL_PATTERNS:
            if pattern.search(line):
                problems.append(f"{path}:{line_no}  {label}")

        if TEMPLATE.search(path.replace("\\", "/")):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            match = SENSITIVE_VARS.match(stripped)
            if match and not is_placeholder(match.group(1)):
                name = stripped.split("=", 1)[0]
                problems.append(
                    f"{path}:{line_no}  {name} has a real value in a tracked template"
                )

    return problems


def install() -> int:
    root = Path(__file__).resolve().parents[1]
    hook = root / ".git" / "hooks" / "pre-commit"
    if not hook.parent.exists():
        print("No .git/hooks directory — is this a git repository?", file=sys.stderr)
        return 1
    hook.write_text(
        "#!/bin/sh\n"
        '# Installed by scripts/no_secrets.py --install\n'
        'exec python "$(git rev-parse --show-toplevel)/scripts/no_secrets.py"\n',
        encoding="utf-8",
        newline="\n",
    )
    hook.chmod(0o755)
    print(f"Installed pre-commit hook at {hook}")
    return 0


def main() -> int:
    if "--install" in sys.argv:
        return install()

    problems: list[str] = []
    for path in staged_files():
        problems.extend(check(path, staged_content(path)))

    if not problems:
        return 0

    print("\nCommit blocked: credential material in a tracked file.\n", file=sys.stderr)
    for problem in problems:
        print(f"  {problem}", file=sys.stderr)
    print(
        "\nReal values belong in backend/.env, which is gitignored.\n"
        "Templates (.env.example) document shape only.\n"
        "If this is genuinely a false positive: git commit --no-verify\n",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
