"""Offscreen Qt tests for the Codex-style SessionPickerWidget."""

import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication
import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from ortho.brain.session_store import SessionSummary
from ortho.ui.session_picker import SessionPickerWidget


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _sample_sessions() -> list[SessionSummary]:
    return [
        SessionSummary(
            id="sess-alpha-01",
            title="Mutex deadlock diagnosis",
            preview="Check lock acquisition order in queue.cpp",
            agy_conversation_id="conv-1",
            turn_count=4,
            snip_count=2,
            created_at="2026-11-27T18:00:00+00:00",
            updated_at="2026-11-27T19:00:00+00:00",
        ),
        SessionSummary(
            id="sess-beta-02",
            title="Workday 200 char question",
            preview="Engineered C# file watcher reducing snapshot overhead by 88%.",
            agy_conversation_id="conv-2",
            turn_count=2,
            snip_count=1,
            created_at="2026-11-27T17:00:00+00:00",
            updated_at="2026-11-27T18:00:00+00:00",
        ),
    ]


def test_session_picker_filter_and_keyboard_selection(qapp):
    picker = SessionPickerWidget()
    picker.set_sessions(_sample_sessions(), active_session_id="sess-alpha-01")
    assert picker.session_list.count() == 2

    # Filter narrows list live
    picker.filter_input.setText("workday")
    assert picker.session_list.count() == 1

    # Clear filter and navigate with Down + Enter
    picker.filter_input.setText("")
    assert picker.session_list.count() == 2
    assert picker.session_list.currentRow() == 0

    picker.eventFilter(
        picker.filter_input,
        QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier),
    )
    assert picker.session_list.currentRow() == 1

    selected = []
    picker.session_selected.connect(selected.append)
    picker.eventFilter(
        picker.filter_input,
        QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier),
    )
    assert selected == ["sess-beta-02"]


def test_session_picker_escape_cancels(qapp):
    picker = SessionPickerWidget()
    picker.set_sessions(_sample_sessions())

    cancelled = []
    picker.cancelled.connect(lambda: cancelled.append(True))
    picker.eventFilter(
        picker.filter_input,
        QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier),
    )
    assert cancelled == [True]
