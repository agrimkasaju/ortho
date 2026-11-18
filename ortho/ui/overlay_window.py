"""Glassmorphic HUD overlay window displaying the Ultron visualizer and response card."""

from __future__ import annotations
import logging
from typing import Tuple

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QKeyEvent
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ortho.capture.clipboard_helper import ClipboardHelper
from ortho.config import DEFAULT_CONFIG, OrthoConfig
from ortho.ui.ultron_gl_widget import UltronGLWidget

logger = logging.getLogger("ortho.ui.overlay_window")


class OverlayWindow(QWidget):
    dismissed = pyqtSignal()
    paste_requested = pyqtSignal(str)

    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._setup_ui()

    def _setup_ui(self):
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(14)

        # 1. Ultron 3D Holographic Orb Widget
        self.ultron_widget = UltronGLWidget(self.config, self)
        self.ultron_widget.setFixedSize(160, 160)

        # 2. Glassmorphic HUD Container
        self.hud_card = QFrame(self)
        self.hud_card.setObjectName("hudCard")
        hud_layout = QVBoxLayout(self.hud_card)
        hud_layout.setContentsMargins(16, 14, 16, 14)
        hud_layout.setSpacing(10)

        # Top Bar: Title + Status + Close
        top_bar = QHBoxLayout()
        self.lbl_title = QLabel("ORTHO // COGNITION")
        self.lbl_title.setObjectName("titleLabel")

        self.lbl_status = QLabel("THINKING")
        self.lbl_status.setObjectName("statusBadge")

        self.btn_close = QPushButton("✕")
        self.btn_close.setObjectName("closeBtn")
        self.btn_close.setFixedSize(24, 24)
        self.btn_close.clicked.connect(self._on_close)

        top_bar.addWidget(self.lbl_title)
        top_bar.addStretch()
        top_bar.addWidget(self.lbl_status)
        top_bar.addWidget(self.btn_close)

        # Response Output Box
        self.txt_response = QTextEdit()
        self.txt_response.setReadOnly(True)
        self.txt_response.setObjectName("responseEdit")
        self.txt_response.setMinimumSize(420, 140)

        # Action Buttons Toolbar
        action_bar = QHBoxLayout()
        self.lbl_char_count = QLabel("")
        self.lbl_char_count.setObjectName("charCountLabel")

        self.btn_copy = QPushButton("📋 Copy Response")
        self.btn_copy.setObjectName("actionBtn")
        self.btn_copy.clicked.connect(self._on_copy_response)

        action_bar.addWidget(self.lbl_char_count)
        action_bar.addStretch()
        action_bar.addWidget(self.btn_copy)

        hud_layout.addLayout(top_bar)
        hud_layout.addWidget(self.txt_response)
        hud_layout.addLayout(action_bar)

        root_layout.addWidget(self.ultron_widget, alignment=Qt.AlignmentFlag.AlignTop)
        root_layout.addWidget(self.hud_card)

        self._apply_styling()

    def _apply_styling(self):
        self.setStyleSheet("""
            QWidget {
                font-family: 'Inter', 'Segoe UI', system-ui, sans-serif;
            }
            #hudCard {
                background-color: rgba(10, 16, 26, 0.68);
                border: 1px solid rgba(0, 229, 255, 0.40);
                border-radius: 10px;
            }
            #titleLabel {
                color: #00E5FF;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 1.5px;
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
            #responseEdit {
                background-color: rgba(6, 10, 18, 0.48);
                color: #ECEFF1;
                font-size: 13px;
                line-height: 1.5;
                border: 1px solid rgba(0, 229, 255, 0.25);
                border-radius: 6px;
                padding: 8px;
            }
            #charCountLabel {
                color: #80DEEA;
                font-size: 11px;
                font-weight: 600;
            }
            #actionBtn {
                background-color: rgba(0, 229, 255, 0.2);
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
            #actionBtn:pressed {
                background-color: rgba(0, 229, 255, 0.6);
            }
        """)

    def set_loading(self, message: str = "Reasoning via Antigravity..."):
        self.ultron_widget.set_state("THINKING")
        self.lbl_status.setText("THINKING")
        self.txt_response.setPlainText(message)
        self.lbl_char_count.setText("")
        self.btn_copy.setEnabled(False)

    def set_response(self, text: str):
        self.ultron_widget.set_state("ANSWERING")
        self.lbl_status.setText("READY")
        self.txt_response.setPlainText(text)
        self.btn_copy.setEnabled(True)

        char_len = len(text)
        self.lbl_char_count.setText(f"{char_len} chars")

    def set_error(self, error: str):
        self.ultron_widget.set_state("SCANNING")
        self.lbl_status.setText("ERROR")
        self.txt_response.setPlainText(f"Error: {error}")
        self.btn_copy.setEnabled(False)
        self.lbl_char_count.setText("")

    def position_near(self, box: Tuple[int, int, int, int], screen_rect: QRect):
        """Positions the overlay window directly adjacent to the snipped area without going off-screen."""
        self.adjustSize()
        w = self.width()
        h = self.height()

        x1, y1, x2, y2 = box

        # Prefer placing below the snip
        target_x = x1
        target_y = y2 + 10

        # If it spills past the bottom edge, place above the snip
        if target_y + h > screen_rect.bottom():
            target_y = max(screen_rect.top() + 10, y1 - h - 10)

        # Clamping
        target_x = max(screen_rect.left() + 10, min(target_x, screen_rect.right() - w - 10))
        target_y = max(screen_rect.top() + 10, min(target_y, screen_rect.bottom() - h - 10))

        self.move(target_x, target_y)
        self.show()

    def _on_copy_response(self):
        text = self.txt_response.toPlainText()
        if text:
            ClipboardHelper.copy_text(text)
            self.lbl_status.setText("COPIED!")

    def _on_close(self):
        self.dismissed.emit()
        self.close()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            self._on_close()
        elif event.key() == Qt.Key.Key_C and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self._on_copy_response()
        else:
            super().keyPressEvent(event)
