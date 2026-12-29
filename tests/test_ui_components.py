"""Unit tests for UI components."""

import os
from PyQt6.QtCore import QRect
from PyQt6.QtWidgets import QApplication
import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_action_bar_creation(qapp):
    from ortho.ui.action_bar import ActionBar
    bar = ActionBar()
    assert bar.btn_copy.text() == "📋 Copy Image"
    assert bar.btn_ask.text() == "✨ Ask Ortho"
    assert bar.input_prompt is not None
    screen_rect = QRect(0, 0, 1920, 1080)
    selection_rect = QRect(100, 100, 300, 200)
    bar.update_position(selection_rect, screen_rect)
    assert bar.isVisible() is True


def test_action_bar_prompt_submission(qapp):
    from ortho.ui.action_bar import ActionBar
    bar = ActionBar()
    bar.input_prompt.setText("Explain this code error")

    received = []
    bar.ask_ortho_clicked.connect(lambda p: received.append(p))
    bar._on_ask()

    assert len(received) == 1
    assert received[0] == "Explain this code error"

    assert bar.btn_new_session.text() == "+ New"
    new_sess_prompts = []
    bar.new_session_clicked.connect(new_sess_prompts.append)
    bar._on_new_session()
    assert new_sess_prompts == ["Explain this code error"]


def test_overlay_window_lifecycle_and_commands(qapp):
    from ortho.ui.overlay_window import OverlayWindow
    win = OverlayWindow()

    # Loading state
    win.set_loading("Processing...")
    assert win.lbl_status.text() == "THINKING"
    assert win.btn_copy.isEnabled() is False
    assert win.btn_screenshot_again.isEnabled() is False
    assert win.btn_send.isEnabled() is False

    # Response state
    win.set_response("Engineered CPU simulator in C++.")
    assert win.lbl_status.text() == "READY"
    assert win.btn_copy.isEnabled() is True
    assert win.btn_screenshot_again.isEnabled() is True
    assert win.btn_send.isEnabled() is True
    assert "CPU simulator" in win.latest_response_text
    assert "32 chars" in win.lbl_char_count.text()

    # Follow-up prompt emission
    prompts = []
    win.prompt_submitted.connect(prompts.append)
    win.composer.setPlainText("Make it shorter")
    win._submit_composer()
    assert prompts == ["Make it shorter"]

    # Slash commands: /resume, /new, /snip, /help
    resumes = []
    news = []
    snips = []
    win.resume_requested.connect(resumes.append)
    win.new_session_requested.connect(lambda: news.append(True))
    win.screenshot_requested.connect(lambda: snips.append(True))

    win.composer.setPlainText("/resume mutex")
    win._submit_composer()
    assert resumes == ["mutex"]

    win.composer.setPlainText("/new")
    win._submit_composer()
    assert news == [True]

    win.composer.setPlainText("/snip")
    win._submit_composer()
    assert snips == [True]

    # Error state preserves copy capability when prior response exists
    win.set_error("Timeout occurred")
    assert win.lbl_status.text() == "ERROR"
    assert win.btn_copy.isEnabled() is True
