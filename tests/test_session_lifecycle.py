"""Offscreen lifecycle tests for OrthoApp multi-turn sessions, re-snip, and /resume."""

import os
from unittest.mock import MagicMock

from PIL import Image
from PyQt6.QtWidgets import QApplication
import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from ortho.__main__ import OrthoApp
from ortho.brain.antigravity_bridge import AntigravityResponse
from ortho.brain.session_store import SessionStore
from ortho.config import OrthoConfig


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture
def make_app(tmp_path):
    created: list[OrthoApp] = []

    def _factory() -> tuple[OrthoApp, SessionStore, MagicMock]:
        cfg = OrthoConfig(
            data_dir=tmp_path / "ortho_data",
            ipc_socket_name=f"ortho-test-{tmp_path.name}",
        )
        store = SessionStore(cfg)

        grabber = MagicMock()
        grabber.capture_full_desktop.return_value = Image.new("RGB", (800, 600), color=(20, 30, 40))
        grabber.crop_region.return_value = Image.new("RGB", (200, 120), color=(0, 229, 255))
        grabber.save_image_to_shm.side_effect = lambda img, path: path

        bridge = MagicMock()
        profile_loader = MagicMock()
        profile_loader.get_raw_profile.return_value = "Candidate: Agrim Kasaju"

        app = OrthoApp(
            config=cfg,
            single_shot=True,
            grabber=grabber,
            bridge=bridge,
            store=store,
            profile_loader=profile_loader,
        )
        created.append(app)
        return app, store, bridge

    yield _factory

    for app in created:
        app.stop()
        if app.active_overlay is not None:
            app.active_overlay.close()
        app._close_all_canvases()


def test_resnip_cancel_restores_active_session_hud(qapp, make_app):
    app, store, _ = make_app()
    session = store.create_session("Initial Debug Session", agy_conversation_id="conv-100")
    store.append_turn(session.id, role="user", text="First question")
    store.append_turn(session.id, role="assistant", text="First answer")
    loaded = store.get_session(session.id)
    assert loaded is not None

    app.open_resumed_session(loaded)
    assert app.active_overlay is not None
    assert app.active_overlay.isVisible() is True

    # Simulate Screenshot Again -> hide HUD, then user presses Esc on canvas
    app.active_overlay.hide()
    app._is_resnip = True
    app._handle_canvas_dismissed()

    assert app._is_resnip is False
    assert app.active_overlay is not None
    assert app.active_overlay.isVisible() is True
    assert app.active_session is not None
    assert app.active_session.id == session.id


def test_follow_up_and_resume_switching(qapp, make_app):
    app, store, bridge = make_app()

    s1 = store.create_session("Session One", agy_conversation_id="conv-one")
    store.append_turn(s1.id, role="user", text="Analyze race condition")
    store.append_turn(s1.id, role="assistant", text="Use mutex around queue.")

    s2 = store.create_session("Session Two", agy_conversation_id="conv-two")
    store.append_turn(s2.id, role="user", text="Summarize Lumentum co-op")
    store.append_turn(s2.id, role="assistant", text="Automated OCS validation in C#.")

    # Open Session One and simulate a follow-up completion
    app.open_resumed_session(store.get_session(s1.id))
    assert app.active_overlay is not None

    app.store.append_turn(s1.id, role="user", text="Make it shorter")
    app.request_generation += 1
    gen = app.request_generation
    app.in_flight = True

    app._on_antigravity_finished(
        gen,
        s1.id,
        AntigravityResponse(
            success=True,
            text="Protect queue with a mutex.",
            conversation_id="conv-one",
        ),
    )

    assert app.in_flight is False
    assert "Protect queue with a mutex." in app.active_overlay.latest_response_text

    # Switch to Session Two via /resume selection
    app._handle_session_chosen(s2.id)
    assert app.active_session is not None
    assert app.active_session.id == s2.id
    assert "Automated OCS validation in C#." in app.active_overlay.latest_response_text

    # Late stale response from generation `gen` must not overwrite Session Two HUD
    app._on_antigravity_finished(
        gen,
        s1.id,
        AntigravityResponse(success=True, text="Stale response", conversation_id="conv-one"),
    )
    assert "Automated OCS validation in C#." in app.active_overlay.latest_response_text


def test_new_session_and_ipc_busy_guard(qapp, make_app):
    app, store, _ = make_app()
    s1 = store.create_session("Active Work", agy_conversation_id="conv-work")
    store.append_turn(s1.id, role="user", text="Q1")
    store.append_turn(s1.id, role="assistant", text="A1")

    app.open_resumed_session(store.get_session(s1.id))
    assert app.active_overlay is not None

    # When in_flight is True, IPC trigger_snip must not destroy HUD or open canvases
    app.in_flight = True
    app._on_ipc_command({"action": "trigger_snip"})
    assert len(app.active_canvases) == 0
    app.in_flight = False

    # /new clears live session state cleanly while preserving s1 in store
    app._handle_new_session()
    assert app.active_session is None
    assert app.active_overlay.latest_response_text == ""
    assert store.get_session(s1.id) is not None


def test_ask_ortho_and_resnip_append_to_same_session(qapp, make_app):
    app, store, bridge = make_app()
    bridge.query.return_value = AntigravityResponse(
        success=True,
        text="Analyzed first snip.",
        conversation_id="conv-multi-1",
    )

    from PyQt6.QtGui import QGuiApplication
    screen = QGuiApplication.primaryScreen()
    assert screen is not None

    screen_crop = Image.new("RGB", (800, 600))
    app._handle_ask_ortho((10, 10, 210, 130), screen_crop, screen, "What is this error?")
    assert app.active_session is not None
    first_sid = app.active_session.id
    assert len(app.active_session.turns) == 1
    assert app.active_session.turns[0].image_path is not None
    assert app.active_session.turns[0].image_path.is_file()

    # Simulate worker finishing first turn
    app._on_antigravity_finished(
        app.request_generation,
        first_sid,
        bridge.query.return_value,
    )
    assert app.active_session.agy_conversation_id == "conv-multi-1"

    # Re-snip into the same active session
    app._handle_ask_ortho((50, 50, 250, 170), screen_crop, screen, "And this second part?")
    assert app.active_session.id == first_sid
    assert len(app.active_session.turns) == 3  # user1, assistant1, user2
    assert app.active_session.turns[2].image_path is not None
    assert app.active_session.turns[2].image_path != app.active_session.turns[0].image_path
    if app.active_overlay is not None:
        app.active_overlay.close()


def test_persisted_active_session_reused_across_restarts_until_new_session(qapp, make_app):
    from PyQt6.QtGui import QGuiApplication

    screen = QGuiApplication.primaryScreen()
    assert screen is not None
    screen_crop = Image.new("RGB", (800, 600))

    app1, store1, bridge1 = make_app()
    bridge1.query.return_value = AntigravityResponse(
        success=True, text="First answer", conversation_id="conv-persist-1"
    )
    app1._handle_ask_ortho((10, 10, 210, 130), screen_crop, screen, "First screenshot")
    first_sid = app1.active_session.id
    app1._on_antigravity_finished(app1.request_generation, first_sid, bridge1.query.return_value)
    assert store1.get_active_session_id() == first_sid
    app1._handle_overlay_dismissed()

    # Second OrthoApp (simulating new --trigger process after closing HUD) reuses the same session
    app2, store2, bridge2 = make_app()
    assert app2.active_session is not None and app2.active_session.id == first_sid
    bridge2.query.return_value = AntigravityResponse(
        success=True, text="Second answer", conversation_id="conv-persist-1"
    )
    app2._handle_ask_ortho((20, 20, 220, 140), screen_crop, screen, "Second screenshot")
    assert app2.active_session.id == first_sid
    assert len(app2.active_session.turns) == 3
    assert len(app2.active_overlay._turn_widgets) == 3
    app2._on_antigravity_finished(app2.request_generation, first_sid, bridge2.query.return_value)

    # Clicking + New clears active_session_id and starts a fresh session
    app2._handle_new_session()
    assert store2.get_active_session_id() is None
    app2._handle_ask_ortho((30, 30, 230, 150), screen_crop, screen, "Fresh topic")
    assert app2.active_session.id != first_sid
    assert store2.get_active_session_id() == app2.active_session.id

    # force_new_session=True (from ActionBar + New) also creates a distinct session
    prev_sid = app2.active_session.id
    app2._handle_ask_ortho((40, 40, 240, 160), screen_crop, screen, "Another fresh topic", force_new_session=True)
    assert app2.active_session.id != prev_sid
    assert store2.get_active_session_id() == app2.active_session.id


def test_new_screenshot_in_outreach_session_does_not_inherit_outreach_stickiness(qapp, make_app, tmp_path):
    app, store, bridge = make_app()
    bridge.query.return_value = AntigravityResponse(
        success=True, text="Answer", conversation_id="conv-stickiness-1"
    )
    sess = store.create_session("Mixed Session", agy_conversation_id="conv-stickiness-1", mode="outreach")
    store.set_active_session_id(sess.id)
    app.active_session = store.get_session(sess.id)
    app._ensure_overlay()

    fake_img = tmp_path / "snip.png"
    fake_img.write_bytes(b"\x89PNG\r\n\x1a\n")

    captured = []
    app.signals.antigravity_finished.connect(lambda _g, _sid, resp: captured.append(resp))
    app._dispatch_query(image_path=fake_img, prompt="what can I say here?", loading_msg="Thinking...")

    import time
    deadline = time.monotonic() + 2.0
    while not captured and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)

    assert len(captured) == 1
    assert bridge.query.call_args.kwargs["mode"] == "auto"

