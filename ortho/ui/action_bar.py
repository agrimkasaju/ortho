"""Floating action toolbar attached to the active selection box with prompt input."""

from __future__ import annotations
from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget


class ActionBar(QWidget):
    copy_clicked = pyqtSignal()
    ask_ortho_clicked = pyqtSignal(str)  # Emits custom user prompt
    draft_intro_clicked = pyqtSignal(str)  # Emits prompt anchored to LinkedIn outreach mode
    new_session_clicked = pyqtSignal(str)  # Emits prompt text to run in a brand-new session
    cancel_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.SubWindow)
        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)

        # Custom Prompt Input
        self.input_prompt = QLineEdit()
        self.input_prompt.setPlaceholderText("Prompt Ortho... (e.g. 'Draft a message', 'Follow up', 'Fix this bug')")
        self.input_prompt.setMinimumWidth(340)
        self.input_prompt.returnPressed.connect(self._on_ask)

        self.btn_ask = QPushButton("✨ Ask Ortho")
        self.btn_ask.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ask.clicked.connect(self._on_ask)

        self.btn_draft_intro = QPushButton("🤝 Draft intro")
        self.btn_draft_intro.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_draft_intro.setToolTip("Draft a sincere 200-300 char LinkedIn connection note using your voice & master profile")
        self.btn_draft_intro.clicked.connect(self._on_draft_intro)

        self.btn_new_session = QPushButton("+ New")
        self.btn_new_session.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new_session.setToolTip("Start a fresh session with this screenshot")
        self.btn_new_session.clicked.connect(self._on_new_session)

        self.btn_copy = QPushButton("📋 Copy Image")
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.clicked.connect(self.copy_clicked.emit)

        self.btn_cancel = QPushButton("✕")
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.setFixedWidth(28)
        self.btn_cancel.clicked.connect(self.cancel_clicked.emit)

        layout.addWidget(self.input_prompt)
        layout.addWidget(self.btn_ask)
        layout.addWidget(self.btn_draft_intro)
        layout.addWidget(self.btn_new_session)
        layout.addWidget(self.btn_copy)
        layout.addWidget(self.btn_cancel)

        self.setStyleSheet("""
            QWidget {
                background-color: rgba(10, 16, 26, 0.72);
                border: 1px solid rgba(0, 229, 255, 0.45);
                border-radius: 6px;
            }
            QLineEdit {
                background-color: rgba(6, 10, 18, 0.50);
                color: #FFFFFF;
                font-family: 'Inter', 'Segoe UI', sans-serif;
                font-size: 12px;
                border: 1px solid rgba(0, 229, 255, 0.35);
                border-radius: 4px;
                padding: 4px 8px;
            }
            QLineEdit:focus {
                border: 1px solid #00E5FF;
                background-color: rgba(10, 20, 34, 0.95);
            }
            QPushButton {
                background-color: rgba(20, 32, 48, 0.85);
                color: #E0F7FA;
                font-family: 'Inter', 'Segoe UI', sans-serif;
                font-size: 12px;
                font-weight: 600;
                border: 1px solid rgba(0, 229, 255, 0.3);
                border-radius: 4px;
                padding: 4px 10px;
            }
            QPushButton:hover {
                background-color: rgba(0, 229, 255, 0.25);
                border-color: #00E5FF;
                color: #FFFFFF;
            }
            QPushButton:pressed {
                background-color: rgba(0, 229, 255, 0.45);
            }
        """)

    def _on_ask(self):
        prompt_text = self.input_prompt.text().strip()
        self.ask_ortho_clicked.emit(prompt_text)

    def _on_draft_intro(self):
        prompt_text = self.input_prompt.text().strip()
        self.draft_intro_clicked.emit(prompt_text)

    def _on_new_session(self):
        prompt_text = self.input_prompt.text().strip()
        self.new_session_clicked.emit(prompt_text)

    def update_position(self, selection_rect: QRect, screen_rect: QRect):
        """Positions the toolbar near the bottom-right of the selection box without clipping off-screen."""
        self.adjustSize()
        w = self.width()
        h = self.height()

        # Default placement: below bottom-right edge of selection
        x = selection_rect.right() - w
        y = selection_rect.bottom() + 8

        # If too close to bottom of screen, flip above top edge
        if y + h > screen_rect.bottom():
            y = max(screen_rect.top(), selection_rect.top() - h - 8)

        # Clamping to screen boundaries
        x = max(screen_rect.left() + 4, min(x, screen_rect.right() - w - 4))
        y = max(screen_rect.top() + 4, min(y, screen_rect.bottom() - h - 4))

        self.move(x, y)
        self.show()
        # Automatically focus prompt input so user can immediately type
        self.input_prompt.setFocus()
