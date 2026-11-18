"""Antigravity CLI (agy) Bridge for Ortho.

Bypasses raw Gemini developer API limits by delegating multimodal vision
and code generation to the local Antigravity CLI agent runtime.
"""

from __future__ import annotations
import json
import logging
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ortho.config import DEFAULT_CONFIG, OrthoConfig

logger = logging.getLogger("ortho.brain.antigravity_bridge")


@dataclass
class AntigravityResponse:
    success: bool
    text: str
    conversation_id: str | None = None
    duration_seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    error_message: str | None = None


def build_antigravity_prompt(
    image_path: Path,
    custom_instruction: str = "",
    profile_summary: str = "",
) -> str:
    """Builds a structured prompt instructing Antigravity to inspect the snip."""
    resolved_path = image_path.resolve()
    prompt_lines = [
        f"Read and inspect the screenshot image at file://{resolved_path} using your read_file tool.",
        "",
        "TASK & INTENT:",
        custom_instruction or "Analyze the visible screen area. If this is a job application form question, synthesize a copy-pastable answer. If this is code or an error, provide the fix and explanation.",
        "",
        "RULES FOR JOB APPLICATION QUESTIONS:",
        "1. Core Bullet Formula: [Concrete Action & Component] + [Architectural Mechanism] + [System Outcome / Defensible Impact].",
        "2. Mechanism Over Syntax: Describe system behavior, concurrency, or data flow; NEVER put parenthetical function names like '(func())'.",
        "3. Interview Defense Standard: Every metric must strictly derive from the candidate's verified profile.",
        "4. Strict Character Constraints: If the screenshot displays a character limit (e.g., '<= 200 characters', 'max 200 chars', or single short answer box), enforce that limit strictly (e.g., under 200 characters including spaces).",
        "",
        "RULES FOR CODE / TERMINAL ERRORS:",
        "1. Identify the root cause directly.",
        "2. Provide the exact drop-in corrected code block.",
        "3. Keep explanations under 2 concise sentences.",
    ]
    
    if profile_summary:
        prompt_lines.extend([
            "",
            "CANDIDATE MASTER PROFILE CONTEXT:",
            profile_summary.strip(),
        ])
    
    prompt_lines.extend([
        "",
        "IMPORTANT: Output ONLY the final copy-pastable response or code fix. Avoid meta-chatter.",
    ])
    
    return "\n".join(prompt_lines)


class AntigravityBridge:
    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG):
        self.config = config

    def is_available(self) -> bool:
        """Check if agy binary exists and is executable."""
        bin_path = Path(self.config.agy_bin)
        return bin_path.is_file() and os.access(bin_path, os.X_OK)

    def get_session_id(self) -> str | None:
        """Reads the persistent session ID if available."""
        try:
            if self.config.session_file.is_file():
                sid = self.config.session_file.read_text(encoding="utf-8").strip()
                return sid if sid else None
        except Exception as e:
            logger.warning(f"Failed to read session file: {e}")
        return None

    def save_session_id(self, session_id: str) -> None:
        """Saves the conversation session ID to disk."""
        try:
            self.config.session_file.parent.mkdir(parents=True, exist_ok=True)
            self.config.session_file.write_text(session_id.strip(), encoding="utf-8")
            logger.info(f"Persisted active Antigravity session ID: {session_id.strip()}")
        except Exception as e:
            logger.warning(f"Failed to save session ID: {e}")

    def clear_session(self) -> None:
        """Clears the persisted session ID."""
        try:
            if self.config.session_file.is_file():
                self.config.session_file.unlink()
                logger.info("Cleared Antigravity session ID.")
        except Exception as e:
            logger.warning(f"Failed to delete session file: {e}")

    def query(
        self,
        image_path: Path,
        custom_instruction: str = "",
        profile_summary: str = "",
        timeout: int | None = None,
    ) -> AntigravityResponse:
        """Runs a single prompt through Antigravity CLI."""
        if not self.is_available():
            err = f"Antigravity CLI ('agy') not found at {self.config.agy_bin}. Please install agy or check PATH."
            logger.error(err)
            return AntigravityResponse(success=False, text="", error_message=err)

        if not image_path.exists():
            err = f"Image file not found: {image_path}"
            logger.error(err)
            return AntigravityResponse(success=False, text="", error_message=err)

        prompt = build_antigravity_prompt(image_path, custom_instruction, profile_summary)
        timeout_sec = timeout or self.config.agy_timeout

        session_id = self.get_session_id()
        cmd = [
            self.config.agy_bin,
            "-p", prompt,
            "--output-format", "json",
            "--dangerously-skip-permissions",
            "--effort", self.config.agy_effort,
            "--add-dir", str(self.config.ai_job_search_dir),
        ]
        if session_id:
            cmd.extend(["--conversation", session_id])
            logger.info(f"Attaching query to existing session: {session_id}")

        logger.info(f"Dispatching query to Antigravity CLI (timeout: {timeout_sec}s)...")
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            
            if result.returncode != 0 and not result.stdout.strip():
                err = result.stderr.strip() or f"Process exited with code {result.returncode}"
                logger.error(f"agy process failed: {err}")
                return AntigravityResponse(success=False, text="", error_message=err)

            stdout_text = result.stdout.strip()
            try:
                data = json.loads(stdout_text)
                status = data.get("status")
                response_text = (data.get("response") or "").strip()
                duration = float(data.get("duration_seconds", 0.0))
                usage = data.get("usage", {})
                active_session_id = data.get("conversation_id") or session_id
                if active_session_id:
                    self.save_session_id(active_session_id)
                
                if status == "SUCCESS":
                    return AntigravityResponse(
                        success=True,
                        text=response_text,
                        conversation_id=active_session_id,
                        duration_seconds=duration,
                        input_tokens=usage.get("input_tokens", 0),
                        output_tokens=usage.get("output_tokens", 0),
                    )
                else:
                    err = data.get("error") or f"Antigravity status: {status}"
                    return AntigravityResponse(
                        success=False,
                        text=response_text,
                        conversation_id=active_session_id,
                        duration_seconds=duration,
                        error_message=err,
                    )
            except json.JSONDecodeError:
                # Raw text fallback if JSON parser encountered unexpected non-JSON output
                return AntigravityResponse(
                    success=True,
                    text=stdout_text,
                    conversation_id=session_id,
                )

        except subprocess.TimeoutExpired:
            err = f"Antigravity CLI timed out after {timeout_sec}s"
            logger.error(err)
            return AntigravityResponse(success=False, text="", error_message=err)
        except Exception as exc:
            err = f"Unexpected error running agy: {exc}"
            logger.exception(err)
            return AntigravityResponse(success=False, text="", error_message=err)
