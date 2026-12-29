"""Tests for Ortho LinkedIn outreach voice mode, intent routing, skill isolation, and applied context."""

from __future__ import annotations

import json
import os
import sqlite3
from unittest.mock import MagicMock, patch

from PyQt6.QtWidgets import QApplication

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from ortho.brain.antigravity_bridge import AntigravityBridge, AntigravityResponse, build_antigravity_prompt
from ortho.brain.outreach_voice import detect_intent, load_recent_applied_jobs, load_voice_profile
from ortho.brain.session_store import SessionStore
from ortho.brain.validators import StorytellingValidator
from ortho.config import OrthoConfig
from ortho.ui.action_bar import ActionBar
from ortho.__main__ import OrthoApp


def test_detect_intent_routing_and_session_stickiness():
    assert detect_intent("draft a LinkedIn connection note") == "outreach"
    assert detect_intent("connect on LinkedIn") == "outreach"
    assert detect_intent("write a follow up message") == "outreach_followup"
    assert detect_intent("what should I send after accepting?") == "outreach_followup"
    assert detect_intent("fix this traceback error") == "code"
    assert detect_intent("make it warmer", current_mode="outreach") == "outreach"
    assert detect_intent("make it warmer", current_mode="outreach_followup") == "outreach_followup"
    assert detect_intent("") == "auto"
    assert detect_intent("what can I say to him?") == "auto"

    # Explicit negations & job application forms escape outreach cleanly
    assert detect_intent("what should I say her, this is not linkedin") == "general"
    assert detect_intent("what should I say her, this is not linkedin", current_mode="outreach") == "general"
    assert (
        detect_intent(
            "https://motorolasolutions.wd5.myworkdayjobs.com/en-US/Careers/job/Gatineau%2C-Canada/Software-Engineer-Co-op_R71169/apply/useMyLastApplication for this role what should I say to all these questions?"
        )
        == "application_answer"
    )
    assert (
        detect_intent(
            "what? I mean give me the answers to the questions I screen shot",
            current_mode="outreach",
        )
        == "application_answer"
    )

    # Cold email routing and session stickiness
    assert detect_intent("for this person, draft a cold email") == "outreach_email"
    assert detect_intent("it's supposed to be a cold email not a linkedin connection", current_mode="outreach") == "outreach_email"
    assert detect_intent("what should the subject be?", current_mode="outreach_email") == "outreach_email"
    assert detect_intent("make it warmer", current_mode="outreach_email") == "outreach_email"
    assert detect_intent("actually make it a linkedin connection note", current_mode="outreach_email") == "outreach"
    assert detect_intent("fix this email regex bug") == "code"


def test_build_outreach_prompt_excludes_bullet_rules_and_handles_followup():
    short_prompt = build_antigravity_prompt(
        image_path=None,
        custom_instruction="draft a message",
        profile_summary="Candidate: Agrim Kasaju. Built Anubis voice assistant.",
        mode="outreach",
        voice_profile="Ambitious end-to-end systems builder.",
        recent_applied_jobs=[{"company": "Amazon", "title": "SDE Intern - AGI", "location": "Seattle, WA"}],
        min_chars=200,
        max_chars=300,
    )
    assert "Core Bullet Formula" not in short_prompt
    assert "Mechanism Over Syntax" not in short_prompt
    assert "between 200 and 300 characters" in short_prompt
    assert "Personal Voice Profile".lower() in short_prompt.lower()
    assert "RECENT APPLIED JOBS" not in short_prompt

    followup_prompt = build_antigravity_prompt(
        image_path=None,
        custom_instruction="make it warmer",
        is_follow_up=True,
        mode="outreach_followup",
        recent_applied_jobs=[{"company": "Amazon", "title": "SDE Intern - AGI", "location": "Seattle, WA"}],
    )
    assert "OUTREACH VOICE & WORKFLOW RULES" in followup_prompt
    assert "FOLLOW-UP MESSAGE" in followup_prompt
    assert "RECENT APPLIED JOBS" in followup_prompt
    assert "Amazon: SDE Intern - AGI" in followup_prompt


@patch("subprocess.run")
def test_bridge_disables_slash_commands_in_outreach_mode(mock_run, tmp_path):
    fake_img = tmp_path / "linkedin.png"
    fake_img.write_bytes(b"\x89PNG\r\n\x1a\n")
    mock_run.return_value = MagicMock(
        returncode=0,
        stdout=json.dumps({
            "status": "SUCCESS",
            "conversation_id": "outreach-conv-1",
            "response": "Hi Sam, I'm an ambitious systems builder.",
            "duration_seconds": 1.0,
            "usage": {"input_tokens": 200, "output_tokens": 40},
        }),
        stderr="",
    )

    bridge = AntigravityBridge(config=OrthoConfig(data_dir=tmp_path / "data"))
    resp = bridge.query(fake_img, custom_instruction="draft a message", mode="outreach")
    assert resp.success is True
    call_args = mock_run.call_args[0][0]
    assert "--disable-slash-commands" in call_args


def test_load_recent_applied_jobs_reads_only_applied(tmp_path):
    hist = tmp_path / "job_history.json"
    hist.write_text(
        json.dumps([
            {"company": "CodeRabbit", "title": "Software Engineer Intern", "location": "SF", "status": "applied"},
            {"company": "OldSkipCo", "title": "QA Intern", "location": "NY", "status": "skipped"},
        ]),
        encoding="utf-8",
    )
    loaded = load_recent_applied_jobs(hist, limit=30)
    assert loaded == [{"company": "CodeRabbit", "title": "Software Engineer Intern", "location": "SF"}]


def test_load_voice_profile_and_session_mode_migration(tmp_path):
    data_dir = tmp_path / "ortho_data"
    data_dir.mkdir(parents=True)
    db_path = data_dir / "sessions.db"

    # Simulate legacy DB created before `mode` column existed
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE sessions (
            id TEXT PRIMARY KEY,
            agy_conversation_id TEXT,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            turn_index INTEGER NOT NULL,
            role TEXT NOT NULL,
            text TEXT NOT NULL,
            image_path TEXT,
            image_width INTEGER,
            image_height INTEGER,
            duration_seconds REAL NOT NULL DEFAULT 0.0,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        """
    )
    conn.close()

    cfg = OrthoConfig(data_dir=data_dir)
    store = SessionStore(config=cfg)
    sess = store.create_session(title="LinkedIn Intro")
    store.set_session_mode(sess.id, "outreach")
    reloaded = store.get_session(sess.id)
    assert reloaded is not None and reloaded.mode == "outreach"

    vp = load_voice_profile(cfg)
    assert "ambitious" in vp.lower()


def test_action_bar_has_draft_intro_button():
    app = QApplication.instance() or QApplication([])
    assert app is not None
    bar = ActionBar()
    assert "Draft intro" in bar.btn_draft_intro.text()
    bar.input_prompt.setText("Focus on Anubis")
    emitted = []
    bar.draft_intro_clicked.connect(emitted.append)
    bar._on_draft_intro()
    assert emitted == ["Focus on Anubis"]


def test_ortho_app_runs_single_repair_turn_and_persists_outreach_mode(tmp_path):
    app = QApplication.instance() or QApplication([])
    cfg = OrthoConfig(data_dir=tmp_path / "ortho_data", ipc_socket_name=f"ortho-repair-{tmp_path.name}")
    store = SessionStore(cfg)
    bridge = MagicMock()
    bad_initial = AntigravityResponse(
        success=True,
        conversation_id="conv-outreach-1",
        text="Hi Alex, I am a Computer Systems Engineering student at Carleton University.",
    )
    good_repaired = AntigravityResponse(
        success=True,
        conversation_id="conv-outreach-1",
        text=(
            "Hi Alex, I'm an ambitious systems student who builds projects end to end instead of waiting around. "
            "I built an edge voice assistant with my own wake-word model, and I'd love to hear how your team works."
        ),
    )
    bridge.query.side_effect = [bad_initial, good_repaired]

    profile_loader = MagicMock()
    profile_loader.get_raw_profile.return_value = "Candidate: Agrim Kasaju. Built Anubis voice assistant."
    ortho_app = OrthoApp(
        config=cfg,
        single_shot=True,
        grabber=MagicMock(),
        bridge=bridge,
        store=store,
        profile_loader=profile_loader,
    )
    try:
        sess = store.create_session("Alex LinkedIn")
        ortho_app.active_session = sess
        overlay = ortho_app._ensure_overlay()
        captured_responses = []
        ortho_app.signals.antigravity_finished.connect(lambda _g, _sid, resp: captured_responses.append(resp))

        ortho_app._dispatch_query(image_path=None, prompt="connect on LinkedIn", loading_msg="Thinking...")
        # Wait briefly for worker thread to emit signal into event loop
        import time
        deadline = time.monotonic() + 2.0
        while not captured_responses and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)

        assert len(captured_responses) == 1
        assert captured_responses[0].text == good_repaired.text
        assert bridge.query.call_count == 2
        assert bridge.query.call_args_list[0].kwargs["mode"] == "outreach"
        assert bridge.query.call_args_list[1].kwargs["is_follow_up"] is True
        assert store.get_session(sess.id).mode == "outreach"
    finally:
        ortho_app.stop()
        if ortho_app.active_overlay is not None:
            ortho_app.active_overlay.close()


def test_build_outreach_email_prompt_initial_and_followup():
    initial_prompt = build_antigravity_prompt(
        image_path=None,
        custom_instruction="for this person, draft a cold email",
        profile_summary="Candidate: Agrim Kasaju. Built Anubis voice assistant.",
        mode="outreach_email",
        voice_profile="Ambitious end-to-end systems builder.",
        recent_applied_jobs=[{"company": "IBM", "title": "Software Developer Intern", "location": "Markham"}],
    )
    assert "COLD EMAIL" in initial_prompt
    assert "Subject:" in initial_prompt
    assert "RECENT APPLIED JOBS" in initial_prompt
    assert "between 200 and 300 characters" not in initial_prompt
    assert "ONLY ONE LinkedIn connection note" not in initial_prompt

    followup_prompt = build_antigravity_prompt(
        image_path=None,
        custom_instruction="it's supposed to be a cold email not a linkedin connection",
        is_follow_up=True,
        mode="outreach_email",
        recent_applied_jobs=[{"company": "IBM", "title": "Software Developer Intern", "location": "Markham"}],
    )
    assert "COLD EMAIL" in followup_prompt
    assert "Subject:" in followup_prompt
    assert "RECENT APPLIED JOBS" in followup_prompt
    assert "between 200 and 300 characters" not in followup_prompt
    assert "ONLY ONE LinkedIn connection note" not in followup_prompt


@patch("subprocess.run")
def test_bridge_disables_slash_commands_in_outreach_email_mode(mock_run, tmp_path):
    fake_img = tmp_path / "linkedin.png"
    fake_img.write_bytes(b"\x89PNG\r\n\x1a\n")
    mock_run.return_value = MagicMock(
        returncode=0,
        stdout=json.dumps({
            "status": "SUCCESS",
            "conversation_id": "email-conv-1",
            "response": "Subject: Quick question on your team\n\nHi Philip,\n...",
            "duration_seconds": 1.0,
            "usage": {"input_tokens": 200, "output_tokens": 60},
        }),
        stderr="",
    )

    bridge = AntigravityBridge(config=OrthoConfig(data_dir=tmp_path / "data"))
    resp = bridge.query(fake_img, custom_instruction="draft a cold email", mode="outreach_email")
    assert resp.success is True
    call_args = mock_run.call_args[0][0]
    assert "--disable-slash-commands" in call_args


def test_validator_allows_long_cold_email_but_flags_banned_opener_and_buzzwords():
    long_email = (
        "Subject: Quick question about your team's stack\n\n"
        "Hi Philip,\n\n"
        "I'm an engineer who loves building end-to-end tools on my own time—like Anubis, a desktop voice assistant "
        "where I trained a custom wake-word model instead of only calling an API, and a Raspberry Pi vision pipeline "
        "quantized to INT8 for 15-20 FPS throughput across 2 stages.\n\n"
        "Your shift from game art to IBM engineering caught my eye. Would you be open to a 15-minute chat about "
        "what your team is building?\n\nBest,\nAgrim"
    )
    assert len(long_email) > 300
    assert StorytellingValidator.validate_outreach_draft(long_email, is_email=True) == []

    bad_opener_email = "Hi Philip, I am a Computer Systems Engineering student at Carleton University.\n\nBest,\nAgrim"
    violations = StorytellingValidator.validate_outreach_draft(bad_opener_email, is_email=True)
    assert any("generic school/work opener" in v for v in violations)

    buzzword_email = "Hi Philip,\n\nI seamlessly leveraged cutting-edge tools.\n\nBest,\nAgrim"
    violations = StorytellingValidator.validate_outreach_draft(buzzword_email, is_email=True)
    assert any("AI buzzwords" in v for v in violations)


def test_ortho_app_persists_outreach_email_mode_and_does_not_truncate(tmp_path):
    app = QApplication.instance() or QApplication([])
    cfg = OrthoConfig(data_dir=tmp_path / "ortho_data", ipc_socket_name=f"ortho-email-{tmp_path.name}")
    store = SessionStore(cfg)
    bridge = MagicMock()
    long_email_response = (
        "Subject: Quick question on your team at IBM\n\n"
        "Hi Philip,\n\n"
        "I'm an engineer who likes building tools end to end—like my desktop voice assistant Anubis with a custom "
        "wake-word model instead of relying only on hosted APIs.\n\n"
        "Your path from game art to IBM engineering is super interesting, and I'd love to hear what your team is "
        "focused on right now if you have 15 minutes for a quick chat.\n\n"
        "Best,\nAgrim"
    )
    assert len(long_email_response) > 300
    bridge.query.return_value = AntigravityResponse(
        success=True,
        conversation_id="conv-email-1",
        text=long_email_response,
    )

    profile_loader = MagicMock()
    profile_loader.get_raw_profile.return_value = "Candidate: Agrim Kasaju. Built Anubis voice assistant."
    ortho_app = OrthoApp(
        config=cfg,
        single_shot=True,
        grabber=MagicMock(),
        bridge=bridge,
        store=store,
        profile_loader=profile_loader,
    )
    try:
        sess = store.create_session("Philip Cold Email")
        ortho_app.active_session = sess
        ortho_app._ensure_overlay()
        captured_responses = []
        ortho_app.signals.antigravity_finished.connect(lambda _g, _sid, resp: captured_responses.append(resp))

        ortho_app._dispatch_query(image_path=None, prompt="for this person, draft a cold email", loading_msg="Thinking...")
        import time
        deadline = time.monotonic() + 2.0
        while not captured_responses and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)

        assert len(captured_responses) == 1
        assert captured_responses[0].text == long_email_response
        assert len(captured_responses[0].text) > 300
        assert bridge.query.call_count == 1
        assert bridge.query.call_args.kwargs["mode"] == "outreach_email"
        assert store.get_session(sess.id).mode == "outreach_email"
    finally:
        ortho_app.stop()
        if ortho_app.active_overlay is not None:
            ortho_app.active_overlay.close()


def test_general_review_and_technical_prompts_do_not_hijack_to_outreach():
    assert detect_intent("why is this error message happening?") == "code"
    assert detect_intent("why is the DB connection timing out?") == "auto"
    assert detect_intent("review this commit message") == "general"
    assert detect_intent("write a peer review for this") == "general"
    assert detect_intent("what should I say to my teammate in this peer review?") == "general"
    assert detect_intent("write an intro for this report") == "general"
    assert detect_intent("explain this architecture diagram", current_mode="outreach") == "general"
    assert detect_intent("review this cold email") == "outreach_email"

    prompt = build_antigravity_prompt(
        image_path=None,
        custom_instruction="write a peer review for this",
        profile_summary="Candidate: Agrim Kasaju.",
        mode="general",
        voice_profile="Ambitious systems builder.",
    )
    assert "GENERAL Q&A / WRITING / REVIEW" in prompt
    assert "Core Bullet Formula" not in prompt
    assert "OUTREACH AUTO-DETECT OVERRIDE" not in prompt
    assert "CANDIDATE MASTER PROFILE CONTEXT" not in prompt

    app_prompt = build_antigravity_prompt(
        image_path=None,
        custom_instruction="give me the answers to the questions I screen shot",
        profile_summary="Candidate: Agrim Kasaju.",
        mode="application_answer",
    )
    assert "JOB APPLICATION FORM ANSWERS" in app_prompt
    assert "OUTREACH AUTO-DETECT OVERRIDE" not in app_prompt
    assert "Connection Note" not in app_prompt


def test_ortho_app_escapes_outreach_mode_for_application_answers_without_truncation(tmp_path):
    app = QApplication.instance() or QApplication([])
    cfg = OrthoConfig(data_dir=tmp_path / "ortho_data", ipc_socket_name=f"ortho-escape-{tmp_path.name}")
    store = SessionStore(cfg)
    bridge = MagicMock()
    long_answers = (
        "1. Why Motorola Solutions: Built mTLS validation & ZTP provisioning APIs at Lumentum, and eager to contribute to mission-critical systems.\n"
        "2. Salary expectation: $32-$38/hr CAD or standard co-op band.\n"
        "3. Start date: May 2027 (12-16 months).\n"
        "4. Work authorization: Authorized to work in Canada.\n"
        "5. Relocation: Ottawa-Gatineau local, open to Toronto or Montreal."
    )
    assert len(long_answers) > 300
    bridge.query.return_value = AntigravityResponse(
        success=True,
        conversation_id="conv-escape-1",
        text=long_answers,
    )

    profile_loader = MagicMock()
    profile_loader.get_raw_profile.return_value = "Candidate: Agrim Kasaju."
    ortho_app = OrthoApp(
        config=cfg,
        single_shot=True,
        grabber=MagicMock(),
        bridge=bridge,
        store=store,
        profile_loader=profile_loader,
    )
    try:
        sess = store.create_session("Workday Form", mode="outreach")
        ortho_app.active_session = sess
        ortho_app._ensure_overlay()
        captured_responses = []
        ortho_app.signals.antigravity_finished.connect(lambda _g, _sid, resp: captured_responses.append(resp))

        ortho_app._dispatch_query(
            image_path=None,
            prompt="what? I mean give me the answers to the questions I screen shot",
            loading_msg="Thinking...",
        )
        import time
        deadline = time.monotonic() + 2.0
        while not captured_responses and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)

        assert len(captured_responses) == 1
        assert captured_responses[0].text == long_answers
        assert bridge.query.call_args.kwargs["mode"] == "application_answer"
        assert store.get_session(sess.id).mode == "application_answer"
    finally:
        ortho_app.stop()
        if ortho_app.active_overlay is not None:
            ortho_app.active_overlay.close()
