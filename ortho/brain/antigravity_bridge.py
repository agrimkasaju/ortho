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

from ortho.brain.outreach_voice import format_applied_jobs_context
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


def _outreach_voice_rules(
    *,
    is_followup: bool = False,
    is_email: bool = False,
    min_chars: int = 200,
    max_chars: int = 300,
) -> list[str]:
    if is_email:
        format_rule = (
            "6. Output a concise, sincere COLD EMAIL (NOT a 200-300 char LinkedIn connection note): "
            "include a crisp 'Subject: ...' line, blank line, 'Hi {FirstName},', 2 short scannable paragraphs (~90-160 words total), "
            "and a brief sign-off ('Best,\\nAgrim'). If the company matches a role in RECENT APPLIED JOBS, naturally mention applying to that role. "
            "If the user only asks for a specific piece (e.g., just a subject line or a tweak), answer only what they asked."
        )
    elif is_followup:
        format_rule = (
            "6. Output a warm, concise FOLLOW-UP MESSAGE (~380-600 chars) suitable for after connecting or InMail; "
            "if the company matches a role in RECENT APPLIED JOBS, naturally mention applying to that role."
        )
    else:
        format_rule = (
            f"6. Output ONLY ONE LinkedIn connection note strictly between {min_chars} and {max_chars} characters "
            "(including 'Hi FirstName,' and spaces). Do NOT output a separate follow-up message or headings like 'Note:'."
        )
    return [
        "OUTREACH VOICE & WORKFLOW RULES:",
        "1. First inspect the screenshot to identify the recipient's first name, role, team/projects, posts, or shared path (use 'Hi there,' if no name is legible).",
        "2. Scan the CANDIDATE MASTER PROFILE and VOICE PROFILE to pick ONE sincere engineering story or shared angle relevant to this specific person.",
        "3. Open with 'Hi {FirstName},' followed immediately by who you are as a person and ambitious builder—NEVER open with 'I am a [school] student...' or 'I currently work at...' or 'I hope this finds you well'.",
        "4. Show genuine drive backed in the same sentence by one concrete thing you built (at most 1 metric total). Mention school/Lumentum ONLY if the recipient shares that overlap (same school, Ottawa, optics/hardware).",
        "5. Close with one specific connection to their team/work and a low-pressure ask (quick question or 15-min chat). No resume bullet syntax, no parenthetical function names, no AI buzzwords ('passionate about', 'leverage', 'synergy', 'seamlessly', 'cutting-edge').",
        format_rule,
    ]


def build_outreach_prompt(
    image_path: Path | None = None,
    custom_instruction: str = "",
    profile_summary: str = "",
    voice_profile: str = "",
    recent_applied_jobs: list[dict[str, str]] | None = None,
    is_follow_up: bool = False,
    followup_requested: bool = False,
    email_requested: bool = False,
    min_chars: int = 200,
    max_chars: int = 300,
) -> str:
    """Build an isolated, sincere outreach prompt (LinkedIn note, follow-up, or cold email)."""
    prompt_lines: list[str] = []
    if image_path is not None:
        resolved_path = image_path.resolve()
        prompt_lines.append(
            f"Read and inspect the screenshot image at file://{resolved_path} using your read_file tool."
        )
        prompt_lines.append("")

    include_applied_jobs = (followup_requested or email_requested) and bool(recent_applied_jobs)

    if is_follow_up:
        default_followup = (
            "Refine the previous cold email draft (or rewrite as a proper cold email with Subject, short body, and sign-off) while preserving sincere personal voice."
            if email_requested
            else (
                "Analyze this additional screenshot in context of the ongoing outreach session."
                if image_path is not None
                else "Refine the previous LinkedIn outreach draft while preserving sincere personal voice."
            )
        )
        prompt_lines.extend([
            "FOLLOW-UP IN ACTIVE OUTREACH SESSION:",
            custom_instruction.strip() or default_followup,
            "",
        ])
        prompt_lines.extend(
            _outreach_voice_rules(
                is_followup=followup_requested,
                is_email=email_requested,
                min_chars=min_chars,
                max_chars=max_chars,
            )
        )
        if include_applied_jobs:
            jobs_ctx = format_applied_jobs_context(recent_applied_jobs or [])
            if jobs_ctx:
                prompt_lines.extend(["", "RECENT APPLIED JOBS:", jobs_ctx])
        closing = (
            "IMPORTANT: Output ONLY the final copy-pastable cold email (or the specific element requested). No preamble."
            if email_requested
            else "IMPORTANT: Output ONLY the final copy-pastable LinkedIn text. No preamble."
        )
        prompt_lines.extend(["", closing])
        return "\n".join(prompt_lines)

    if email_requested:
        header = "TASK & INTENT (COLD EMAIL OUTREACH):"
        intent_line = custom_instruction.strip() or "Draft a personalized cold email to the person shown in the screenshot."
        closing = "IMPORTANT: Output ONLY the final copy-pastable cold email (Subject line + body + sign-off). No extra meta-chatter."
    else:
        header = "TASK & INTENT (LINKEDIN OUTREACH):"
        intent_line = custom_instruction.strip() or "Draft a personalized LinkedIn connection note to the person shown in the screenshot."
        closing = "IMPORTANT: Output ONLY the final copy-pastable LinkedIn message. No labels, quotes, or meta-chatter."

    prompt_lines.extend([
        header,
        f"User request: {intent_line}",
        "Even when the user prompt is short (like 'draft a cold email' or 'draft a message'), automatically cross-reference the recipient's screenshot with the Candidate Master Profile and Voice Profile below—never ask for more details.",
        "",
        *_outreach_voice_rules(
            is_followup=followup_requested,
            is_email=email_requested,
            min_chars=min_chars,
            max_chars=max_chars,
        ),
    ])
    if voice_profile.strip():
        prompt_lines.extend(["", "PERSONAL VOICE PROFILE (STYLE ANCHOR):", voice_profile.strip()])
    if profile_summary.strip():
        prompt_lines.extend(["", "CANDIDATE MASTER PROFILE CONTEXT (VERIFIED FACTS ONLY):", profile_summary.strip()])
    if include_applied_jobs:
        jobs_ctx = format_applied_jobs_context(recent_applied_jobs or [])
        if jobs_ctx:
            prompt_lines.extend(["", "RECENT APPLIED JOBS:", jobs_ctx])
    prompt_lines.extend(["", closing])
    return "\n".join(prompt_lines)


def build_antigravity_prompt(
    image_path: Path | None = None,
    custom_instruction: str = "",
    profile_summary: str = "",
    is_follow_up: bool = False,
    mode: str = "auto",
    voice_profile: str = "",
    recent_applied_jobs: list[dict[str, str]] | None = None,
    min_chars: int = 200,
    max_chars: int = 300,
) -> str:
    """Builds a structured prompt routing LinkedIn outreach vs cold emails vs application answers vs code fixes."""
    if mode in ("outreach", "outreach_followup", "outreach_email"):
        return build_outreach_prompt(
            image_path=image_path,
            custom_instruction=custom_instruction,
            profile_summary=profile_summary,
            voice_profile=voice_profile,
            recent_applied_jobs=recent_applied_jobs,
            is_follow_up=is_follow_up,
            followup_requested=(mode == "outreach_followup"),
            email_requested=(mode == "outreach_email"),
            min_chars=min_chars,
            max_chars=max_chars,
        )

    prompt_lines: list[str] = []
    if image_path is not None:
        resolved_path = image_path.resolve()
        prompt_lines.append(
            f"Read and inspect the screenshot image at file://{resolved_path} using your read_file tool."
        )
        prompt_lines.append("")

    if is_follow_up:
        prompt_lines.extend([
            "FOLLOW-UP IN ACTIVE SESSION:",
            custom_instruction.strip() or (
                "Analyze this additional screenshot in context of the ongoing session."
                if image_path is not None
                else "Continue the current session."
            ),
            "",
            "RULES:",
            "1. Stay consistent with earlier turns and verified candidate profile facts.",
            "2. Enforce any character limit requested by the user or shown in the screenshot.",
            "3. IMPORTANT: Output ONLY the final copy-pastable response or code fix. Avoid meta-chatter.",
        ])
        return "\n".join(prompt_lines)

    if mode == "general":
        prompt_lines.extend([
            "TASK & INTENT (GENERAL Q&A / WRITING / REVIEW):",
            custom_instruction.strip() or "Answer the user's question, writing task, or review directly and clearly.",
            "",
            "RULES:",
            "1. Answer the user's question, writing task, or review directly and naturally.",
            "2. Do NOT force LinkedIn outreach formatting, resume-bullet formulas, or candidate profile details unless explicitly requested.",
            "3. IMPORTANT: Output ONLY the final copy-pastable response without meta-chatter.",
        ])
        return "\n".join(prompt_lines)

    if mode == "application_answer":
        prompt_lines.extend([
            "TASK & INTENT (JOB APPLICATION FORM ANSWERS):",
            custom_instruction.strip() or "Answer every visible job application form question clearly and concisely.",
            "",
            "RULES FOR JOB APPLICATION QUESTIONS:",
            "1. Answer every visible question in the screenshot directly (do NOT output a LinkedIn connection note).",
            "2. Core Bullet Formula (for experience/project questions): [Concrete Action & Component] + [Architectural Mechanism] + [System Outcome / Defensible Impact].",
            "3. Mechanism Over Syntax: Describe system behavior, concurrency, or data flow; NEVER put parenthetical function names like '(func())'.",
            "4. Interview Defense Standard: Every metric must strictly derive from the candidate's verified profile.",
            "5. Strict Character Constraints: If a field displays a character limit (e.g., '<= 200 characters', 'max 200 chars'), enforce it strictly.",
        ])
        if profile_summary:
            prompt_lines.extend([
                "",
                "CANDIDATE MASTER PROFILE CONTEXT:",
                profile_summary.strip(),
            ])
        prompt_lines.extend([
            "",
            "IMPORTANT: Output ONLY the final copy-pastable answer(s). Avoid meta-chatter.",
        ])
        return "\n".join(prompt_lines)

    prompt_lines.extend([
        "TASK & INTENT:",
        custom_instruction or "Analyze the visible screen area. If this is a job application form question, synthesize a copy-pastable answer. If this is code or an error, provide the fix and explanation. Otherwise, answer the user's question or request directly.",
        "",
        "OUTREACH AUTO-DETECT OVERRIDE:",
        "ONLY if the screenshot is specifically a LinkedIn Connect invite modal (and the user did NOT say 'not linkedin', did NOT ask for a cold email/answer/review, and did NOT screenshot a job form, email, or chat thread), write a sincere 200-300 char LinkedIn Connection Note.",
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
        "",
        "RULES FOR GENERAL QUESTIONS, WRITING & PEER REVIEWS:",
        "1. If the user is asking a general question, writing prose/documentation, or doing a peer/PR review, answer directly and naturally without forcing job-application bullet formulas, LinkedIn outreach, or candidate profile details unless clearly relevant.",
    ])

    if voice_profile.strip():
        prompt_lines.extend([
            "",
            "PERSONAL VOICE PROFILE (USE ONLY IF OUTREACH AUTO-DETECT APPLIES):",
            voice_profile.strip(),
        ])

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
        image_path: Path | None = None,
        custom_instruction: str = "",
        profile_summary: str = "",
        timeout: int | None = None,
        session_id: str | None = None,
        use_legacy_session: bool = True,
        is_follow_up: bool = False,
        mode: str = "auto",
        voice_profile: str = "",
        recent_applied_jobs: list[dict[str, str]] | None = None,
        disable_slash_commands: bool | None = None,
    ) -> AntigravityResponse:
        """Runs a screenshot or text follow-up prompt through Antigravity CLI."""
        if not self.is_available():
            err = f"Antigravity CLI ('agy') not found at {self.config.agy_bin}. Please install agy or check PATH."
            logger.error(err)
            return AntigravityResponse(success=False, text="", error_message=err)

        if image_path is not None and not image_path.exists():
            err = f"Image file not found: {image_path}"
            logger.error(err)
            return AntigravityResponse(success=False, text="", error_message=err)

        if image_path is None and not custom_instruction.strip():
            err = "Either a screenshot or a prompt instruction is required."
            logger.error(err)
            return AntigravityResponse(success=False, text="", error_message=err)

        prompt = build_antigravity_prompt(
            image_path=image_path,
            custom_instruction=custom_instruction,
            profile_summary=profile_summary,
            is_follow_up=is_follow_up,
            mode=mode,
            voice_profile=voice_profile,
            recent_applied_jobs=recent_applied_jobs,
            min_chars=self.config.outreach_note_min_chars,
            max_chars=self.config.outreach_note_max_chars,
        )
        timeout_sec = timeout or self.config.agy_timeout

        active_conv_id = session_id if session_id is not None else (
            self.get_session_id() if use_legacy_session else None
        )
        cmd = [
            self.config.agy_bin,
            "-p", prompt,
            "--output-format", "json",
            "--dangerously-skip-permissions",
            "--effort", self.config.agy_effort,
            "--add-dir", str(self.config.ai_job_search_dir),
        ]
        should_disable_skills = (
            disable_slash_commands
            if disable_slash_commands is not None
            else mode in ("outreach", "outreach_followup", "outreach_email")
        )
        if should_disable_skills:
            cmd.append("--disable-slash-commands")
        if self.config.agy_model:
            cmd.extend(["--model", self.config.agy_model])
        if active_conv_id:
            cmd.extend(["--conversation", active_conv_id])
            logger.info(f"Attaching query to existing session: {active_conv_id}")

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
                returned_session_id = data.get("conversation_id") or active_conv_id
                if returned_session_id and session_id is None and use_legacy_session:
                    self.save_session_id(returned_session_id)
                
                if status == "SUCCESS":
                    return AntigravityResponse(
                        success=True,
                        text=response_text,
                        conversation_id=returned_session_id,
                        duration_seconds=duration,
                        input_tokens=usage.get("input_tokens", 0),
                        output_tokens=usage.get("output_tokens", 0),
                    )
                else:
                    err = data.get("error") or f"Antigravity status: {status}"
                    return AntigravityResponse(
                        success=False,
                        text=response_text,
                        conversation_id=returned_session_id,
                        duration_seconds=duration,
                        error_message=err,
                    )
            except json.JSONDecodeError:
                # Raw text fallback if JSON parser encountered unexpected non-JSON output
                return AntigravityResponse(
                    success=True,
                    text=stdout_text,
                    conversation_id=active_conv_id,
                )

        except subprocess.TimeoutExpired:
            err = f"Antigravity CLI timed out after {timeout_sec}s"
            logger.error(err)
            return AntigravityResponse(success=False, text="", error_message=err)
        except Exception as exc:
            err = f"Unexpected error running agy: {exc}"
            logger.exception(err)
            return AntigravityResponse(success=False, text="", error_message=err)
