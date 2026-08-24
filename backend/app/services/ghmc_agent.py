"""GHMC Grievance Portal Automation Agent.

Automates the submission of civic grievances to the Greater Hyderabad Municipal
Corporation (GHMC) portal (https://igs.ghmc.gov.in/operator/send_otp_mobile) using
headless browser automation (Playwright).
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from fastapi import HTTPException

from ..config import get_settings
from ..models import CivicIssue
from .storage import LOCAL_UPLOAD_DIR

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
ZONE_CIRCLE_FILE = DATA_DIR / "ghmc_zone_circle.json"
TAXONOMY_FILE = DATA_DIR / "ghmc_civic_taxonomy.json"

# Sourced from Settings, not os.getenv: `.env` is read by pydantic-settings and
# never reaches os.environ, so a GHMC_MOCK_MODE line there would be ignored.
GHMC_PORTAL_URL = get_settings().ghmc_portal_url
GHMC_MOCK_MODE = get_settings().ghmc_mock_mode
SESSION_TTL_SECONDS = 900  # 15 min - the citizen reviews the filled form in between


# ---------------------------------------------------------------------------
# Data Loading & Hierarchy Resolvers
# ---------------------------------------------------------------------------

def _load_zone_circle_data() -> dict:
    if ZONE_CIRCLE_FILE.exists():
        try:
            return json.loads(ZONE_CIRCLE_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Could not read ghmc_zone_circle.json: %s", exc)
    return {"zones": []}


def _load_taxonomy_data() -> dict:
    if TAXONOMY_FILE.exists():
        try:
            return json.loads(TAXONOMY_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Could not read ghmc_civic_taxonomy.json: %s", exc)
    return {"categories": {}}


_ZONE_DATA = _load_zone_circle_data()
_TAXONOMY_DATA = _load_taxonomy_data()


def resolve_ghmc_zone_circle(ward: str | None, address: str | None) -> tuple[str, str]:
    """Resolve the most accurate GHMC Zone and Circle from ward/address."""
    text_to_search = f"{ward or ''} {address or ''}".lower()
    zones = _ZONE_DATA.get("zones", [])

    # 1. Direct circle match
    for item in zones:
        zone_name = item.get("zone", "")
        for circle in item.get("circles", []):
            if circle.lower() in text_to_search:
                return zone_name, circle

    # 2. Direct zone match
    for item in zones:
        zone_name = item.get("zone", "")
        if zone_name.lower() in text_to_search:
            circles = item.get("circles", [])
            return zone_name, circles[0] if circles else zone_name

    # 3. Default fallback for Hyderabad central
    return "Khairatabad", "Khairatabad"


def resolve_ghmc_category_subcategory(
    category: str, title: str | None = None, description: str | None = None
) -> tuple[str, str]:
    """Map AskMyCity category to GHMC Category and Subcategory."""
    cat = (category or "").lower()
    combined_text = f"{title or ''} {description or ''}".lower()

    if "pothole" in cat or "damaged_road" in cat:
        return "Engineering", "Repairs to Road (Pot holes)"
    elif "drainage" in cat:
        if "overflow" in combined_text:
            return "Engineering", "Overflowing of Nala / Drain"
        elif "water log" in combined_text:
            return "Engineering", "Water logging"
        return "Engineering", "Repairs of Nala / Drain"
    elif "water_leakage" in cat:
        return "Engineering", "Repairs of Nala / Drain"
    elif "streetlight" in cat:
        if "timer" in combined_text:
            return "Electrical", "Timer Settings of Street Lights"
        return "Electrical", "Non Glowing of Street Lights"
    elif "illegal_dumping" in cat:
        if "debris" in combined_text:
            return "Sanitation", "Dumping of un-authorized debris"
        return "Sanitation", "Bulk garbage dumps on roads"
    elif "garbage" in cat:
        if "burning" in combined_text:
            return "Sanitation", "Garbage Burning"
        elif "dustbin" in combined_text:
            return "Sanitation", "Dustbin Not Cleared"
        return "Sanitation", "Garbage Dump"
    elif "tree" in cat or "tree" in combined_text:
        if "branch" in combined_text:
            return "Urban Biodiversity", "Fallen Tree Branch"
        return "Urban Biodiversity", "Tree Fall"
    elif "encroachment" in cat or "encroach" in combined_text:
        return "Town Planning", "Encroachment of Roads"
    elif "dog" in combined_text or "animal" in combined_text:
        return "Veterinary", "Dog Menace"
    elif "mosquito" in combined_text:
        return "Entomology(Mosquitos)", "Mosquito Menace in the Locality"

    return "Sanitation", "Garbage Dump"


# ---------------------------------------------------------------------------
# Page helpers
# ---------------------------------------------------------------------------

# Selectors for the GHMC "Citizen Entry Form", ordered most- to least-specific.
NAME_SELECTORS = ["#name", "#txtName", "input[name*='citizen' i]", "input[name*='name' i]"]
ZONE_SELECTORS = ["#zone", "select#ddlZone", "select[name*='zone' i]"]
CIRCLE_SELECTORS = ["#circle", "select#ddlCircle", "select[name*='circle' i]"]
WARD_SELECTORS = ["#ward", "select#ddlWard", "select[name*='ward' i]"]
CATEGORY_SELECTORS = ["#category", "select#ddlCategory", "select[name*='category' i]"]
SUBCATEGORY_SELECTORS = [
    "#subcategory",
    "select#ddlSubCategory",
    "select[name*='subcat' i]",
    "select[name*='sub_cat' i]",
    "select[name*='sub' i]",
]
LANDMARK_SELECTORS = [
    "#landmark",
    "input[name*='landmark' i]",
    "input[name*='location' i]",
    "textarea[name*='address' i]",
]
DESCRIPTION_SELECTORS = [
    "#description",
    "textarea[name*='desc' i]",
    "textarea[name*='complaint' i]",
    "textarea[name*='grievance' i]",
    "textarea",
]
ALERT_SELECTOR = ".swal2-html-container, .swal2-title, .swal2-content, .alert, .error, .validation-summary-errors"

# GHMC rejects uploads over 3MB (stated on the form itself).
MAX_UPLOAD_BYTES = 3 * 1024 * 1024


async def _first_present(page: Any, selectors: list[str]) -> str | None:
    """Return the first selector that actually matches something on the page."""
    for sel in selectors:
        try:
            if await page.locator(sel).count() > 0:
                return sel
        except Exception:
            continue
    return None


async def _option_labels(page: Any, selector: str) -> list[str]:
    """Read the real option labels out of a live <select>, dropping placeholders."""
    try:
        labels = await page.locator(f"{selector} option").all_inner_texts()
    except Exception:
        return []
    out = []
    for label in labels:
        text = label.strip()
        if not text or text.lower() in ("select", "--select--", "-select-", "choose", "select one"):
            continue
        out.append(text)
    return out


async def _select_by_label(page: Any, selector: str, wanted: str | None) -> str | None:
    """Select `wanted` (case-insensitively) if the dropdown offers it. Returns what was set."""
    if not wanted:
        return None
    options = await _option_labels(page, selector)
    match = next((o for o in options if o.strip().lower() == wanted.strip().lower()), None)
    if match is None:
        match = next((o for o in options if wanted.strip().lower() in o.strip().lower()), None)
    if match is None:
        return None
    try:
        await page.select_option(selector, label=match)
        return match
    except Exception:
        return None


async def _selected_label(page: Any, selectors: list[str]) -> str:
    """What the dropdown currently shows — read back, not assumed."""
    sel = await _first_present(page, selectors)
    if not sel:
        return ""
    try:
        text = await page.locator(f"{sel} option:checked").first.inner_text()
        text = text.strip()
        return "" if text.lower().startswith("select") else text
    except Exception:
        return ""


async def _input_value(page: Any, selectors: list[str]) -> str:
    sel = await _first_present(page, selectors)
    if not sel:
        return ""
    try:
        return (await page.locator(sel).first.input_value()).strip()
    except Exception:
        return ""


async def _visible_alerts(page: Any) -> list[str]:
    """Any validation / error text the portal is currently showing."""
    messages = []
    try:
        count = await page.locator(ALERT_SELECTOR).count()
    except Exception:
        return messages
    for idx in range(count):
        try:
            node = page.locator(ALERT_SELECTOR).nth(idx)
            if not await node.is_visible():
                continue
            text = (await node.inner_text()).strip()
        except Exception:
            continue
        if text and text not in messages:
            messages.append(text)
    return messages


# The portal answers every action - success and validation alike - with a
# SweetAlert2 modal and never navigates. A success reads:
#   "Thanks for submitting the grievance. Your complaint ID: (2408266087001)."
SWAL_POPUP = ".swal2-popup, .swal2-container, .sweet-alert, .modal.show, .modal.in"
SWAL_TEXT = (
    ".swal2-html-container, .swal2-title, .swal2-content, "
    ".sweet-alert p, .sweet-alert h2, .modal.show .modal-body, .modal.in .modal-body"
)
SWAL_CONFIRM = ".swal2-confirm"

_ID_LABEL_RE = re.compile(
    r"(?:complaint|grievance|ticket|acknowledg?ment|reference)\s*(?:id|no\.?|number)?"
    r"\s*[:#-]?\s*\(?\s*([A-Z0-9][A-Z0-9\-_/]{5,19})\s*\)?",
    re.IGNORECASE,
)
_ID_DIGITS_RE = re.compile(r"\(\s*(\d{6,20})\s*\)|\b(\d{10,20})\b")

_REJECTION_WORDS = (
    "please enter",
    "please select",
    "required",
    "invalid",
    "incorrect",
    "not valid",
    "try again",
    "failed",
    "error",
)


def extract_complaint_id(text: str) -> str | None:
    """Pull GHMC's complaint ID out of a modal or page. None when there isn't one.

    Never invents a reference: a caller with None must say so rather than fill in
    a plausible-looking number (docs/PLAN.md data-honesty rules).
    """
    if not text:
        return None

    match = _ID_LABEL_RE.search(text)
    if match:
        candidate = match.group(1).strip(" .()")
        if any(ch.isdigit() for ch in candidate):
            return candidate

    match = _ID_DIGITS_RE.search(text)
    if match:
        return (match.group(1) or match.group(2)).strip()

    return None


def classify_submission(text: str) -> str:
    """'success' when GHMC's message carries a complaint ID, else 'rejected'."""
    if not text:
        return "rejected"
    lowered = text.lower()
    if extract_complaint_id(text) and not any(w in lowered for w in _REJECTION_WORDS):
        return "success"
    return "rejected"


async def _dismiss_map_overlay(page: Any) -> None:
    """Close the in-page 'This page can't load Google Maps correctly' overlay.

    It is a div, not a native dialog (it shows up in screenshots), so the page's
    dialog handler never sees it. Left open it can sit over the Submit button.
    """
    for sel in (".dismissButton", ".gm-err-container button", "div[class*='gm-err'] button"):
        try:
            node = page.locator(sel).first
            if await node.count() > 0 and await node.is_visible():
                await node.click(timeout=2000)
                return
        except Exception:
            continue


async def _click_entry_form_submit(page: Any) -> str | None:
    """Click the Citizen Entry Form's own Submit button.

    The page carries a second panel (Grievance Status) with its own Submit, and
    GHMC reuses element ids across cards, so neither `#btn` nor "the first
    input[type=submit]" identifies the right control. Anchor on the Grievance
    Description textarea instead and walk up to the nearest ancestor that holds a
    submit control - that ancestor is the entry-form card by construction.

    Returns a short description of what was clicked, or None if nothing was found.
    """
    desc_sel = await _first_present(page, DESCRIPTION_SELECTORS)

    if desc_sel:
        tagged = await page.evaluate(
            """(sel) => {
                const anchor = document.querySelector(sel);
                if (!anchor) return null;
                document.querySelectorAll('[data-amc-submit]')
                        .forEach(el => el.removeAttribute('data-amc-submit'));
                const isSubmit = (el) => {
                    const label = (el.value || el.innerText || '').trim();
                    const type = (el.getAttribute('type') || '').toLowerCase();
                    return type === 'submit' || /submit|save|send/i.test(label);
                };
                let node = anchor.parentElement;
                while (node) {
                    const hit = Array.from(
                        node.querySelectorAll('button, input[type=submit], input[type=button]')
                    ).find(isSubmit);
                    if (hit) {
                        hit.setAttribute('data-amc-submit', '1');
                        return hit.outerHTML.slice(0, 200);
                    }
                    node = node.parentElement;
                }
                return null;
            }""",
            desc_sel,
        )
        if tagged:
            await page.click("[data-amc-submit='1']", timeout=10000)
            logger.info("Clicked GHMC entry-form submit: %s", tagged)
            return tagged

        # Fallback: the <form> that contains the description field.
        form = page.locator("form").filter(has=page.locator(desc_sel))
        if await form.count() > 0:
            button = form.locator("button[type='submit'], input[type='submit'], button:has-text('Submit')")
            if await button.count() > 0:
                await button.first.click(timeout=10000)
                logger.info("Clicked GHMC submit via form filter on %s", desc_sel)
                return f"form submit near {desc_sel}"
            await form.first.evaluate("f => f.requestSubmit ? f.requestSubmit() : f.submit()")
            logger.info("Submitted GHMC form programmatically (no button found)")
            return "form.requestSubmit()"

    logger.warning("No entry-form submit control found on the GHMC page.")
    return None


async def _swal_text_now(page: Any) -> str | None:
    """The text of a modal that is on screen right now, without waiting."""
    try:
        popup = page.locator(SWAL_POPUP).first
        if await popup.count() == 0 or not await popup.is_visible():
            return None
        parts = await page.locator(SWAL_TEXT).all_inner_texts()
    except Exception:
        return None
    text = " ".join(part.strip() for part in parts if part.strip())
    return text or None


async def _read_swal(page: Any, timeout_ms: int = 20000) -> str | None:
    """Poll for GHMC's response modal.

    Polling rather than `wait_for_selector` because the entry form may POST and
    render its modal on the page that comes back — the selector wait can be lost
    across that navigation.
    """
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        text = await _swal_text_now(page)
        if text:
            return text
        try:
            await page.wait_for_timeout(500)
        except Exception:
            return None
    return None


async def _form_still_filled(page: Any) -> bool:
    """True when our description text is still sitting in the form.

    GHMC clears the entry form on a successful filing, so 'still filled' plus
    'no modal' is solid evidence that the submit simply did not happen — which
    is what makes the requestSubmit() fallback safe from double-filing.
    """
    sel = await _first_present(page, DESCRIPTION_SELECTORS)
    if not sel:
        return False
    try:
        return bool((await page.locator(sel).first.input_value()).strip())
    except Exception:
        return False


async def _force_submit_entry_form(page: Any) -> bool:
    """Post the entry form directly, bypassing an onclick that refuses to fire.

    GHMC gates its button with `onclick="return validate()"`; when that throws,
    the click is swallowed silently. Only called after `_form_still_filled`
    confirms nothing was submitted.
    """
    sel = await _first_present(page, DESCRIPTION_SELECTORS)
    if not sel:
        return False
    form = page.locator("form").filter(has=page.locator(sel))
    if await form.count() == 0:
        return False
    try:
        await form.first.evaluate("f => f.requestSubmit ? f.requestSubmit() : f.submit()")
        logger.info("Forced GHMC entry-form submit via requestSubmit().")
        return True
    except Exception as exc:
        logger.warning("Forced submit failed: %s", exc)
        return False


# ---------------------------------------------------------------------------
# Dedicated Playwright event loop
# ---------------------------------------------------------------------------
#
# Playwright drives the browser over a subprocess pipe. asyncio can only spawn
# subprocesses on a ProactorEventLoop on Windows, and `uvicorn --reload` installs
# the *Selector* policy (uvicorn/loops/asyncio.py) because its reloader needs it.
# Calling Playwright from the request loop therefore raises a bare
# NotImplementedError. So all browser work runs on our own loop in a background
# thread, which we create with the right policy regardless of the server's.

_pw_loop: asyncio.AbstractEventLoop | None = None
_pw_loop_lock = threading.Lock()


def _get_pw_loop() -> asyncio.AbstractEventLoop:
    """Return the shared Playwright loop, starting its thread on first use."""
    global _pw_loop
    with _pw_loop_lock:
        if _pw_loop is not None and not _pw_loop.is_closed():
            return _pw_loop

        ready = threading.Event()

        def _run() -> None:
            global _pw_loop
            if os.name == "nt":
                loop = asyncio.ProactorEventLoop()  # type: ignore[attr-defined]
            else:
                loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            _pw_loop = loop
            ready.set()
            loop.run_forever()

        threading.Thread(target=_run, name="ghmc-playwright", daemon=True).start()
        ready.wait(timeout=10)
        if _pw_loop is None:
            raise HTTPException(500, "Could not start the GHMC automation worker.")
        return _pw_loop


async def _in_pw_loop(coro):
    """Await a coroutine on the Playwright loop from whichever loop we are on."""
    future = asyncio.run_coroutine_threadsafe(coro, _get_pw_loop())
    return await asyncio.wrap_future(future)


def build_landmark(issue: CivicIssue) -> str:
    """The Landmark / location line, as typed into GHMC's form."""
    return issue.address or f"GPS: {issue.latitude:.5f}, {issue.longitude:.5f}"


def build_grievance_text(issue: CivicIssue) -> str:
    """The Grievance Description, as typed into GHMC's form.

    Shared by the automation and the manual handoff so the two can never drift:
    what we hand a citizen to paste is character-for-character what the agent
    would have entered. Deliberately not `complaint.generate_complaint()`, which
    drafts a formal letter for email channels rather than a description box.
    """
    return (
        f"{issue.title}\n\n{issue.description}\n\n"
        f"[Location: {build_landmark(issue)} | Reported via AskMyCity]"
    )


# ---------------------------------------------------------------------------
# Session Store & Automation Manager
# ---------------------------------------------------------------------------

@dataclass
class GhmcSession:
    session_id: str
    mobile_number: str
    created_at: float = field(default_factory=time.time)
    is_mock: bool = False
    otp_verified: bool = False
    prepared: dict[str, Any] | None = None
    temp_file_path: str | None = None
    console_errors: list[str] = field(default_factory=list)
    network_log: list[str] = field(default_factory=list)
    playwright_instance: Any = None
    browser: Any = None
    context: Any = None
    page: Any = None


class GhmcAgent:
    def __init__(self) -> None:
        self._sessions: dict[str, GhmcSession] = {}
        self._lock = threading.Lock()

    async def _cleanup_stale_sessions(self) -> None:
        now = time.time()
        stale_ids = [
            sid for sid, s in self._sessions.items()
            if now - s.created_at > SESSION_TTL_SECONDS
        ]
        for sid in stale_ids:
            session = self._sessions.pop(sid, None)
            if session:
                await self._close_session_resources(session)

    async def _close_session_resources(self, session: GhmcSession) -> None:
        try:
            if session.page:
                await session.page.close()
        except Exception:
            pass
        try:
            if session.context:
                await session.context.close()
        except Exception:
            pass
        try:
            if session.browser:
                await session.browser.close()
        except Exception:
            pass
        try:
            if session.playwright_instance:
                await session.playwright_instance.stop()
        except Exception:
            pass

    async def send_otp(self, mobile_number: str, mock: bool | None = None) -> str:
        """Initiate OTP request on GHMC portal (runs on the Playwright loop)."""
        return await _in_pw_loop(self._send_otp_impl(mobile_number, mock))

    async def _send_otp_impl(self, mobile_number: str, mock: bool | None = None) -> str:
        await self._cleanup_stale_sessions()
        use_mock = mock if mock is not None else GHMC_MOCK_MODE
        session_id = f"ghmc_sess_{uuid.uuid4().hex[:12]}"

        if use_mock:
            with self._lock:
                self._sessions[session_id] = GhmcSession(
                    session_id=session_id,
                    mobile_number=mobile_number,
                    is_mock=True,
                )
            return session_id

        # Live Playwright Automation
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise HTTPException(
                status_code=500,
                detail="Playwright is not installed on the server.",
            ) from exc

        pw = None
        browser = None
        context = None
        page = None
        try:
            pw = await async_playwright().start()
            browser = await pw.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--ignore-certificate-errors",
                ],
            )
            context = await browser.new_context(
                ignore_https_errors=True,
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 800},
            )
            page = await context.new_page()
            # The portal's map widget can raise a Google Maps alert; an unhandled
            # dialog freezes every later Playwright call, so always dismiss.
            page.on("dialog", lambda dialog: asyncio.ensure_future(dialog.dismiss()))
            # GHMC gates its Submit on `onclick="return validate()"`. A JS error
            # there fails silently in the UI, so keep the console for diagnosis.
            console_errors: list[str] = []
            page.on(
                "console",
                lambda msg: console_errors.append(msg.text[:300])
                if msg.type == "error"
                else None,
            )
            page.on("pageerror", lambda exc: console_errors.append(str(exc)[:300]))
            # Whether the browser actually posted anything is the difference
            # between "GHMC rejected it" and "the click did nothing".
            network_log: list[str] = []
            page.on(
                "request",
                lambda req: network_log.append(f"{req.method} {req.url[:120]}")
                if req.method == "POST"
                else None,
            )

            logger.info("Navigating to GHMC portal: %s", GHMC_PORTAL_URL)
            await page.goto(GHMC_PORTAL_URL, timeout=25000, wait_until="domcontentloaded")

            # Look for mobile number input: #mbno or similar selector
            mb_selector = None
            for sel in ["#mbno", "input[name='mbno']", "input[type='tel']", "input[name*='mobile' i]"]:
                if await page.locator(sel).count() > 0:
                    mb_selector = sel
                    break

            if not mb_selector:
                mb_selector = "input[type='text'], input[type='number']"

            await page.fill(mb_selector, mobile_number)

            # Click send OTP button specifically inside the mobile number form
            mobile_form = page.locator("form").filter(has=page.locator(mb_selector))
            if await mobile_form.count() > 0 and await mobile_form.locator("#btn, button[type='submit'], input[type='submit']").count() > 0:
                await mobile_form.locator("#btn, button[type='submit'], input[type='submit']").first.click()
            elif await page.locator("#btn").count() > 0:
                await page.locator("#btn").first.click()
            else:
                await page.keyboard.press("Enter")

            # Wait briefly for server response or alert modal
            await page.wait_for_timeout(2500)

            # Check if GHMC displayed a SweetAlert / dialog message (e.g. rate limit / invalid number)
            swal = page.locator(".swal2-html-container, .swal2-title, .swal2-content, .alert")
            if await swal.count() > 0:
                for idx in range(await swal.count()):
                    alert_text = (await swal.nth(idx).inner_text()).strip()
                    if alert_text:
                        logger.warning("GHMC portal returned alert: %s", alert_text)
                        # Clean up browser before raising
                        await page.close()
                        await context.close()
                        await browser.close()
                        await pw.stop()
                        raise HTTPException(
                            status_code=400,
                            detail=f"GHMC Portal: {alert_text}",
                        )

            session = GhmcSession(
                session_id=session_id,
                mobile_number=mobile_number,
                is_mock=False,
                playwright_instance=pw,
                browser=browser,
                context=context,
                page=page,
                console_errors=console_errors,
                network_log=network_log,
            )

            with self._lock:
                self._sessions[session_id] = session

            return session_id

        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Error in GHMC send_otp: %s", exc, exc_info=True)
            if page:
                try:
                    await page.close()
                except Exception:
                    pass
            if context:
                try:
                    await context.close()
                except Exception:
                    pass
            if browser:
                try:
                    await browser.close()
                except Exception:
                    pass
            if pw:
                try:
                    await pw.stop()
                except Exception:
                    pass

            raise HTTPException(
                status_code=502,
                detail=f"Could not connect to GHMC Grievance portal: {exc}. Please check your connection or try again shortly.",
            ) from exc

    # -- Step 2: verify the OTP and FILL the form (never submits) ----------

    async def verify_otp(
        self, session_id: str, otp: str, issue: CivicIssue
    ) -> dict[str, Any]:
        """Verify the OTP and fill the grievance form, leaving it unsubmitted."""
        return await _in_pw_loop(self._verify_otp_impl(session_id, otp, issue))

    async def _verify_otp_impl(
        self, session_id: str, otp: str, issue: CivicIssue
    ) -> dict[str, Any]:
        with self._lock:
            session = self._sessions.get(session_id)

        if not session:
            raise HTTPException(
                status_code=400,
                detail="OTP session expired or invalid. Please request a new OTP.",
            )

        zone, circle = resolve_ghmc_zone_circle(issue.ward, issue.address)
        cat, subcat = resolve_ghmc_category_subcategory(
            issue.category, issue.title, issue.description
        )
        landmark_text = build_landmark(issue)
        desc_text = build_grievance_text(issue)

        if session.is_mock:
            prepared = {
                "citizen_name": "",
                "mobile_number": session.mobile_number,
                "zone": zone,
                "circle": circle,
                "ward": "",
                "category": cat,
                "subcategory": subcat,
                "landmark": landmark_text,
                "description": desc_text,
                "photo_attached": False,
                "photo_note": "Simulation: no file was attached.",
            }
            session.otp_verified = True
            session.prepared = prepared
            return {
                "status": "ready_for_review",
                "prepared": prepared,
                "available_wards": ["Ward 1 (simulated)", "Ward 2 (simulated)"],
                "preview_image": None,
                "is_mock": True,
            }

        page = session.page
        try:
            # 1. OTP
            otp_selector = await _first_present(
                page,
                ["#OTP", "#otp", "input[name='otp']", "input[name*='otp' i]", "input[placeholder*='otp' i]"],
            ) or "input[type='number'], input[type='text']"

            await page.fill(otp_selector, otp)

            otp_form = page.locator("form").filter(has=page.locator(otp_selector))
            if await otp_form.count() > 0 and await otp_form.locator("#btn, button[type='submit'], input[type='submit']").count() > 0:
                await otp_form.locator("#btn, button[type='submit'], input[type='submit']").first.click()
            elif await page.locator("#btn").count() > 0:
                await page.locator("#btn").last.click()
            else:
                await page.keyboard.press("Enter")

            await page.wait_for_timeout(3000)

            for alert_text in await _visible_alerts(page):
                if any(w in alert_text.lower() for w in ["invalid", "incorrect", "wrong", "fail", "expired"]):
                    raise HTTPException(status_code=400, detail=f"GHMC Portal: {alert_text}")

            # 2. Zone -> Circle -> Ward cascade. Each level repopulates the next
            #    over AJAX, so read the options back rather than assuming them.
            zone_sel = await _first_present(page, ZONE_SELECTORS)
            if zone_sel:
                await _select_by_label(page, zone_sel, zone)
                await page.wait_for_timeout(1200)

            circle_sel = await _first_present(page, CIRCLE_SELECTORS)
            if circle_sel:
                await _select_by_label(page, circle_sel, circle)
                await page.wait_for_timeout(1200)

            # Ward is required on the GHMC form and we have no reliable ward map,
            # so we offer the portal's own list and let the citizen choose.
            available_wards: list[str] = []
            ward_sel = await _first_present(page, WARD_SELECTORS)
            if ward_sel:
                available_wards = await _option_labels(page, ward_sel)
                await _select_by_label(page, ward_sel, issue.ward)
                await page.wait_for_timeout(600)

            # 3. Category -> Subcategory cascade
            cat_sel = await _first_present(page, CATEGORY_SELECTORS)
            if cat_sel:
                await _select_by_label(page, cat_sel, cat)
                await page.wait_for_timeout(1200)

            subcat_sel = await _first_present(page, SUBCATEGORY_SELECTORS)
            if subcat_sel:
                await _select_by_label(page, subcat_sel, subcat)
                await page.wait_for_timeout(600)

            # 4. Landmark and description
            landmark_input = await _first_present(page, LANDMARK_SELECTORS)
            if landmark_input:
                try:
                    await page.fill(landmark_input, landmark_text)
                except Exception:
                    pass

            desc_input = await _first_present(page, DESCRIPTION_SELECTORS)
            if desc_input:
                try:
                    await page.fill(desc_input, desc_text)
                except Exception:
                    pass

            # 5. Photo. GHMC caps uploads at 3MB and accepts jpg/jpeg/png/pdf only.
            temp_file_path = None
            photo_attached = False
            photo_note = "No photo on this report." if not issue.image_url else ""
            if issue.image_url:
                try:
                    file_input = await _first_present(page, ["input[type='file']"])
                    if not file_input:
                        photo_note = "GHMC form has no upload field on this page."
                    else:
                        image_path = None
                        if issue.image_url.startswith("/uploads/"):
                            local_path = LOCAL_UPLOAD_DIR / issue.image_url.removeprefix("/uploads/")
                            if local_path.exists():
                                image_path = str(local_path)

                        if not image_path and issue.image_url.startswith("http"):
                            async with httpx.AsyncClient() as client:
                                res = await client.get(issue.image_url, timeout=10)
                                if res.status_code == 200:
                                    ext = ".jpg"
                                    if "image/png" in res.headers.get("content-type", ""):
                                        ext = ".png"
                                    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
                                    temp_file.write(res.content)
                                    temp_file.close()
                                    temp_file_path = temp_file.name
                                    image_path = temp_file_path

                        if not image_path:
                            photo_note = "Photo could not be fetched for upload."
                        elif os.path.getsize(image_path) > MAX_UPLOAD_BYTES:
                            photo_note = "Photo is over GHMC's 3MB upload limit, so it was left off."
                        else:
                            await page.set_input_files(file_input, image_path)
                            photo_attached = True
                except Exception as img_exc:
                    logger.warning("Could not attach photo to GHMC form: %s", img_exc)
                    photo_note = f"Photo could not be attached: {img_exc}"

            session.temp_file_path = temp_file_path

            # 6. Read the form back. `prepared` describes what is actually on the
            #    page now — the screenshot and these values must agree.
            prepared = {
                "citizen_name": await _input_value(page, NAME_SELECTORS),
                "mobile_number": await _input_value(page, ["input[name*='mobile' i]", "#mbno", "input[type='tel']"])
                or session.mobile_number,
                "zone": await _selected_label(page, ZONE_SELECTORS) or zone,
                "circle": await _selected_label(page, CIRCLE_SELECTORS) or circle,
                "ward": await _selected_label(page, WARD_SELECTORS),
                "category": await _selected_label(page, CATEGORY_SELECTORS) or cat,
                "subcategory": await _selected_label(page, SUBCATEGORY_SELECTORS) or subcat,
                "landmark": landmark_text,
                "description": desc_text,
                "photo_attached": photo_attached,
                "photo_note": photo_note,
            }

            # 7. Proof: a screenshot of the filled, unsubmitted form
            preview_image = None
            try:
                shot = await page.screenshot(full_page=True, type="jpeg", quality=70)
                preview_image = "data:image/jpeg;base64," + base64.b64encode(shot).decode("ascii")
            except Exception as shot_exc:
                logger.warning("Could not capture GHMC form preview: %s", shot_exc)

            session.otp_verified = True
            session.prepared = prepared

            return {
                "status": "ready_for_review",
                "prepared": prepared,
                "available_wards": available_wards,
                "preview_image": preview_image,
                "is_mock": False,
            }

        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Error preparing GHMC grievance form: %s", exc, exc_info=True)
            with self._lock:
                self._sessions.pop(session_id, None)
            await self._close_session_resources(session)
            raise HTTPException(
                status_code=502,
                detail=f"Could not fill the grievance form on the GHMC portal: {exc}",
            ) from exc

    # -- Step 3: the citizen presses submit ---------------------------------

    async def submit(
        self,
        session_id: str,
        citizen_name: str | None = None,
        ward: str | None = None,
    ) -> dict[str, Any]:
        """Submit the reviewed form. Only ever reached from an explicit citizen action."""
        return await _in_pw_loop(self._submit_impl(session_id, citizen_name, ward))

    async def _submit_impl(
        self,
        session_id: str,
        citizen_name: str | None = None,
        ward: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            session = self._sessions.get(session_id)

        if not session:
            raise HTTPException(
                status_code=400,
                detail="Your GHMC session expired before submission. Please start again.",
            )

        if not session.otp_verified:
            raise HTTPException(
                status_code=400,
                detail="This session has not completed OTP verification yet.",
            )

        prepared = dict(session.prepared or {})
        if citizen_name:
            prepared["citizen_name"] = citizen_name
        if ward:
            prepared["ward"] = ward
        routing = {
            k: prepared.get(k) for k in ("zone", "circle", "ward", "category", "subcategory")
        }

        if session.is_mock:
            with self._lock:
                self._sessions.pop(session_id, None)
            return {
                "status": "simulated",
                "ghmc_ticket_id": f"MOCK-{uuid.uuid4().hex[:8].upper()}",
                "is_mock": True,
                "result_image": None,
                **routing,
                "message": (
                    "Simulated submission (GHMC_MOCK_MODE is on). Nothing was sent to GHMC, "
                    "and this reference is not a real grievance ID."
                ),
            }

        page = session.page
        try:
            # Last-mile fields the citizen supplied on the review screen.
            if citizen_name:
                name_sel = await _first_present(page, NAME_SELECTORS)
                if name_sel:
                    await page.fill(name_sel, citizen_name)
            if ward:
                ward_sel = await _first_present(page, WARD_SELECTORS)
                if ward_sel:
                    await _select_by_label(page, ward_sel, ward)

            await _dismiss_map_overlay(page)

            # Everything from here is attributable to this submit, not page load.
            session.console_errors.clear()
            posts_before = len(session.network_log)
            url_before = page.url

            clicked = await _click_entry_form_submit(page)
            swal_text = await _read_swal(page)

            # A button whose onclick throws swallows the click silently. If the
            # form is untouched and nothing was posted, submit it directly.
            forced = False
            if (
                not swal_text
                and page.url == url_before
                and len(session.network_log) == posts_before
                and await _form_still_filled(page)
            ):
                forced = await _force_submit_entry_form(page)
                if forced:
                    swal_text = await _read_swal(page, timeout_ms=20000)

            # Screenshot with the modal still open - that is the proof.
            result_image = None
            try:
                shot = await page.screenshot(full_page=True, type="jpeg", quality=70)
                result_image = "data:image/jpeg;base64," + base64.b64encode(shot).decode("ascii")
            except Exception:
                pass

            try:
                confirm = page.locator(SWAL_CONFIRM).first
                if await confirm.count() > 0 and await confirm.is_visible():
                    await confirm.click(timeout=3000)
            except Exception:
                pass

            if swal_text:
                logger.info("GHMC responded: %s", swal_text)
                outcome = classify_submission(swal_text)
                ticket_id = extract_complaint_id(swal_text)

                if outcome == "success" and ticket_id:
                    with self._lock:
                        self._sessions.pop(session_id, None)
                    await self._cleanup_session(session)
                    return {
                        "status": "success",
                        "ghmc_ticket_id": ticket_id,
                        "is_mock": False,
                        "result_image": result_image,
                        **routing,
                        "message": f"GHMC accepted the grievance. Complaint ID: {ticket_id}",
                    }

                # GHMC said something else - its own words, and nothing filed.
                # Keep the session so the citizen can correct a field and retry.
                return {
                    "status": "rejected",
                    "ghmc_ticket_id": None,
                    "is_mock": False,
                    "result_image": result_image,
                    **routing,
                    "message": f"Not submitted. GHMC said: {swal_text}",
                }

            # No modal at all. Last resort: scan the page itself.
            page_text = ""
            try:
                page_text = await page.inner_text("body")
            except Exception:
                pass
            ticket_id = extract_complaint_id(page_text)

            if ticket_id:
                with self._lock:
                    self._sessions.pop(session_id, None)
                await self._cleanup_session(session)
                return {
                    "status": "success",
                    "ghmc_ticket_id": ticket_id,
                    "is_mock": False,
                    "result_image": result_image,
                    **routing,
                    "message": f"GHMC accepted the grievance. Complaint ID: {ticket_id}",
                }

            if not clicked:
                detail = "we could not find the Submit button on GHMC's form."
            else:
                detail = "GHMC did not respond to the submission."

            posts = session.network_log[posts_before:]
            evidence = [
                f"clicked: {clicked}" if clicked else "clicked: nothing",
                f"forced-submit: {'yes' if forced else 'no'}",
                f"posts since click: {len(posts)}" + (f" ({posts[-1]})" if posts else ""),
                f"url: {'unchanged' if page.url == url_before else page.url[:120]}",
            ]
            if session.console_errors:
                evidence.append(f"js errors on submit: {'; '.join(session.console_errors[-3:])}")

            logger.warning("GHMC submission produced no response. %s", " | ".join(evidence))
            detail += " [" + " | ".join(evidence) + "]"
            return {
                "status": "rejected",
                "ghmc_ticket_id": None,
                "is_mock": False,
                "result_image": result_image,
                **routing,
                "message": f"Not submitted - {detail}",
            }

        except Exception as exc:
            logger.error("Error submitting GHMC grievance: %s", exc, exc_info=True)
            with self._lock:
                self._sessions.pop(session_id, None)
            await self._cleanup_session(session)
            raise HTTPException(
                status_code=502,
                detail=f"Failed to complete submission on the GHMC portal: {exc}",
            ) from exc

    async def _cleanup_session(self, session: GhmcSession) -> None:
        """Close the browser and drop the temp upload for a finished session."""
        if session.temp_file_path and os.path.exists(session.temp_file_path):
            try:
                os.unlink(session.temp_file_path)
            except Exception:
                pass
        await self._close_session_resources(session)


# Singleton agent instance
ghmc_agent = GhmcAgent()
