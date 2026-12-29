"""Unit tests for SessionStore SQLite catalog and snip asset persistence."""

from PIL import Image
import pytest

from ortho.brain.session_store import SessionStore
from ortho.config import OrthoConfig


def _make_config(tmp_path) -> OrthoConfig:
    return OrthoConfig(
        data_dir=tmp_path / "ortho_data",
        ipc_socket_name="ortho-test-ipc",
    )


def test_create_append_and_get_session(tmp_path):
    cfg = _make_config(tmp_path)
    store = SessionStore(cfg)

    session = store.create_session()
    assert session.title == "New Screenshot Session"
    assert session.agy_conversation_id is None

    img = Image.new("RGB", (120, 80), color=(0, 229, 255))
    snip_path = store.save_snip_asset(session.id, 0, img)
    assert snip_path.is_file()

    t0 = store.append_turn(
        session.id,
        role="user",
        text="Explain this mutex deadlock",
        image_path=snip_path,
        image_size=(120, 80),
    )
    assert t0.turn_index == 0
    assert t0.image_width == 120

    store.bind_agy_conversation(session.id, "agy-conv-abc123")
    t1 = store.append_turn(
        session.id,
        role="assistant",
        text="Lock order inversion between mutex A and B.",
        duration_seconds=2.3,
        input_tokens=400,
        output_tokens=25,
    )
    assert t1.turn_index == 1

    loaded = store.get_session(session.id)
    assert loaded is not None
    assert loaded.title == "Explain this mutex deadlock"
    assert loaded.agy_conversation_id == "agy-conv-abc123"
    assert len(loaded.turns) == 2
    assert loaded.turns[0].image_path == snip_path
    assert loaded.turns[1].text.startswith("Lock order inversion")

    # Prefix lookup works cleanly
    by_prefix = store.get_session(session.id[:6])
    assert by_prefix is not None
    assert by_prefix.id == session.id


def test_list_sessions_filtering_and_archive(tmp_path):
    cfg = _make_config(tmp_path)
    store = SessionStore(cfg)

    s1 = store.create_session()
    store.append_turn(s1.id, role="user", text="C++ semaphore bug")
    img = Image.new("RGB", (32, 32))
    p = store.save_snip_asset(s1.id, 1, img)
    store.append_turn(s1.id, role="user", text="Second snip", image_path=p, image_size=(32, 32))

    s2 = store.create_session()
    store.append_turn(s2.id, role="user", text="Workday 200 char question")

    all_sessions = store.list_sessions()
    assert len(all_sessions) == 2
    # Most recently updated appears first
    assert all_sessions[0].id == s2.id
    assert all_sessions[1].snip_count == 1
    assert all_sessions[1].turn_count == 2

    filtered = store.list_sessions(query="semaphore")
    assert [s.id for s in filtered] == [s1.id]

    assert store.archive_session(s2.id) is True
    active_only = store.list_sessions()
    assert [s.id for s in active_only] == [s1.id]
    with_archived = store.list_sessions(include_archived=True)
    assert len(with_archived) == 2


def test_delete_session_cleans_assets(tmp_path):
    cfg = _make_config(tmp_path)
    store = SessionStore(cfg)

    s = store.create_session()
    p = store.save_snip_asset(s.id, 0, Image.new("RGB", (16, 16)))
    store.append_turn(s.id, role="user", text="(Screenshot)", image_path=p, image_size=(16, 16))
    assert p.parent.is_dir()

    assert store.delete_session(s.id) is True
    assert store.get_session(s.id) is None
    assert not p.parent.exists()


def test_migrate_legacy_session_once(tmp_path):
    cfg = _make_config(tmp_path)
    legacy_file = tmp_path / ".session_id"
    legacy_file.write_text("legacy-uuid-777", encoding="utf-8")

    store = SessionStore(cfg)
    migrated = store.migrate_legacy_session(legacy_file)
    assert migrated is not None
    assert migrated.agy_conversation_id == "legacy-uuid-777"
    # Second call does nothing because catalog is non-empty
    assert store.migrate_legacy_session(legacy_file) is None


def test_active_session_id_persistence_and_cleanup(tmp_path):
    cfg = _make_config(tmp_path)
    store = SessionStore(cfg)

    assert store.get_active_session_id() is None
    assert store.get_active_session() is None

    s1 = store.create_session("Ongoing Session")
    store.set_active_session_id(s1.id)
    assert store.get_active_session_id() == s1.id
    loaded = store.get_active_session()
    assert loaded is not None and loaded.id == s1.id

    # Archiving active session clears active_session_id
    store.archive_session(s1.id, archived=True)
    assert store.get_active_session_id() is None
    assert store.get_active_session() is None

    # Deleting active session clears active_session_id
    s2 = store.create_session("Second Session")
    store.set_active_session_id(s2.id)
    store.delete_session(s2.id)
    assert store.get_active_session_id() is None
