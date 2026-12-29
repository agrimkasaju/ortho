"""Outreach intent detection, personal voice rules, and applied-job lookup."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re

from ortho.config import DEFAULT_CONFIG, OrthoConfig

logger = logging.getLogger("ortho.brain.outreach_voice")

_NOT_LINKEDIN_PATTERNS = (
    r"\b(?:not|no|isn'?t|aren'?t|don'?t|never|stop)\b[^.\n]{0,30}\blinkedin\b",
    r"\blinkedin\b[^.\n]{0,20}\b(?:not|no)\b",
    r"\bnot\s+(?:a\s+)?(?:linkedin|connection\s+(?:note|request))\b",
)

_EMAIL_PATTERNS = (
    r"\bcold\s+e-?mail\b",
    r"\bdraft\s+(?:a\s+|an\s+)?(?:cold\s+|short\s+|follow[\s-]?up\s+)?e-?mail\b",
    r"\bwrite\s+(?:a\s+|an\s+)?(?:cold\s+|short\s+|follow[\s-]?up\s+)?e-?mail\b",
    r"\bsend\s+(?:a\s+|an\s+|them\s+an?\s+)?e-?mail\b",
    r"\bfollow[\s-]?up\s+e-?mail\b",
    r"\be-?mail\s+(?:to|this|them|him|her|recruiter|engineer|manager)\b",
    r"\b(?:as|into)\s+(?:a\s+|an\s+)?(?:cold\s+)?e-?mail\b",
    r"\be-?mail\b.*\bnot\s+(?:a\s+)?linkedin\b",
    r"\bnot\s+(?:a\s+)?linkedin\b.*\be-?mail\b",
)

_FOLLOWUP_PATTERNS = (
    r"\bfollow[\s-]?up\b",
    r"\bafter accepting\b",
    r"\bafter connecting\b",
    r"\bonce connected\b",
    r"\binmail\b",
    r"\blonger message\b",
    r"\bfull message\b",
    r"\bsecond message\b",
)

_OUTREACH_PATTERNS = (
    r"\blinkedin\b",
    r"\bconnection\s+(?:note|request)\b",
    r"\bconnect\s+on\s+linkedin\b",
    r"\bcold\s+dm\b",
    r"\bcold\s+note\b",
    r"\blinkedin\s+intro\b",
    r"\bdraft\s+(?:an?\s+)?linkedin\b",
    r"\boutreach\b",
)

_REVIEW_OR_GENERAL_PATTERNS = (
    r"\bpeer\s+review\b",
    r"\bpr\s+review\b",
    r"\bcode\s+review\b",
    r"\breview\s+(?:this|my|the|their)\b",
    r"\bcommit\s+message\b",
    r"\bpr\s+description\b",
    r"\bexplain\b",
    r"\bsummariz(?:e|ing)\b",
    r"\bproofread\b",
    r"\bfeedback\s+on\b",
    r"\bcritique\b",
    r"\bessay\b",
    r"\breport\b",
)

_CODE_PATTERNS = (
    r"\btraceback\b",
    r"\bsyntax\b",
    r"\bcompile\b",
    r"\brefactor\b",
    r"\bstack trace\b",
    r"\bbug\b",
    r"\bexception\b",
    r"\bpytest\b",
    r"\bfix this\b",
    r"\bdebug\b",
    r"\berror\b",
)

_APP_ANSWER_PATTERNS = (
    r"\bapplication question\b",
    r"\bcover letter\b",
    r"\bwhy do you want\b",
    r"\bresume bullet\b",
    r"\bbullet\b",
    r"\btell me about a time\b",
    r"\bbehavioral\b",
    r"\bform question\b",
    r"\bmyworkdayjobs\.com\b",
    r"\bgreenhouse\.io\b",
    r"\blever\.co\b",
    r"\bashbyhq\.com\b",
    r"/apply\b",
    r"\bfor\s+this\s+role\b",
    r"\b(?:answer|answers)\s+(?:for|to)\s+(?:the|these|all|each)\b",
    r"\b(?:all|each\s+of)\s+(?:the|these)\s+questions\b",
    r"\bquestions?\s+i\s+screen\s*shot\b",
    r"\bbottom\s+\d+\s+questions?\b",
)

OUTREACH_MODES = {"outreach", "outreach_followup", "outreach_email"}


def detect_intent(prompt: str, current_mode: str | None = None) -> str:
    """Deterministically route a prompt into code, outreach_email, application_answer, general, outreach_followup, outreach, or auto."""
    low = (prompt or "").strip().lower()
    if any(re.search(pat, low) for pat in _CODE_PATTERNS):
        return "code"

    is_not_linkedin = any(re.search(pat, low) for pat in _NOT_LINKEDIN_PATTERNS)

    if any(re.search(pat, low) for pat in _EMAIL_PATTERNS) or (
        re.search(r"\be-?mail\b", low)
        and (
            current_mode in OUTREACH_MODES
            or re.search(r"\b(?:draft|write|reach out|outreach|cold|person|recruiter|him|her|them|subject)\b", low)
        )
    ):
        return "outreach_email"

    if any(re.search(pat, low) for pat in _APP_ANSWER_PATTERNS):
        return "application_answer"

    is_explicit_outreach_channel = bool(
        not is_not_linkedin
        and re.search(r"\b(?:linkedin|inmail|cold\s+e-?mail|cold\s+dm|cold\s+note|outreach)\b", low)
    )
    if any(re.search(pat, low) for pat in _REVIEW_OR_GENERAL_PATTERNS) and not is_explicit_outreach_channel:
        return "general"

    if is_not_linkedin:
        return "general"

    if any(re.search(pat, low) for pat in _FOLLOWUP_PATTERNS):
        return "outreach_followup"

    if any(re.search(pat, low) for pat in _OUTREACH_PATTERNS):
        return "outreach"

    if current_mode in OUTREACH_MODES:
        # Keep active outreach session in its outreach mode across follow-up edits like "make it warmer" or "subject?"
        return current_mode

    return "auto"


def load_voice_profile(config: OrthoConfig = DEFAULT_CONFIG) -> str:
    """Load the user's personal voice profile from XDG data or repo template."""
    candidates = [
        config.voice_profile_path,
        config.data_dir / "voice_profile.md",
        config.ortho_dir / "ortho" / "brain" / "voice_profile.md",
    ]
    for path in candidates:
        try:
            if path and path.is_file():
                text = path.read_text(encoding="utf-8").strip()
                if text:
                    return text
        except Exception as exc:
            logger.warning("Failed reading voice profile at %s: %s", path, exc)

    return (
        "I am an ambitious computer systems engineering student who builds end-to-end systems "
        "on my own time (such as a local voice assistant with a custom wake-word model and quantized edge ML). "
        "Write warmly, sincerely, peer-to-peer, and never open with a school+employer bio."
    )


def load_recent_applied_jobs(job_history_path: Path, limit: int = 30) -> list[dict[str, str]]:
    """Read up to `limit` most recent applied jobs (company, title, location) from job_history.json."""
    try:
        if not job_history_path.is_file():
            return []
        data = json.loads(job_history_path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return []
        applied = [
            {
                "company": str(item.get("company") or "").strip(),
                "title": str(item.get("title") or "").strip(),
                "location": str(item.get("location") or "").strip(),
            }
            for item in data
            if isinstance(item, dict) and item.get("status") == "applied" and item.get("company")
        ]
        applied.sort(key=lambda _: 0)
        return applied[:limit]
    except Exception as exc:
        logger.debug("Could not read job_history.json for applied context: %s", exc)
        return []


def format_applied_jobs_context(jobs: list[dict[str, str]]) -> str:
    """Compact bullet list of recently applied jobs for company overlap matching."""
    if not jobs:
        return ""
    lines = [
        f"- {j['company']}: {j['title']}" + (f" ({j['location']})" if j.get("location") else "")
        for j in jobs[:25]
        if j.get("company") and j.get("title")
    ]
    return "\n".join(lines)
