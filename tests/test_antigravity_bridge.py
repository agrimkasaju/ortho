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
