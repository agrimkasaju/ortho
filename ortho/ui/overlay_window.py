"""Glassmorphic interactive session HUD displaying Ultron visualizer, multi-turn transcript, and /resume picker."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Tuple

from PyQt6.QtCore import QPoint, QRect, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QKeyEvent, QMouseEvent, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ortho.brain.session_store import OrthoSession, OrthoTurn, SessionSummary
from ortho.capture.clipboard_helper import ClipboardHelper
from ortho.config import DEFAULT_CONFIG, OrthoConfig
from ortho.ui.session_picker import SessionPickerWidget
from ortho.ui.ultron_gl_widget import UltronGLWidget

logger = logging.getLogger("ortho.ui.overlay_window")

_HELP_TEXT = (
    "Session commands:\n"
    "  /resume [query]  Open Codex-style session picker (or pre-filter)\n"
    "  /new             Start a fresh screenshot session\n"
    "  /snip            Hide HUD and take another screenshot into this session\n"
    "  /help            Show this command reference"
)


class SessionPromptInput(QPlainTextEdit):
    """Multi-line capable composer where Enter sends and Shift+Enter inserts a newline."""

    submitted = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._history: list[str] = []
        self._history_idx: int = -1
        self._draft: str = ""
        self.setObjectName("composerInput")
        self.setPlaceholderText(
            "Type follow-up, /resume, /new, or /snip... (Enter to send, Shift+Enter newline)"
        )
        self.setFixedHeight(44)
        self.textChanged.connect(self._adjust_height)

    def record_history(self, text: str) -> None:
        cleaned = text.strip()
        if cleaned and (not self._history or self._history[-1] != cleaned):
            self._history.append(cleaned)
        self._history_idx = -1
        self._draft = ""

    def _adjust_height(self) -> None:
        doc_lines = max(1, min(4, self.document().blockCount()))
        target_h = 26 + doc_lines * 18
        self.setFixedHeight(max(44, min(96, target_h)))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            mods & Qt.KeyboardModifier.ShiftModifier
        ):
            event.accept()
            self.submitted.emit()
            return

        if key == Qt.Key.Key_Up and self.document().blockCount() == 1 and self._history:
            if self._history_idx == -1:
                self._draft = self.toPlainText()
                self._history_idx = len(self._history) - 1
            elif self._history_idx > 0:
                self._history_idx -= 1
            self.setPlainText(self._history[self._history_idx])
            cursor = self.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            self.setTextCursor(cursor)
            return

        if key == Qt.Key.Key_Down and self.document().blockCount() == 1 and self._history_idx != -1:
            if self._history_idx < len(self._history) - 1:
                self._history_idx += 1
                self.setPlainText(self._history[self._history_idx])
            else:
                self._history_idx = -1
                self.setPlainText(self._draft)
            cursor = self.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            self.setTextCursor(cursor)
            return

        super().keyPressEvent(event)


class TurnBubble(QFrame):
    """Displays a single user, assistant, or system turn in the session transcript."""

    copy_turn_requested = pyqtSignal(str)

    def __init__(
        self,
        role: str,
        text: str,
        image_path: Path | None = None,
        image_size: tuple[int, int] | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.role = role
        self.turn_text = text
        self.setObjectName(f"turn_{role}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        header = QHBoxLayout()
        role_label_text = {"user": "YOU", "assistant": "ORTHO", "system": "SYSTEM"}.get(
            role, role.upper()
        )
        lbl_role = QLabel(role_label_text)
        lbl_role.setObjectName(f"roleBadge_{role}")
        header.addWidget(lbl_role)

        if image_path is not None or image_size is not None:
            dims = f" · {image_size[0]}×{image_size[1]}" if image_size else ""
            lbl_snip = QLabel(f"📷 Snip{dims}")
            lbl_snip.setObjectName("snipBadge")
            header.addWidget(lbl_snip)

        header.addStretch()

        if role == "assistant" and text.strip():
            lbl_len = QLabel(f"{len(text.strip())} chars")
            lbl_len.setObjectName("turnMeta")
            header.addWidget(lbl_len)

            btn_copy_turn = QPushButton("Copy")
            btn_copy_turn.setObjectName("miniBtn")
            btn_copy_turn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_copy_turn.clicked.connect(lambda: self.copy_turn_requested.emit(self.turn_text))
            header.addWidget(btn_copy_turn)

        layout.addLayout(header)

        if image_path is not None and image_path.is_file():
            pix = QPixmap(str(image_path))
            if not pix.isNull():
                thumb = QLabel()
                thumb.setPixmap(
                    pix.scaledToHeight(
                        52,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                thumb.setObjectName("snipThumb")
                layout.addWidget(thumb)

        lbl_body = QLabel(text)
        lbl_body.setObjectName("turnBody")
        lbl_body.setWordWrap(True)
        lbl_body.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        layout.addWidget(lbl_body)


class OverlayWindow(QWidget):
    dismissed = pyqtSignal()
    paste_requested = pyqtSignal(str)
    prompt_submitted = pyqtSignal(str)
    screenshot_requested = pyqtSignal()
    resume_requested = pyqtSignal(str)
    session_chosen = pyqtSignal(str)
    archive_session_requested = pyqtSignal(str)
    new_session_requested = pyqtSignal()

    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG, parent=None):
        super().__init__(parent)
        self.config = config
        self._latest_response: str = ""
        self._busy: bool = False
        self._drag_offset: QPoint | None = None
        self._turn_widgets: list[QWidget] = []
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setSingleShot(True)
        self._scroll_timer.timeout.connect(self._apply_scroll_to_bottom)

        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._setup_ui()

    @property
    def latest_response_text(self) -> str:
        return self._latest_response

    def _setup_ui(self):
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(14)

        # 1. Ultron 3D Holographic Orb Widget
        self.ultron_widget = UltronGLWidget(self.config, self)
        self.ultron_widget.setFixedSize(160, 160)

        # 2. Glassmorphic Interactive Session HUD Container
        self.hud_card = QFrame(self)
        self.hud_card.setObjectName("hudCard")
        self.hud_card.setMinimumSize(580, 420)
        hud_layout = QVBoxLayout(self.hud_card)
        hud_layout.setContentsMargins(16, 14, 16, 14)
        hud_layout.setSpacing(10)

        # Top Bar: Title + Session Meta + Status + Session Controls + Close
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        self.lbl_title = QLabel("ORTHO // SESSION")
        self.lbl_title.setObjectName("titleLabel")

        self.lbl_session_meta = QLabel("New session")
        self.lbl_session_meta.setObjectName("sessionMetaBadge")

        self.lbl_status = QLabel("READY")
        self.lbl_status.setObjectName("statusBadge")

        self.btn_sessions = QPushButton("Sessions")
        self.btn_sessions.setObjectName("miniBtn")
        self.btn_sessions.setToolTip("Open /resume session picker")
        self.btn_sessions.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sessions.clicked.connect(lambda: self.resume_requested.emit(""))

        self.btn_new_session = QPushButton("+ New")
        self.btn_new_session.setObjectName("miniBtn")
        self.btn_new_session.setToolTip("Start a new screenshot session (/new)")
        self.btn_new_session.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new_session.clicked.connect(self.new_session_requested.emit)

        self.btn_close = QPushButton("✕")
        self.btn_close.setObjectName("closeBtn")
        self.btn_close.setFixedSize(24, 24)
        self.btn_close.clicked.connect(self._on_close)

        top_bar.addWidget(self.lbl_title)
        top_bar.addWidget(self.lbl_session_meta)
        top_bar.addStretch()
        top_bar.addWidget(self.btn_sessions)
        top_bar.addWidget(self.btn_new_session)
        top_bar.addWidget(self.lbl_status)
        top_bar.addWidget(self.btn_close)

        # Center Body: Stacked Transcript vs Codex-style /resume Picker
        self.body_stack = QStackedWidget()

        self.transcript_scroll = QScrollArea()
        self.transcript_scroll.setObjectName("transcriptScroll")
        self.transcript_scroll.setWidgetResizable(True)
        self.transcript_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.transcript_scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.transcript_container = QWidget()
        self.transcript_container.setObjectName("transcriptContainer")
        self.transcript_layout = QVBoxLayout(self.transcript_container)
        self.transcript_layout.setContentsMargins(4, 4, 4, 4)
        self.transcript_layout.setSpacing(8)

        self.thinking_banner = QLabel("Reasoning via Antigravity...")
        self.thinking_banner.setObjectName("thinkingBanner")
        self.thinking_banner.setWordWrap(True)
        self.thinking_banner.hide()

        self.transcript_layout.addWidget(self.thinking_banner)
        self.transcript_layout.addStretch(1)
        self.transcript_scroll.setWidget(self.transcript_container)

        self.session_picker = SessionPickerWidget(self)
        self.session_picker.session_selected.connect(self._on_picker_selected)
        self.session_picker.archive_requested.connect(self.archive_session_requested.emit)
        self.session_picker.cancelled.connect(self.close_session_picker)

        self.body_stack.addWidget(self.transcript_scroll)
        self.body_stack.addWidget(self.session_picker)

        # Bottom Composer + Action Buttons
        self.composer = SessionPromptInput(self)
        self.composer.submitted.connect(self._submit_composer)

        action_bar = QHBoxLayout()
        action_bar.setSpacing(8)
        self.lbl_char_count = QLabel("")
        self.lbl_char_count.setObjectName("charCountLabel")

        self.btn_screenshot_again = QPushButton("📷 Screenshot Again")
        self.btn_screenshot_again.setObjectName("secondaryActionBtn")
        self.btn_screenshot_again.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_screenshot_again.clicked.connect(self.screenshot_requested.emit)

        self.btn_copy = QPushButton("📋 Copy Response")
        self.btn_copy.setObjectName("actionBtn")
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.setEnabled(False)
        self.btn_copy.clicked.connect(self._on_copy_response)

        self.btn_send = QPushButton("Send ↵")
        self.btn_send.setObjectName("actionBtn")
        self.btn_send.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_send.clicked.connect(self._submit_composer)

        action_bar.addWidget(self.lbl_char_count)
        action_bar.addStretch()
        action_bar.addWidget(self.btn_screenshot_again)
        action_bar.addWidget(self.btn_copy)
        action_bar.addWidget(self.btn_send)

        hud_layout.addLayout(top_bar)
        hud_layout.addWidget(self.body_stack, stretch=1)
        hud_layout.addWidget(self.composer)
        hud_layout.addLayout(action_bar)

        root_layout.addWidget(self.ultron_widget, alignment=Qt.AlignmentFlag.AlignTop)
        root_layout.addWidget(self.hud_card, stretch=1)

        self._apply_styling()

    def _apply_styling(self):
        self.setStyleSheet("""
            QWidget {
                font-family: 'Inter', 'Segoe UI', system-ui, sans-serif;
            }
            #hudCard {
                background-color: rgba(10, 16, 26, 0.78);
                border: 1px solid rgba(0, 229, 255, 0.42);
                border-radius: 10px;
            }
            #titleLabel {
                color: #00E5FF;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 1.5px;
            }
            #sessionMetaBadge {
                color: #B2EBF2;
                background-color: rgba(0, 229, 255, 0.09);
                border: 1px solid rgba(0, 229, 255, 0.22);
                border-radius: 4px;
                font-size: 10px;
                padding: 2px 6px;
            }
            #statusBadge {
                background-color: rgba(0, 229, 255, 0.15);
                color: #00E5FF;
                font-size: 10px;
                font-weight: 700;
                border: 1px solid rgba(0, 229, 255, 0.4);
                border-radius: 4px;
                padding: 2px 6px;
            }
            #closeBtn {
                background-color: transparent;
                color: #78909C;
                font-size: 13px;
                font-weight: bold;
                border: none;
            }
            #closeBtn:hover {
                color: #FF5252;
            }
            #transcriptScroll, #transcriptContainer {
                background-color: rgba(6, 10, 18, 0.42);
                border: 1px solid rgba(0, 229, 255, 0.20);
                border-radius: 6px;
            }
            #turn_user {
                background-color: rgba(16, 36, 56, 0.65);
                border: 1px solid rgba(0, 229, 255, 0.25);
                border-radius: 6px;
            }
            #turn_assistant {
                background-color: rgba(8, 14, 24, 0.78);
                border: 1px solid rgba(0, 229, 255, 0.42);
                border-radius: 6px;
            }
            #turn_system {
                background-color: rgba(30, 41, 59, 0.62);
                border: 1px solid rgba(148, 163, 184, 0.35);
                border-radius: 6px;
            }
            #roleBadge_user {
                color: #80DEEA;
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 0.8px;
            }
            #roleBadge_assistant {
                color: #00E5FF;
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 0.8px;
            }
            #roleBadge_system {
                color: #FBBF24;
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 0.8px;
            }
            #snipBadge {
                color: #E0F7FA;
                background-color: rgba(0, 229, 255, 0.16);
                border: 1px solid rgba(0, 229, 255, 0.35);
                border-radius: 4px;
                font-size: 10px;
                padding: 1px 6px;
            }
            #turnMeta {
                color: #80DEEA;
                font-size: 10px;
            }
            #turnBody {
                color: #ECEFF1;
                font-size: 13px;
            }
            #thinkingBanner {
                color: #00E5FF;
                background-color: rgba(0, 229, 255, 0.10);
                border: 1px dashed rgba(0, 229, 255, 0.45);
                border-radius: 6px;
                padding: 8px 10px;
                font-size: 12px;
            }
            #composerInput {
                background-color: rgba(6, 10, 18, 0.72);
                color: #FFFFFF;
                font-size: 13px;
                border: 1px solid rgba(0, 229, 255, 0.35);
                border-radius: 6px;
                padding: 6px 8px;
            }
            #composerInput:focus {
                border: 1px solid #00E5FF;
                background-color: rgba(10, 20, 34, 0.92);
            }
            #charCountLabel {
                color: #80DEEA;
                font-size: 11px;
                font-weight: 600;
            }
            #miniBtn {
                background-color: rgba(20, 32, 48, 0.75);
                color: #CFD8DC;
                font-size: 11px;
                font-weight: 600;
                border: 1px solid rgba(0, 229, 255, 0.28);
                border-radius: 4px;
                padding: 2px 8px;
            }
            #miniBtn:hover {
                border-color: #00E5FF;
                color: #FFFFFF;
                background-color: rgba(0, 229, 255, 0.2);
            }
            #secondaryActionBtn {
                background-color: rgba(20, 32, 48, 0.85);
                color: #E0F7FA;
                font-size: 12px;
                font-weight: 600;
                border: 1px solid rgba(0, 229, 255, 0.45);
                border-radius: 5px;
                padding: 5px 12px;
            }
            #secondaryActionBtn:hover {
                background-color: rgba(0, 229, 255, 0.25);
                color: #FFFFFF;
            }
            #actionBtn {
                background-color: rgba(0, 229, 255, 0.22);
                color: #FFFFFF;
                font-size: 12px;
                font-weight: 600;
                border: 1px solid #00E5FF;
                border-radius: 5px;
                padding: 5px 14px;
            }
            #actionBtn:hover {
                background-color: rgba(0, 229, 255, 0.4);
            }
            #actionBtn:disabled, #secondaryActionBtn:disabled, #miniBtn:disabled {
                opacity: 0.45;
            }
            #pickerHeader {
                color: #00E5FF;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 1px;
            }
            #pickerHint, #pickerEmpty {
                color: #90A4AE;
                font-size: 11px;
            }
            #pickerFilter {
                background-color: rgba(6, 10, 18, 0.82);
                color: #FFFFFF;
                font-size: 12px;
                border: 1px solid rgba(0, 229, 255, 0.45);
                border-radius: 5px;
                padding: 6px 8px;
            }
            #pickerList {
                background-color: rgba(6, 10, 18, 0.65);
                color: #ECEFF1;
                border: 1px solid rgba(0, 229, 255, 0.25);
                border-radius: 6px;
                font-size: 12px;
                padding: 4px;
            }
            #pickerList::item {
                padding: 6px 8px;
                border-radius: 4px;
            }
            #pickerList::item:selected {
                background-color: rgba(0, 229, 255, 0.24);
                border: 1px solid #00E5FF;
                color: #FFFFFF;
            }
        """)

    def clear_transcript(self) -> None:
        """Removes all turn bubbles from the transcript view."""
        for widget in self._turn_widgets:
            self.transcript_layout.removeWidget(widget)
            widget.deleteLater()
        self._turn_widgets.clear()
        self._latest_response = ""
        self.lbl_char_count.setText("")
        self.btn_copy.setEnabled(False)
        self.thinking_banner.hide()

    def load_session(self, session: OrthoSession) -> None:
        """Populates the HUD from a persisted OrthoSession."""
        self.clear_transcript()
        self.close_session_picker()

        snip_count = sum(1 for t in session.turns if t.image_path is not None)
        turn_count = len(session.turns)
        self.lbl_session_meta.setText(f"{session.id[:8]} · {turn_count}t · {snip_count}s")

        for turn in session.turns:
            self._append_turn_widget(turn)

        self.lbl_status.setText("READY")
        self.ultron_widget.set_state("ANSWERING" if self._latest_response else "SCANNING")
        self.set_busy(False)
        self._scroll_to_bottom()
        self.focus_composer()

    def _append_turn_widget(self, turn: OrthoTurn) -> None:
        img_size = (
            (turn.image_width, turn.image_height)
            if turn.image_width and turn.image_height
            else None
        )
        bubble = TurnBubble(
            role=turn.role,
            text=turn.text,
            image_path=turn.image_path,
            image_size=img_size,
            parent=self.transcript_container,
        )
        bubble.copy_turn_requested.connect(self._copy_text)
        # Insert before thinking_banner + trailing stretch
        insert_pos = max(0, self.transcript_layout.count() - 2)
        self.transcript_layout.insertWidget(insert_pos, bubble)
        self._turn_widgets.append(bubble)

        if turn.role == "assistant":
            self._latest_response = turn.text.strip()
            self.lbl_char_count.setText(f"{len(self._latest_response)} chars")
            self.btn_copy.setEnabled(bool(self._latest_response))

    def append_user_turn(
        self,
        text: str,
        image_path: Path | None = None,
        image_size: tuple[int, int] | None = None,
    ) -> None:
        """Adds a user prompt / screenshot turn card to the live transcript."""
        self.close_session_picker()
        turn = OrthoTurn(
            id=0,
            session_id="",
            turn_index=len(self._turn_widgets),
            role="user",
            text=text,
            image_path=image_path,
            image_width=image_size[0] if image_size else None,
            image_height=image_size[1] if image_size else None,
        )
        self._append_turn_widget(turn)
        self._scroll_to_bottom()

    def append_system_message(self, text: str) -> None:
        """Adds an ephemeral system/help card to the transcript."""
        turn = OrthoTurn(
            id=0,
            session_id="",
            turn_index=len(self._turn_widgets),
            role="system",
            text=text,
        )
        self._append_turn_widget(turn)
        self._scroll_to_bottom()

    def update_session_meta(self, session_id: str, turn_count: int, snip_count: int) -> None:
        self.lbl_session_meta.setText(f"{session_id[:8]} · {turn_count}t · {snip_count}s")

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.btn_send.setEnabled(not busy)
        self.btn_screenshot_again.setEnabled(not busy)
        self.btn_sessions.setEnabled(not busy)
        self.btn_new_session.setEnabled(not busy)

    def set_loading(self, message: str = "Reasoning via Antigravity...") -> None:
        self.close_session_picker()
        self.ultron_widget.set_state("THINKING")
        self.lbl_status.setText("THINKING")
        self.thinking_banner.setText(message)
        self.thinking_banner.show()
        self.btn_copy.setEnabled(False)
        self.set_busy(True)
        self._scroll_to_bottom()

    def set_response(self, text: str) -> None:
        self.thinking_banner.hide()
        self.ultron_widget.set_state("ANSWERING")
        self.lbl_status.setText("READY")
        clean_text = text.strip()
        turn = OrthoTurn(
            id=0,
            session_id="",
            turn_index=len(self._turn_widgets),
            role="assistant",
            text=clean_text,
        )
        self._append_turn_widget(turn)
        self.set_busy(False)
        self._scroll_to_bottom()
        self.focus_composer()

    def set_error(self, error: str) -> None:
        self.thinking_banner.hide()
        self.ultron_widget.set_state("SCANNING")
        self.lbl_status.setText("ERROR")
        self.append_system_message(f"Error: {error}")
        self.btn_copy.setEnabled(bool(self._latest_response))
        self.set_busy(False)
        self._scroll_to_bottom()
        self.focus_composer()

    def open_session_picker(
        self,
        sessions: list[SessionSummary],
        active_session_id: str | None = None,
        initial_filter: str = "",
    ) -> None:
        """Opens the Codex-style /resume picker inside the HUD."""
        self.session_picker.set_sessions(
            sessions,
            active_session_id=active_session_id,
            initial_filter=initial_filter,
        )
        self.body_stack.setCurrentWidget(self.session_picker)

    def close_session_picker(self) -> None:
        if self.body_stack.currentIndex() != 0:
            self.body_stack.setCurrentIndex(0)
            self.focus_composer()

    def _on_picker_selected(self, session_id: str) -> None:
        self.close_session_picker()
        self.session_chosen.emit(session_id)

    def _submit_composer(self) -> None:
        if self._busy:
            return
        raw = self.composer.toPlainText().strip()
        if not raw:
            return

        self.composer.record_history(raw)
        self.composer.clear()

        if raw.startswith("/"):
            self._handle_slash_command(raw)
            return

        self.prompt_submitted.emit(raw)

    def _handle_slash_command(self, raw: str) -> None:
        parts = raw.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd == "/resume":
            self.resume_requested.emit(arg)
        elif cmd == "/new":
            self.new_session_requested.emit()
        elif cmd in ("/snip", "/screenshot"):
            self.screenshot_requested.emit()
        elif cmd == "/help":
            self.append_system_message(_HELP_TEXT)
        else:
            self.append_system_message(
                f"Unknown command: {cmd}. Try /resume, /new, /snip, or /help."
            )

    def focus_composer(self) -> None:
        self.raise_()
        self.activateWindow()
        if self.body_stack.currentWidget() is self.session_picker:
            self.session_picker.filter_input.setFocus()
        else:
            self.composer.setFocus()

    def _scroll_to_bottom(self) -> None:
        self._scroll_timer.start(0)

    def _apply_scroll_to_bottom(self) -> None:
        try:
            bar = self.transcript_scroll.verticalScrollBar()
            if bar is not None:
                bar.setValue(bar.maximum())
        except RuntimeError:
            pass

    def position_near(self, box: Tuple[int, int, int, int], screen_rect: QRect):
        """Positions and clamps the session HUD near the snipped region."""
        max_w = max(620, int(screen_rect.width() * 0.85))
        max_h = max(440, int(screen_rect.height() * 0.72))
        self.setMaximumSize(max_w, max_h)
        self.adjustSize()

        w = min(max(self.width(), 780), max_w)
        h = min(max(self.height(), 460), max_h)
        self.resize(w, h)

        x1, y1, x2, y2 = box
        target_x = x1
        target_y = y2 + 10

        if target_y + h > screen_rect.bottom():
            target_y = max(screen_rect.top() + 10, y1 - h - 10)

        target_x = max(screen_rect.left() + 10, min(target_x, screen_rect.right() - w - 10))
        target_y = max(screen_rect.top() + 10, min(target_y, screen_rect.bottom() - h - 10))

        self.move(target_x, target_y)
        self.show()
        self.focus_composer()

    def _copy_text(self, text: str) -> None:
        if text:
            ClipboardHelper.copy_text(text)
            self.lbl_status.setText("COPIED!")

    def _on_copy_response(self):
        self._copy_text(self._latest_response)

    def _on_close(self):
        self.ultron_widget.stop_animation()
        self.dismissed.emit()
        self.close()

    def closeEvent(self, event):
        self.ultron_widget.stop_animation()
        super().closeEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            if self.body_stack.currentWidget() is self.session_picker:
                self.close_session_picker()
            else:
                self._on_close()
        elif event.key() == Qt.Key.Key_C and (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ) and not self.composer.hasFocus():
            self._on_copy_response()
        else:
            super().keyPressEvent(event)
