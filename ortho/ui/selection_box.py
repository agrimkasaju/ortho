"""Selection box geometry, hit testing, and 8-handle resizing logic."""

from __future__ import annotations
from enum import Enum, auto
from typing import Dict, Tuple

from PyQt6.QtCore import QPoint, QRect, QSize


class Handle(Enum):
    NONE = auto()
    INSIDE = auto()
    TOP_LEFT = auto()
    TOP = auto()
    TOP_RIGHT = auto()
    RIGHT = auto()
    BOTTOM_RIGHT = auto()
    BOTTOM = auto()
    BOTTOM_LEFT = auto()
    LEFT = auto()


class SelectionBox:
    HANDLE_SIZE = 10
    MIN_SIZE = 24

    def __init__(self, rect: QRect | None = None):
        self.rect = rect if rect is not None else QRect()

    def is_valid(self) -> bool:
        return self.rect.isValid() and self.rect.width() >= self.MIN_SIZE and self.rect.height() >= self.MIN_SIZE

    def normalized(self) -> QRect:
        return self.rect.normalized()

    def set_points(self, p1: QPoint, p2: QPoint):
        x = min(p1.x(), p2.x())
        y = min(p1.y(), p2.y())
        w = abs(p1.x() - p2.x())
        h = abs(p1.y() - p2.y())
        self.rect = QRect(x, y, w, h)

    def get_handles(self) -> Dict[Handle, QRect]:
        """Calculates bounding rectangles for all 8 resize handles."""
        r = self.normalized()
        if not self.is_valid():
            return {}

        s = self.HANDLE_SIZE
        half = s // 2

        cx = r.x() + r.width() // 2
        cy = r.y() + r.height() // 2
        right = r.x() + r.width()
        bottom = r.y() + r.height()

        return {
            Handle.TOP_LEFT: QRect(r.x() - half, r.y() - half, s, s),
            Handle.TOP: QRect(cx - half, r.y() - half, s, s),
            Handle.TOP_RIGHT: QRect(right - half, r.y() - half, s, s),
            Handle.RIGHT: QRect(right - half, cy - half, s, s),
            Handle.BOTTOM_RIGHT: QRect(right - half, bottom - half, s, s),
            Handle.BOTTOM: QRect(cx - half, bottom - half, s, s),
            Handle.BOTTOM_LEFT: QRect(r.x() - half, bottom - half, s, s),
            Handle.LEFT: QRect(r.x() - half, cy - half, s, s),
        }

    def hit_test(self, point: QPoint) -> Handle:
        """Determines which handle or area the point falls on."""
        if not self.is_valid():
            return Handle.NONE

        handles = self.get_handles()
        for handle_type, handle_rect in handles.items():
            if handle_rect.contains(point):
                return handle_type

        if self.normalized().contains(point):
            return Handle.INSIDE

        return Handle.NONE

    def move_by(self, dx: int, dy: int, max_bounds: QRect | None = None):
        """Translates the selection box by (dx, dy), optionally clamped within bounds."""
        r = self.normalized()
        new_x = r.x() + dx
        new_y = r.y() + dy

        if max_bounds:
            new_x = max(max_bounds.x(), min(new_x, max_bounds.x() + max_bounds.width() - r.width()))
            new_y = max(max_bounds.y(), min(new_y, max_bounds.y() + max_bounds.height() - r.height()))

        self.rect = QRect(new_x, new_y, r.width(), r.height())

    def resize_by(self, handle: Handle, dx: int, dy: int, max_bounds: QRect | None = None):
        """Resizes the box using the grabbed handle while keeping opposing edges fixed."""
        r = self.normalized()
        x, y, w, h = r.x(), r.y(), r.width(), r.height()

        if handle in (Handle.TOP_LEFT, Handle.LEFT, Handle.BOTTOM_LEFT):
            # Left edge moving
            new_w = w - dx
            if new_w >= self.MIN_SIZE:
                x += dx
                w = new_w
        elif handle in (Handle.TOP_RIGHT, Handle.RIGHT, Handle.BOTTOM_RIGHT):
            # Right edge moving
            new_w = w + dx
            if new_w >= self.MIN_SIZE:
                w = new_w

        if handle in (Handle.TOP_LEFT, Handle.TOP, Handle.TOP_RIGHT):
            # Top edge moving
            new_h = h - dy
            if new_h >= self.MIN_SIZE:
                y += dy
                h = new_h
        elif handle in (Handle.BOTTOM_LEFT, Handle.BOTTOM, Handle.BOTTOM_RIGHT):
            # Bottom edge moving
            new_h = h + dy
            if new_h >= self.MIN_SIZE:
                h = new_h

        if max_bounds:
            if x < max_bounds.x():
                w -= (max_bounds.x() - x)
                x = max_bounds.x()
            if y < max_bounds.y():
                h -= (max_bounds.y() - y)
                y = max_bounds.y()
            if x + w > max_bounds.x() + max_bounds.width():
                w = max_bounds.x() + max_bounds.width() - x
            if y + h > max_bounds.y() + max_bounds.height():
                h = max_bounds.y() + max_bounds.height() - y

        self.rect = QRect(x, y, max(self.MIN_SIZE, w), max(self.MIN_SIZE, h))

    def dimension_text(self) -> str:
        r = self.normalized()
        return f"{r.width()} × {r.height()} px"
