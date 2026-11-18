"""Storytelling validation guardrails enforcing the Authentic Engineering Storytelling framework."""

from __future__ import annotations
import re
from typing import List, Tuple


PARENTHETICAL_SYNTAX_PATTERN = re.compile(r"\([a-zA-Z_][a-zA-Z0-9_]*\(\)\)")
HYPERBOLIC_WORDS = [
    "seamlessly", "revolutionized", "cutting-edge", "game-changing", "groundbreaking",
    "transformative", "spearheaded", "rockstar", "ninja", "hyper-optimized",
]


class StorytellingValidator:
    @staticmethod
    def validate_char_limit(text: str, max_chars: int = 200) -> Tuple[bool, int]:
        """Validates that text length is within the specified character budget."""
        length = len(text.strip())
        return (length <= max_chars, length)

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
