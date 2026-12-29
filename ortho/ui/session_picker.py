"""Codex-style interactive /resume session picker embedded inside the Ortho HUD."""

from __future__ import annotations

from datetime import datetime, timezone
from PyQt6.QtCore import QEvent, QObject, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ortho.brain.session_store import SessionSummary


def format_relative_time(iso_ts: str, now: datetime | None = None) -> str:
    """Formats an ISO-8601 UTC timestamp as a compact human-readable age."""
    if not iso_ts:
        return ""
    try:
        dt = datetime.fromisoformat(iso_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return iso_ts[:16]

    ref = now or datetime.now(timezone.utc)
    delta_sec = max(0, int((ref - dt).total_seconds()))
    if delta_sec < 60:
        return "just now"
    if delta_sec < 3600:
        return f"{delta_sec // 60}m ago"
    if delta_sec < 86400:
        return f"{delta_sec // 3600}h ago"
    if delta_sec < 86400 * 7:
        return f"{delta_sec // 86400}d ago"
    return dt.astimezone().strftime("%b %d %H:%M")


class SessionPickerWidget(QWidget):
    """Filterable, keyboard-navigable /resume session list modeled after Codex CLI."""

    session_selected = pyqtSignal(str)
    archive_requested = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._all_sessions: list[SessionSummary] = []
        self._active_session_id: str | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        header = QHBoxLayout()
        self.lbl_header = QLabel("RESUME SCREENSHOT SESSION")
        self.lbl_header.setObjectName("pickerHeader")

        self.lbl_hint = QLabel("↑/↓ move · Enter resume · Del archive · Esc back")
        self.lbl_hint.setObjectName("pickerHint")

        self.btn_back = QPushButton("Back")
        self.btn_back.setObjectName("miniBtn")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.clicked.connect(self.cancelled.emit)

        header.addWidget(self.lbl_header)
        header.addStretch()
        header.addWidget(self.lbl_hint)
        header.addWidget(self.btn_back)

        self.filter_input = QLineEdit()
        self.filter_input.setObjectName("pickerFilter")
        self.filter_input.setPlaceholderText("Filter sessions by prompt, title, or ID...")
        self.filter_input.textChanged.connect(self._refresh_list)
        self.filter_input.installEventFilter(self)

        self.session_list = QListWidget()
        self.session_list.setObjectName("pickerList")
        self.session_list.setAlternatingRowColors(False)
        self.session_list.setWordWrap(True)
        self.session_list.itemActivated.connect(self._activate_item)
        self.session_list.installEventFilter(self)

        self.lbl_empty = QLabel("No matching Ortho screenshot sessions found.")
        self.lbl_empty.setObjectName("pickerEmpty")
        self.lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty.hide()

        layout.addLayout(header)
        layout.addWidget(self.filter_input)
        layout.addWidget(self.session_list, stretch=1)
        layout.addWidget(self.lbl_empty)

    def set_sessions(
        self,
        sessions: list[SessionSummary],
        active_session_id: str | None = None,
        initial_filter: str = "",
    ) -> None:
        """Populates the picker list and focuses the filter box."""
        self._all_sessions = list(sessions)
        self._active_session_id = active_session_id
        self.filter_input.blockSignals(True)
        self.filter_input.setText(initial_filter)
        self.filter_input.blockSignals(False)
        self._refresh_list()
        self.filter_input.setFocus()
        self.filter_input.selectAll()

    def _refresh_list(self) -> None:
        query = self.filter_input.text().strip().lower()
        self.session_list.clear()

        matched: list[SessionSummary] = []
        for s in self._all_sessions:
            if not query:
                matched.append(s)
                continue
            haystack = " ".join([
                s.id,
                s.title,
                s.preview,
                s.agy_conversation_id or "",
            ]).lower()
            if query in haystack:
                matched.append(s)

        if not matched:
            self.session_list.hide()
            self.lbl_empty.show()
            return

        self.lbl_empty.hide()
        self.session_list.show()

        for s in matched:
            age = format_relative_time(s.updated_at)
            active_tag = " [active]" if s.id == self._active_session_id else ""
            snip_word = "snip" if s.snip_count == 1 else "snips"
            turn_word = "turn" if s.turn_count == 1 else "turns"
            line1 = f"{s.title}{active_tag}   ·   {age}"
            line2 = f"{s.turn_count} {turn_word} · {s.snip_count} {snip_word} · id:{s.id}"
            if s.preview and s.preview != s.title:
                line2 = f"{line2}  |  {s.preview}"

            item = QListWidgetItem(f"{line1}\n{line2}")
            item.setData(Qt.ItemDataRole.UserRole, s.id)
            item.setSizeHint(QSize(0, 48))
            self.session_list.addItem(item)

        self.session_list.setCurrentRow(0)

    def _activate_current(self) -> None:
        item = self.session_list.currentItem()
        if item is not None:
            self._activate_item(item)

    def _activate_item(self, item: QListWidgetItem) -> None:
        sid = item.data(Qt.ItemDataRole.UserRole)
        if sid:
            self.session_selected.emit(str(sid))

    def _archive_current(self) -> None:
        item = self.session_list.currentItem()
        if item is None:
            return
        sid = item.data(Qt.ItemDataRole.UserRole)
        if sid:
            self.archive_requested.emit(str(sid))

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            key = event.key()
            if key == Qt.Key.Key_Escape:
                self.cancelled.emit()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._activate_current()
                return True
            if key == Qt.Key.Key_Down:
                count = self.session_list.count()
                if count > 0:
                    row = min(count - 1, max(0, self.session_list.currentRow()) + 1)
                    self.session_list.setCurrentRow(row)
                return True
            if key == Qt.Key.Key_Up:
                count = self.session_list.count()
                if count > 0:
                    row = max(0, self.session_list.currentRow() - 1)
                    self.session_list.setCurrentRow(row)
                return True
            if key == Qt.Key.Key_Delete and (
                obj is self.session_list
                or (event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            ):
                self._archive_current()
                return True
        return super().eventFilter(obj, event)
