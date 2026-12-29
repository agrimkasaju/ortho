"""Storytelling validation guardrails enforcing the Authentic Engineering Storytelling framework."""

from __future__ import annotations
import re
from typing import List, Tuple


PARENTHETICAL_SYNTAX_PATTERN = re.compile(r"\([a-zA-Z_][a-zA-Z0-9_]*\(\)\)")
HYPERBOLIC_WORDS = [
    "seamlessly", "revolutionized", "cutting-edge", "game-changing", "groundbreaking",
    "transformative", "spearheaded", "rockstar", "ninja", "hyper-optimized",
    "passionate about", "leverage", "synergy", "thrilled to connect", "honored to connect",
]
BANNED_OUTREACH_OPENER_PATTERNS = [
    re.compile(r"\bi\s+hope\s+(?:this|you)\b.*?\b(?:finds you well|doing well)\b", re.IGNORECASE),
    re.compile(r"^\s*hi\s+[^,\n]+,\s*(?:i\s+am|i'm|im)\s+(?:a|an)\s+(?:fourth-year\s+|4th-year\s+)?(?:computer\s+systems\s+|software\s+)?engineering\s+student\s+at\b", re.IGNORECASE),
    re.compile(r"^\s*hi\s+[^,\n]+,\s*(?:i\s+am|i'm|im)\s+(?:currently\s+)?working\s+(?:at|as)\b", re.IGNORECASE),
    re.compile(r"^\s*(?:hello|hi|hey)\s+[^,\n]+,\s*my\s+name\s+is\b", re.IGNORECASE),
]
_METRIC_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?(?:\s*-\s*\d+(?:\.\d+)?%?)?\+?")


class StorytellingValidator:
    @staticmethod
    def validate_char_limit(text: str, max_chars: int = 200) -> Tuple[bool, int]:
        """Validates that text length is within the specified character budget."""
        length = len(text.strip())
        return (length <= max_chars, length)

    @staticmethod
    def validate_char_bounds(text: str, min_chars: int = 200, max_chars: int = 300) -> Tuple[bool, int]:
        """Validates that text length sits within `[min_chars, max_chars]`."""
        length = len(text.strip())
        return (min_chars <= length <= max_chars, length)

    @staticmethod
    def validate_no_banned_openers(text: str) -> Tuple[bool, List[str]]:
        """Detects generic greeting openers and credential-recitation leads."""
        stripped = (text or "").strip()
        hits: List[str] = []
        for pat in BANNED_OUTREACH_OPENER_PATTERNS:
            m = pat.search(stripped)
            if m:
                hits.append(m.group(0).strip())
        return (len(hits) == 0, hits)

    @staticmethod
    def validate_single_metric(text: str, max_numbers: int = 1) -> Tuple[bool, List[str]]:
        """Ensures outreach drafts cite at most `max_numbers` metrics."""
        # Ignore dates/years or ordinal numbers like '4th' when counting metrics
        matches = [
            m.group(0)
            for m in _METRIC_NUMBER_RE.finditer(text or "")
            if not re.match(r"^(?:19|20)\d{2}$", m.group(0))
        ]
        return (len(matches) <= max_numbers, matches)

    @staticmethod
    def validate_outreach_draft(
        text: str,
        *,
        is_followup: bool = False,
        is_email: bool = False,
        min_chars: int = 200,
        max_chars: int = 300,
    ) -> List[str]:
        """Return a list of rule violations for an outreach Connection Note, Follow-up, or Cold Email."""
        violations: List[str] = []
        clean = (text or "").strip()
        if not clean:
            return ["Output was empty."]

        is_short_note = not is_followup and not is_email

        if is_short_note:
            in_bounds, length = StorytellingValidator.validate_char_bounds(clean, min_chars=min_chars, max_chars=max_chars)
            if length < min_chars:
                violations.append(f"Note is too short ({length} chars; minimum {min_chars} chars so it feels specific and thoughtful).")
            elif length > max_chars:
                violations.append(f"Note exceeds {max_chars} chars ({length} chars); tighten to {min_chars}-{max_chars} chars.")

        ok_opener, opener_hits = StorytellingValidator.validate_no_banned_openers(clean)
        if not ok_opener:
            violations.append(f"Avoid generic school/work opener: {opener_hits[0]!r}. Open with who you are as a builder/person.")

        ok_hyp, hyp_hits = StorytellingValidator.validate_no_hyperbole(clean)
        if not ok_hyp:
            violations.append(f"Remove AI buzzwords: {', '.join(hyp_hits)}.")

        if is_short_note:
            ok_num, nums = StorytellingValidator.validate_single_metric(clean, max_numbers=1)
            if not ok_num:
                violations.append(f"Mention at most 1 metric in a short note (found {len(nums)}: {', '.join(nums)}).")

        return violations

    @staticmethod
    def validate_no_parenthetical_syntax(text: str) -> Tuple[bool, List[str]]:
        """Flags language-specific function calls in parentheses (e.g. '(pthread_create())')."""
        matches = PARENTHETICAL_SYNTAX_PATTERN.findall(text)
        return (len(matches) == 0, matches)

    @staticmethod
    def validate_no_hyperbole(text: str) -> Tuple[bool, List[str]]:
        """Detects exaggerated AI marketing filler words."""
        lowered = text.lower()
        found = [w for w in HYPERBOLIC_WORDS if re.search(rf"\b{w}\b", lowered)]
        return (len(found) == 0, found)

    @staticmethod
    def compress_text(text: str, max_chars: int = 200) -> str:
        """Deterministically compresses text to fit character budget without losing factual integrity."""
        cleaned = " ".join(text.strip().split())
        if len(cleaned) <= max_chars:
            return cleaned

        # Replacements that preserve engineering facts while shedding characters
        substitutions = [
            (r"\bAdditionally,\s*", ""),
            (r"\bFurthermore,\s*", ""),
            (r"\bIn order to\b", "To"),
            (r"\butilized\b", "used"),
            (r"\butilizing\b", "using"),
            (r"\bimplemented\b", "built"),
            (r"\bdemonstrated\b", "showed"),
            (r"\bsimulator implementing\b", "simulator using"),
            (r"\bconcurrency control\b", "concurrency"),
            (r"\binterfacing\b", "interfaces"),
            (r"\bacross\b", "on"),
            (r"\bconcurrently\b", ""),
        ]

        compressed = cleaned
        for pattern, repl in substitutions:
            compressed = re.sub(pattern, repl, compressed, flags=re.IGNORECASE)
            compressed = " ".join(compressed.split())
            if len(compressed) <= max_chars:
                return compressed

        # If still over budget, truncate at last complete sentence within limit
        if len(compressed) > max_chars:
            sentences = re.split(r"(?<=[.!?])\s+", compressed)
            accum = []
            for s in sentences:
                candidate = " ".join(accum + [s])
                if len(candidate) <= max_chars:
                    accum.append(s)
                else:
                    break
            if accum:
                return " ".join(accum)

        # Break cleanly on word boundary rather than cutting mid-word
        if len(compressed) > max_chars:
            truncated = compressed[:max_chars]
            last_space = truncated.rfind(" ")
            if last_space > 0:
                return truncated[:last_space].rstrip()
            return truncated.rstrip()

        return compressed
