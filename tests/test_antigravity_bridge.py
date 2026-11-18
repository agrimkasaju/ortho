"""Unit tests for AntigravityBridge."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from ortho.config import OrthoConfig
from ortho.brain.antigravity_bridge import (
    AntigravityBridge,
    AntigravityResponse,
    build_antigravity_prompt,
)


def test_build_antigravity_prompt():
    test_img = Path("/dev/shm/test.png")
    prompt = build_antigravity_prompt(
        image_path=test_img,
        custom_instruction="Summarize C/C++ experience",
        profile_summary="Candidate: Agrim Kasaju. Education: Carleton University.",
    )
    assert "/dev/shm/test.png" in prompt
    assert "read_file" in prompt
    assert "Core Bullet Formula" in prompt
    assert "Summarize C/C++ experience" in prompt
    assert "Agrim Kasaju" in prompt


def test_bridge_is_available(tmp_path):
    fake_agy = tmp_path / "agy"
    fake_agy.write_text("#!/bin/sh\necho ok")
    fake_agy.chmod(0o755)

    cfg = OrthoConfig()
    object.__setattr__(cfg, "agy_bin", str(fake_agy))

    bridge = AntigravityBridge(config=cfg)
    assert bridge.is_available() is True


def test_bridge_missing_image(tmp_path):
    bridge = AntigravityBridge()
    non_existent = tmp_path / "does_not_exist.png"
    resp = bridge.query(non_existent)
    assert resp.success is False
    assert "not found" in resp.error_message.lower()


@patch("subprocess.run")
def test_bridge_successful_query(mock_run, tmp_path):
    fake_img = tmp_path / "test.png"
    fake_img.write_bytes(b"\x89PNG\r\n\x1a\n")

    fake_json_output = json.dumps({
        "status": "SUCCESS",
        "response": "Developed CPU scheduling simulator in C++ with POSIX semaphores.",
        "duration_seconds": 1.45,
        "usage": {"input_tokens": 500, "output_tokens": 40}
    })

    mock_run.return_value = MagicMock(
        returncode=0,
        stdout=fake_json_output,
        stderr=""
    )

    bridge = AntigravityBridge()
    resp = bridge.query(fake_img)

    assert resp.success is True
    assert "CPU scheduling simulator" in resp.text
    assert resp.duration_seconds == 1.45
    assert resp.input_tokens == 500
    assert resp.output_tokens == 40


def test_session_id_persistence(tmp_path):
    session_file = tmp_path / "test_session.id"
    cfg = OrthoConfig()
    object.__setattr__(cfg, "session_file", session_file)
    bridge = AntigravityBridge(config=cfg)

    # Initial state
    assert bridge.get_session_id() is None

    # Save session ID
    test_id = "test-session-uuid-12345"
    bridge.save_session_id(test_id)
    assert bridge.get_session_id() == test_id
    assert session_file.read_text().strip() == test_id

    # Clear session ID
    bridge.clear_session()
    assert bridge.get_session_id() is None
    assert not session_file.exists()


@patch("subprocess.run")
def test_bridge_resumes_conversation_session(mock_run, tmp_path):
    fake_img = tmp_path / "test.png"
    fake_img.write_bytes(b"\x89PNG\r\n\x1a\n")

    session_file = tmp_path / "active_session.id"
    session_file.write_text("existing-conv-id-999")

    cfg = OrthoConfig()
    object.__setattr__(cfg, "session_file", session_file)
    bridge = AntigravityBridge(config=cfg)

    fake_json_output = json.dumps({
        "status": "SUCCESS",
        "conversation_id": "existing-conv-id-999",
        "response": "Continuing in same session.",
        "duration_seconds": 1.10,
        "usage": {"input_tokens": 300, "output_tokens": 20}
    })

    mock_run.return_value = MagicMock(
        returncode=0,
        stdout=fake_json_output,
        stderr=""
    )

    resp = bridge.query(fake_img)

    assert resp.success is True
    assert resp.conversation_id == "existing-conv-id-999"

    # Verify --conversation was in the command arguments
    call_args = mock_run.call_args[0][0]
    assert "--conversation" in call_args
    conv_idx = call_args.index("--conversation")
    assert call_args[conv_idx + 1] == "existing-conv-id-999"


def test_bridge_uses_high_effort_and_extended_timeout():
    cfg = OrthoConfig()
    assert cfg.agy_effort == "high"
    assert cfg.agy_timeout == 300

    bridge = AntigravityBridge(config=cfg)
    assert bridge.config.agy_effort == "high"
    assert bridge.config.agy_timeout == 300

