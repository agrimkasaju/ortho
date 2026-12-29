"""SQLite-backed Ortho screenshot session catalog and snip asset store."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
from typing import Iterator
import uuid

from PIL import Image

from ortho.config import DEFAULT_CONFIG, OrthoConfig

logger = logging.getLogger("ortho.brain.session_store")

DEFAULT_SESSION_TITLE = "New Screenshot Session"
_PLACEHOLDER_TITLES = {DEFAULT_SESSION_TITLE, "Screenshot Session"}
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _truncate_line(text: str, max_len: int = 64) -> str:
    cleaned = " ".join(text.strip().split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


@dataclass(frozen=True)
class OrthoTurn:
    id: int
    session_id: str
    turn_index: int
    role: str
    text: str
    image_path: Path | None = None
    image_width: int | None = None
    image_height: int | None = None
    duration_seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    created_at: str = ""


@dataclass(frozen=True)
class SessionSummary:
    id: str
    title: str
    preview: str
    agy_conversation_id: str | None
    turn_count: int
    snip_count: int
    created_at: str
    updated_at: str
    archived: bool = False
    mode: str | None = None


@dataclass
class OrthoSession:
    id: str
    title: str
    agy_conversation_id: str | None
    created_at: str
    updated_at: str
    archived: bool = False
    mode: str | None = None
    turns: list[OrthoTurn] = field(default_factory=list)


class SessionStore:
    """Manages persistent Ortho screenshot sessions and turn history in SQLite."""

    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG):
        self.config = config
        self._ensure_storage_dirs()
        self._init_schema()

    def _ensure_storage_dirs(self) -> None:
        self.config.data_dir.mkdir(parents=True, exist_ok=True)
        self.config.sessions_dir.mkdir(parents=True, exist_ok=True)
        for d in (self.config.data_dir, self.config.sessions_dir):
            try:
                os.chmod(d, 0o700)
            except OSError:
                pass

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.config.sessions_db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    agy_conversation_id TEXT,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    archived INTEGER NOT NULL DEFAULT 0,
                    mode TEXT
                );

                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    turn_index INTEGER NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
                    text TEXT NOT NULL,
                    image_path TEXT,
                    image_width INTEGER,
                    image_height INTEGER,
                    duration_seconds REAL NOT NULL DEFAULT 0.0,
                    input_tokens INTEGER NOT NULL DEFAULT 0,
                    output_tokens INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_updated_at
                    ON sessions(updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_turns_session_order
                    ON turns(session_id, turn_index);
                """
            )
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()}
            if "mode" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN mode TEXT")

    def _safe_session_dir(self, session_id: str) -> Path:
        if not _SAFE_ID_RE.match(session_id):
            raise ValueError(f"Invalid session ID: {session_id!r}")
        target = (self.config.sessions_dir / session_id).resolve()
        if target.parent != self.config.sessions_dir.resolve():
            raise ValueError(f"Unsafe session path outside sessions_dir: {target}")
        target.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(target, 0o700)
        except OSError:
            pass
        return target

    def create_session(
        self,
        title: str = DEFAULT_SESSION_TITLE,
        agy_conversation_id: str | None = None,
        mode: str | None = None,
    ) -> OrthoSession:
        """Creates and persists a new Ortho screenshot session."""
        session_id = uuid.uuid4().hex[:12]
        now = _utc_now_iso()
        clean_title = _truncate_line(title) or DEFAULT_SESSION_TITLE
        clean_mode = mode.strip() if mode else None
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (id, agy_conversation_id, title, created_at, updated_at, archived, mode)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (session_id, agy_conversation_id, clean_title, now, now, clean_mode),
            )
        return OrthoSession(
            id=session_id,
            title=clean_title,
            agy_conversation_id=agy_conversation_id,
            created_at=now,
            updated_at=now,
            archived=False,
            mode=clean_mode,
            turns=[],
        )

    def save_snip_asset(self, session_id: str, turn_index: int, image: Image.Image) -> Path:
        """Persists a cropped screenshot PNG inside the session's asset folder."""
        session_dir = self._safe_session_dir(session_id)
        asset_path = session_dir / f"snip_{turn_index:03d}.png"
        image.save(asset_path, format="PNG", optimize=False)
        return asset_path

    def append_turn(
        self,
        session_id: str,
        role: str,
        text: str,
        image_path: Path | None = None,
        image_size: tuple[int, int] | None = None,
        duration_seconds: float = 0.0,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> OrthoTurn:
        """Appends a turn to an existing session and updates session metadata."""
        if role not in ("user", "assistant", "system"):
            raise ValueError(f"Unsupported turn role: {role!r}")

        now = _utc_now_iso()
        img_str = str(image_path.resolve()) if image_path else None
        img_w = image_size[0] if image_size else None
        img_h = image_size[1] if image_size else None

        with self._connect() as conn:
            sess_row = conn.execute(
                "SELECT id, title FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
            if not sess_row:
                raise KeyError(f"Session not found: {session_id}")

            idx_row = conn.execute(
                "SELECT COALESCE(MAX(turn_index), -1) + 1 AS next_idx FROM turns WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            turn_index = int(idx_row["next_idx"])

            cursor = conn.execute(
                """
                INSERT INTO turns (
                    session_id, turn_index, role, text, image_path,
                    image_width, image_height, duration_seconds,
                    input_tokens, output_tokens, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    turn_index,
                    role,
                    text,
                    img_str,
                    img_w,
                    img_h,
                    float(duration_seconds),
                    int(input_tokens),
                    int(output_tokens),
                    now,
                ),
            )
            turn_id = int(cursor.lastrowid)

            new_title = sess_row["title"]
            if new_title in _PLACEHOLDER_TITLES:
                candidate = _derive_title_candidate(role, text)
                if candidate:
                    new_title = candidate

            conn.execute(
                "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                (new_title, now, session_id),
            )

        return OrthoTurn(
            id=turn_id,
            session_id=session_id,
            turn_index=turn_index,
            role=role,
            text=text,
            image_path=Path(img_str) if img_str else None,
            image_width=img_w,
            image_height=img_h,
            duration_seconds=float(duration_seconds),
            input_tokens=int(input_tokens),
            output_tokens=int(output_tokens),
            created_at=now,
        )

    def bind_agy_conversation(self, session_id: str, agy_conversation_id: str) -> None:
        """Associates an upstream Antigravity conversation ID with this Ortho session."""
        clean_id = agy_conversation_id.strip()
        if not clean_id:
            return
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET agy_conversation_id = ?, updated_at = ? WHERE id = ?",
                (clean_id, _utc_now_iso(), session_id),
            )

    def set_session_mode(self, session_id: str, mode: str | None) -> None:
        """Persist active workflow mode (e.g., outreach, outreach_followup, code) or clear with None."""
        clean_mode = (mode or "").strip() or None
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET mode = ?, updated_at = ? WHERE id = ?",
                (clean_mode, _utc_now_iso(), session_id),
            )

    def list_sessions(
        self,
        query: str = "",
        limit: int = 50,
        include_archived: bool = False,
    ) -> list[SessionSummary]:
        """Lists sessions ordered by most recently updated, optionally filtered by query."""
        q = query.strip()
        params: list[object] = []
        where_clauses: list[str] = []

        if not include_archived:
            where_clauses.append("s.archived = 0")

        if q:
            like = f"%{q}%"
            where_clauses.append(
                """(
                    s.id LIKE ?
                    OR s.title LIKE ?
                    OR COALESCE(s.agy_conversation_id, '') LIKE ?
                    OR EXISTS (
                        SELECT 1 FROM turns t2
                        WHERE t2.session_id = s.id AND t2.text LIKE ?
                    )
                )"""
            )
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        params.append(max(1, int(limit)))

        sql = f"""
            SELECT
                s.id,
                s.title,
                s.agy_conversation_id,
                s.created_at,
                s.updated_at,
                s.archived,
                s.mode,
                COUNT(t.id) AS turn_count,
                SUM(CASE WHEN t.image_path IS NOT NULL THEN 1 ELSE 0 END) AS snip_count,
                COALESCE(
                    (
                        SELECT t_last.text
                        FROM turns t_last
                        WHERE t_last.session_id = s.id AND t_last.role IN ('user', 'assistant')
                        ORDER BY t_last.turn_index DESC
                        LIMIT 1
                    ),
                    ''
                ) AS preview
            FROM sessions s
            LEFT JOIN turns t ON t.session_id = s.id
            {where_sql}
            GROUP BY s.id
            ORDER BY s.updated_at DESC, s.rowid DESC
            LIMIT ?
        """

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        return [
            SessionSummary(
                id=row["id"],
                title=row["title"],
                preview=_truncate_line(row["preview"] or row["title"], 90),
                agy_conversation_id=row["agy_conversation_id"],
                turn_count=int(row["turn_count"] or 0),
                snip_count=int(row["snip_count"] or 0),
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                archived=bool(row["archived"]),
                mode=row["mode"] if "mode" in row.keys() else None,
            )
            for row in rows
        ]

    def get_session(self, session_id_or_prefix: str) -> OrthoSession | None:
        """Loads a session and its chronological turns by exact ID or unique ID prefix."""
        key = session_id_or_prefix.strip()
        if not key:
            return None

        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?",
                (key,),
            ).fetchone()
            if row is None:
                matches = conn.execute(
                    "SELECT * FROM sessions WHERE id LIKE ? ORDER BY updated_at DESC LIMIT 2",
                    (f"{key}%",),
                ).fetchall()
                if len(matches) == 1:
                    row = matches[0]

            if row is None:
                return None

            turn_rows = conn.execute(
                "SELECT * FROM turns WHERE session_id = ? ORDER BY turn_index ASC",
                (row["id"],),
            ).fetchall()

        turns = [
            OrthoTurn(
                id=int(tr["id"]),
                session_id=tr["session_id"],
                turn_index=int(tr["turn_index"]),
                role=tr["role"],
                text=tr["text"],
                image_path=Path(tr["image_path"]) if tr["image_path"] else None,
                image_width=tr["image_width"],
                image_height=tr["image_height"],
                duration_seconds=float(tr["duration_seconds"] or 0.0),
                input_tokens=int(tr["input_tokens"] or 0),
                output_tokens=int(tr["output_tokens"] or 0),
                created_at=tr["created_at"],
            )
            for tr in turn_rows
        ]

        return OrthoSession(
            id=row["id"],
            title=row["title"],
            agy_conversation_id=row["agy_conversation_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            archived=bool(row["archived"]),
            mode=row["mode"] if "mode" in row.keys() else None,
            turns=turns,
        )

    def set_active_session_id(self, session_id: str | None) -> None:
        """Persists or clears the active session ID across snapshots and restarts."""
        clean_id = (session_id or "").strip()
        with self._connect() as conn:
            if not clean_id:
                conn.execute("DELETE FROM app_state WHERE key = 'active_session_id'")
            else:
                conn.execute(
                    """
                    INSERT INTO app_state (key, value) VALUES ('active_session_id', ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (clean_id,),
                )

    def get_active_session_id(self) -> str | None:
        """Returns the persisted active session ID if set."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_state WHERE key = 'active_session_id'"
            ).fetchone()
        if row is None or not row["value"]:
            return None
        return str(row["value"]).strip() or None

    def get_active_session(self) -> OrthoSession | None:
        """Loads the persisted active session if it still exists and is not archived."""
        sid = self.get_active_session_id()
        if not sid:
            return None
        session = self.get_session(sid)
        if session is None or session.archived:
            self.set_active_session_id(None)
            return None
        return session

    def archive_session(self, session_id: str, archived: bool = True) -> bool:
        """Archives or unarchives a session so it is hidden from default /resume lists."""
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE sessions SET archived = ?, updated_at = ? WHERE id = ?",
                (1 if archived else 0, _utc_now_iso(), session_id),
            )
            changed = cur.rowcount > 0
        if changed and archived and self.get_active_session_id() == session_id:
            self.set_active_session_id(None)
        return changed

    def delete_session(self, session_id: str) -> bool:
        """Permanently removes a session and its stored snip PNG assets."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            deleted = cur.rowcount > 0
        if deleted and self.get_active_session_id() == session_id:
            self.set_active_session_id(None)
        if deleted and _SAFE_ID_RE.match(session_id):
            asset_dir = (self.config.sessions_dir / session_id).resolve()
            if asset_dir.exists() and asset_dir.parent == self.config.sessions_dir.resolve():
                shutil.rmtree(asset_dir, ignore_errors=True)
        return deleted

    def migrate_legacy_session(self, session_file: Path | None = None) -> OrthoSession | None:
        """Imports a legacy single-file .session_id once when the catalog is empty."""
        target = session_file or self.config.session_file
        if not target.is_file():
            return None
        try:
            legacy_id = target.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        if not legacy_id:
            return None

        with self._connect() as conn:
            count_row = conn.execute("SELECT COUNT(*) AS cnt FROM sessions").fetchone()
            if int(count_row["cnt"]) > 0:
                return None

        session = self.create_session(
            title="Legacy Ortho Session",
            agy_conversation_id=legacy_id,
        )
        self.append_turn(
            session.id,
            role="system",
            text=f"Imported legacy Antigravity conversation ({legacy_id}).",
        )
        return self.get_session(session.id)


def _derive_title_candidate(role: str, text: str) -> str | None:
    cleaned = text.strip()
    if not cleaned:
        return None
    if role == "user":
        if cleaned == "(Screenshot)":
            return "Screenshot Session"
        return _truncate_line(cleaned, 56)
    if role == "assistant":
        first_line = cleaned.splitlines()[0]
        return _truncate_line(first_line, 56)
    return None
