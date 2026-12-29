"""Fullscreen interactive snipping canvas with live resize handles and dimension badge."""

from __future__ import annotations
import io
import logging
from typing import Tuple

from PIL import Image
from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPaintEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import QWidget

from ortho.ui.action_bar import ActionBar
from ortho.ui.selection_box import Handle, SelectionBox

logger = logging.getLogger("ortho.ui.snipping_canvas")


class SnippingCanvas(QWidget):
    snip_confirmed = pyqtSignal(tuple, str)  # (x1, y1, x2, y2), prompt_text
    intro_requested = pyqtSignal(tuple, str)  # (x1, y1, x2, y2), optional prompt_text
    new_session_requested = pyqtSignal(tuple, str)  # (x1, y1, x2, y2), prompt_text
    copy_requested = pyqtSignal(tuple)  # (x1, y1, x2, y2)
    dismissed = pyqtSignal()

    def __init__(self, full_image: Image.Image, target_screen=None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMouseTracking(True)

        self.full_image = full_image
        self.pixmap = self._pil_to_pixmap(full_image)
        self.selection = SelectionBox()

        # Interaction state
        self.is_creating = False
        self.active_handle = Handle.NONE
        self.drag_start = QPoint()
        self.initial_rect = QRect()

        # Action bar
        self.action_bar = ActionBar(self)
        self.action_bar.hide()
        self.action_bar.copy_clicked.connect(self._on_copy_action)
        self.action_bar.ask_ortho_clicked.connect(self._on_ask_ortho_action)
        self.action_bar.draft_intro_clicked.connect(self._on_draft_intro_action)
        self.action_bar.new_session_clicked.connect(self._on_new_session_action)
        self.action_bar.cancel_clicked.connect(self._on_cancel_action)

        if target_screen:
            self.setScreen(target_screen)
            self.setGeometry(target_screen.geometry())
        else:
            self.setGeometry(0, 0, self.pixmap.width(), self.pixmap.height())

    @staticmethod
    def _pil_to_pixmap(pil_img: Image.Image) -> QPixmap:
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        qimg = QImage()
        qimg.loadFromData(buf.getvalue(), "PNG")
        return QPixmap.fromImage(qimg)

    def get_physical_box(self) -> Tuple[int, int, int, int]:
        """Maps the current normalized logical selection box to physical image coordinates."""
        r = self.selection.normalized()
        win_w = max(1, self.width())
        win_h = max(1, self.height())
        scale_x = self.full_image.width / win_w
        scale_y = self.full_image.height / win_h
        return (
            int(round(r.x() * scale_x)),
            int(round(r.y() * scale_y)),
            int(round((r.x() + r.width()) * scale_x)),
            int(round((r.y() + r.height()) * scale_y)),
        )

    def paintEvent(self, event: QPaintEvent):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        win_w = max(1, self.width())
        win_h = max(1, self.height())
        scale_x = self.pixmap.width() / win_w
        scale_y = self.pixmap.height() / win_h

        # 1. Base full screenshot scaled cleanly to the full window rectangle
        painter.drawPixmap(self.rect(), self.pixmap)

        # 2. Semi-transparent dark overlay (40% tint)
        tint = QColor(0, 0, 0, 110)
        painter.fillRect(self.rect(), tint)

        # 3. Un-tint the active selection area by redrawing that exact slice from raw pixmap
        if self.selection.is_valid():
            r = self.selection.normalized()
            source_r = QRect(
                int(round(r.x() * scale_x)),
                int(round(r.y() * scale_y)),
                int(round(r.width() * scale_x)),
                int(round(r.height() * scale_y)),
            )
            painter.drawPixmap(r, self.pixmap, source_r)

            # Draw cyan border
            pen = QPen(QColor("#00E5FF"))
            pen.setWidth(2)
            painter.setPen(pen)
            painter.drawRect(r)

            # Draw resize handles
            handles = self.selection.get_handles()
            handle_pen = QPen(QColor("#001524"), 1)
            handle_brush = QColor("#00E5FF")
            for h_type, h_rect in handles.items():
                painter.setPen(handle_pen)
                painter.setBrush(handle_brush)
                painter.drawRect(h_rect)

            # Draw dimension text badge
            self._draw_dimension_badge(painter, r)

    def _draw_dimension_badge(self, painter: QPainter, r: QRect):
        text = self.selection.dimension_text()
        font = QFont("Inter", 9, QFont.Weight.DemiBold)
        painter.setFont(font)

        badge_w = 90
        badge_h = 22
        badge_x = r.left()
        badge_y = r.top() - badge_h - 4

        # Flip badge inside box if too close to screen top
        if badge_y < 0:
            badge_y = r.top() + 6

        badge_rect = QRect(badge_x, badge_y, badge_w, badge_h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10, 16, 26, 220))
        painter.drawRoundedRect(badge_rect, 4, 4)

        painter.setPen(QColor("#00E5FF"))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, text)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.pos()
            hit = self.selection.hit_test(pos)

            if hit == Handle.NONE:
                # Start fresh box selection
                self.is_creating = True
                self.active_handle = Handle.NONE
                self.drag_start = pos
                self.selection.set_points(pos, pos)
                self.action_bar.hide()
            else:
                # Start resizing or moving existing selection
                self.is_creating = False
                self.active_handle = hit
                self.drag_start = pos
                self.initial_rect = self.selection.normalized()
                self.action_bar.hide()

            self.update()

    def mouseMoveEvent(self, event: QMouseEvent):
        pos = event.pos()
        bounds = self.rect()

        if self.is_creating:
            self.selection.set_points(self.drag_start, pos)
            self.update()
            return

        if self.active_handle != Handle.NONE:
            dx = pos.x() - self.drag_start.x()
            dy = pos.y() - self.drag_start.y()

            if self.active_handle == Handle.INSIDE:
                self.selection.move_by(dx, dy, bounds)
                self.drag_start = pos
            else:
                self.selection.resize_by(self.active_handle, dx, dy, bounds)
                self.drag_start = pos

            self.update()
            return

        # Update cursor hover shape
        self._update_cursor(self.selection.hit_test(pos))

    def mouseReleaseEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_creating = False
            self.active_handle = Handle.NONE

            if self.selection.is_valid():
                self.action_bar.update_position(self.selection.normalized(), self.rect())
            else:
                self.action_bar.hide()

            self.update()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        modifiers = event.modifiers()

        if key == Qt.Key.Key_Escape:
            self._on_cancel_action()
        elif key == Qt.Key.Key_C and (modifiers & Qt.KeyboardModifier.ControlModifier):
            self._on_copy_action()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._on_ask_ortho_action()
        else:
            super().keyPressEvent(event)

    def _update_cursor(self, hit: Handle):
        cursors = {
            Handle.TOP_LEFT: Qt.CursorShape.SizeFDiagCursor,
            Handle.BOTTOM_RIGHT: Qt.CursorShape.SizeFDiagCursor,
            Handle.TOP_RIGHT: Qt.CursorShape.SizeBDiagCursor,
            Handle.BOTTOM_LEFT: Qt.CursorShape.SizeBDiagCursor,
            Handle.TOP: Qt.CursorShape.SizeVerCursor,
            Handle.BOTTOM: Qt.CursorShape.SizeVerCursor,
            Handle.LEFT: Qt.CursorShape.SizeHorCursor,
            Handle.RIGHT: Qt.CursorShape.SizeHorCursor,
            Handle.INSIDE: Qt.CursorShape.SizeAllCursor,
            Handle.NONE: Qt.CursorShape.CrossCursor,
        }
        self.setCursor(cursors.get(hit, Qt.CursorShape.CrossCursor))

    def _get_current_box(self) -> Tuple[int, int, int, int]:
        r = self.selection.normalized()
        return (r.x(), r.y(), r.x() + r.width(), r.y() + r.height())

    def _on_copy_action(self):
        if self.selection.is_valid():
            self.copy_requested.emit(self._get_current_box())
        self.close()

    def _on_ask_ortho_action(self, prompt: str = ""):
        if self.selection.is_valid():
            user_prompt = prompt or self.action_bar.input_prompt.text().strip()
            self.snip_confirmed.emit(self._get_current_box(), user_prompt)
        self.close()

    def _on_draft_intro_action(self, prompt: str = ""):
        if self.selection.is_valid():
            user_prompt = prompt or self.action_bar.input_prompt.text().strip()
            self.intro_requested.emit(self._get_current_box(), user_prompt)
        self.close()

    def _on_new_session_action(self, prompt: str = ""):
        if self.selection.is_valid():
            user_prompt = prompt or self.action_bar.input_prompt.text().strip()
            self.new_session_requested.emit(self._get_current_box(), user_prompt)
        self.close()

    def _on_cancel_action(self):
        self.dismissed.emit()
        self.close()
