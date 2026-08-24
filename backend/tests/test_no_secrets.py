"""The pre-commit credential guard (`scripts/no_secrets.py`).

A guard that cries wolf is worse than no guard: the first false positive teaches everyone
to reach for `--no-verify`, and after that it protects nothing. So the false-negative
cases (does it catch real keys?) and the false-positive cases (does it stay quiet on a
clean template?) matter equally here.

One test exists for a specific reason. An ad-hoc script used `\\s*=\\s*` to read these
files, and under `re.MULTILINE` `\\s` matches newlines — so an empty `KEY=` swallowed the
following line and reported it as the value. That misreading destroyed a working `.env`.
`test_empty_assignment_does_not_capture_the_next_line` pins it.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from no_secrets import check, is_placeholder  # noqa: E402

TEMPLATE = ".env.example"
CODE = "backend/app/config.py"

CLEAN_TEMPLATE = """\
# ---------- AI provider ----------
AI_PROVIDER=mock
OPENROUTER_API_KEY=
OPENROUTER_MODEL=stealth/ox-alpha

# ---------- Supabase ----------
SUPABASE_URL=
SUPABASE_SERVICE_KEY=
SUPABASE_BUCKET=civic-photos
SUPABASE_JWT_SECRET=

# ---------- Geocoding ----------
NOMINATIM_USER_AGENT=AskMyCity/0.1 (contact@example.com)
"""

REMOTE_DB_URL = (
    "postgresql+psycopg://postgres.abc:s3cr3t"
    "@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
)


def _line_of(problem: str) -> int:
    """Problems read `path:line  label`; pull the line number out."""
    return int(re.match(r".*?:(\d+)\s", problem).group(1))


class TestStaysQuietWhenItShould:
    def test_a_clean_template_passes(self):
        assert check(TEMPLATE, CLEAN_TEMPLATE) == []

    def test_empty_assignment_does_not_capture_the_next_line(self):
        """The regression. `SUPABASE_URL=` followed by another assignment must not be
        read as SUPABASE_URL holding that next line."""
        content = "SUPABASE_URL=\nSUPABASE_BUCKET=civic-photos\n"
        assert check(TEMPLATE, content) == []

    def test_a_run_of_empty_assignments_stays_quiet(self):
        content = "SUPABASE_URL=\nSUPABASE_SERVICE_KEY=\nSUPABASE_JWT_SECRET=\nAI_PROVIDER=mock\n"
        assert check(TEMPLATE, content) == []

    @pytest.mark.parametrize(
        "value",
        [
            "https://PROJECT.supabase.co",
            "postgresql+psycopg://postgres:PASSWORD@db.PROJECT.supabase.co:5432/postgres",
            "your-key-here",
            "<service_role key>",
        ],
    )
    def test_placeholders_pass(self, value):
        assert check(TEMPLATE, f"SUPABASE_URL={value}\n") == [], value

    def test_a_commented_placeholder_passes(self):
        content = (
            "# DATABASE_URL=postgresql+psycopg://postgres:PASSWORD"
            "@db.PROJECT.supabase.co:5432/postgres\n"
        )
        assert check(TEMPLATE, content) == []

    def test_a_local_database_url_passes(self):
        """docker-compose credentials for localhost are legitimately committed."""
        content = "DATABASE_URL=postgresql+psycopg://askmycity:askmycity@localhost:5432/askmycity\n"
        assert check(CODE, content) == []

    def test_prose_mentioning_a_variable_name_passes(self):
        content = 'raise ValueError("OPENROUTER_API_KEY is required when AI_PROVIDER=openrouter")\n'
        assert check(CODE, content) == []

    def test_the_repos_real_template_is_clean(self):
        """Guards against the template drifting back into carrying values."""
        path = Path(__file__).resolve().parents[2] / ".env.example"
        assert check(".env.example", path.read_text(encoding="utf-8")) == []


class TestCatchesWhatItShould:
    @pytest.mark.parametrize(
        "value,label",
        [
            ("sk-or-v1-" + "a" * 64, "OpenRouter API key"),
            ("sk-ant-api03-" + "b" * 40, "Anthropic API key"),
            ("sb_secret_" + "c" * 32, "Supabase secret key"),
            ("sb_publishable_" + "d" * 31, "Supabase publishable key"),
        ],
    )
    def test_known_credential_prefixes_in_any_file(self, value, label):
        problems = check(CODE, f'KEY = "{value}"\n')
        assert any(label in p for p in problems), problems

    def test_a_jwt_is_caught(self):
        jwt = "eyJ" + "a" * 30 + "." + "b" * 30 + ".sig"
        assert check(CODE, f"key={jwt}\n")

    def test_a_password_bearing_remote_database_url_is_caught(self):
        assert check(CODE, f"DATABASE_URL={REMOTE_DB_URL}\n")

    def test_a_real_project_url_in_the_template_is_caught(self):
        problems = check(TEMPLATE, "SUPABASE_URL=https://lixdofbxbonvjgxtjuxt.supabase.co\n")
        assert any("real value in a tracked template" in p for p in problems), problems

    def test_a_real_credential_is_flagged_even_when_commented_out(self):
        """Deliberate. Commenting a line out does not remove the credential from the
        file, and a reviewer skimming a diff will not notice the `#`."""
        assert check(TEMPLATE, f"# DATABASE_URL={REMOTE_DB_URL}\n"), (
            "a commented-out real password is still a leak"
        )

    def test_reports_the_line_number(self):
        content = CLEAN_TEMPLATE.replace(
            "OPENROUTER_API_KEY=", "OPENROUTER_API_KEY=sk-or-v1-" + "e" * 64
        )
        problems = check(TEMPLATE, content)
        assert problems
        assert all(_line_of(p) == 3 for p in problems), problems

    def test_the_exact_three_lines_that_got_through_before(self):
        """End-to-end reproduction of both real incidents in one template."""
        content = (
            "OPENROUTER_API_KEY=sk-or-v1-" + "f" * 64 + "\n"
            "SUPABASE_URL=https://lixdofbxbonvjgxtjuxt.supabase.co\n"
            "SUPABASE_SERVICE_KEY=sb_publishable_" + "g" * 31 + "\n"
        )
        problems = check(TEMPLATE, content)
        assert {_line_of(p) for p in problems} == {1, 2, 3}, problems


class TestPlaceholderDetection:
    @pytest.mark.parametrize("value", ["PROJECT", "PASSWORD", "<x>", "your-key", "changeme"])
    def test_recognised(self, value):
        assert is_placeholder(value)

    def test_a_real_looking_value_is_not_a_placeholder(self):
        assert not is_placeholder("https://lixdofbxbonvjgxtjuxt.supabase.co")

class TestRobustness:
    """A guard that crashes blocks every commit, which is worse than no guard.

    Regression: `staged_content` used `subprocess.run(text=True)` with no explicit
    encoding, so git output was decoded with the locale codec — cp1252 on Windows. Any
    staged file containing a UTF-8 byte outside that range killed the reader thread,
    left stdout as None, and took the hook down with an AttributeError. It fired on a
    real merge, on a file containing an em dash.
    """

    def test_non_ascii_content_does_not_crash_the_check(self):
        content = "# AskMyCity — an em dash, a ₹ sign, and a 🚧 emoji\nAI_PROVIDER=mock\n"
        assert check(TEMPLATE, content) == []

    def test_non_ascii_alongside_a_real_secret_still_flags_it(self):
        content = (
            "# — unicode preamble ₹🚧\n"
            "OPENROUTER_API_KEY=sk-or-v1-" + "a" * 64 + "\n"
        )
        problems = check(TEMPLATE, content)
        assert any("OpenRouter" in p for p in problems), problems

    def test_empty_content_is_handled(self):
        """`staged_content` returns "" for a deleted or unreadable path."""
        assert check(TEMPLATE, "") == []

    def test_git_helper_never_returns_none(self):
        """The AttributeError came from None.splitlines(); the helper must return str."""
        from no_secrets import _git

        assert isinstance(_git(["rev-parse", "--short", "HEAD"]), str)
        assert isinstance(_git(["cat-file", "-p", "definitely-not-an-object"]), str)
