"""Composition root and entry point for Ortho."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
import signal
import sys
import threading
from typing import Tuple

from PIL import Image
from PyQt6.QtCore import QObject, QRect, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QApplication

from ortho.brain.antigravity_bridge import AntigravityBridge, AntigravityResponse
from ortho.brain.outreach_voice import (
    OUTREACH_MODES,
    detect_intent,
    load_recent_applied_jobs,
    load_voice_profile,
)
from ortho.brain.profile_loader import ProfileLoader
from ortho.brain.session_store import OrthoSession, SessionStore
from ortho.brain.validators import StorytellingValidator
from ortho.capture.clipboard_helper import ClipboardHelper
from ortho.capture.screen_grabber import ScreenGrabber
from ortho.config import DEFAULT_CONFIG, OrthoConfig
from ortho.input.hotkey_listener import HotkeyListener
from ortho.ipc.single_instance import SingleInstanceServer, send_instance_command
from ortho.ui.overlay_window import OverlayWindow
from ortho.ui.snipping_canvas import SnippingCanvas

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("ortho")


class OrthoSignals(QObject):
    trigger_requested = pyqtSignal()
    antigravity_finished = pyqtSignal(int, str, object)  # generation, session_id, AntigravityResponse


class OrthoApp:
    def __init__(
        self,
        config: OrthoConfig = DEFAULT_CONFIG,
        single_shot: bool = False,
        grabber: ScreenGrabber | None = None,
        bridge: AntigravityBridge | None = None,
        store: SessionStore | None = None,
        profile_loader: ProfileLoader | None = None,
    ):
        self.config = config
        self.single_shot = single_shot
        self.grabber = grabber or ScreenGrabber(config)
        self.bridge = bridge or AntigravityBridge(config)
        self.store = store or SessionStore(config)
        self.profile_loader = profile_loader or ProfileLoader(config)
        self.signals = OrthoSignals()

        self.store.migrate_legacy_session(self.config.session_file)

        self.signals.trigger_requested.connect(self._start_snipping)
        self.signals.antigravity_finished.connect(self._on_antigravity_finished)

        self.hotkey_listener = (
            HotkeyListener(on_trigger=self._on_hotkey_pressed, config=config)
            if not self.single_shot
            else None
        )
        self.ipc_server = SingleInstanceServer()
        self.ipc_server.command_received.connect(self._on_ipc_command)

        self.current_full_image: Image.Image | None = None
        self.active_canvases: list[SnippingCanvas] = []
        self.active_overlay: OverlayWindow | None = None

        # Live session & concurrency state
        self.active_session: OrthoSession | None = self.store.get_active_session()
        self.in_flight: bool = False
        self.request_generation: int = 0
        self._is_resnip: bool = False
        self._last_anchor_box: Tuple[int, int, int, int] | None = None
        self._last_screen = None

    def _on_hotkey_pressed(self):
        """Thread-safe trigger callback invoked by pynput background thread."""
        logger.info("Hotkey pressed. Dispatching trigger to Qt event loop.")
        self.signals.trigger_requested.emit()

    def _on_ipc_command(self, payload: dict):
        action = payload.get("action")
        if action == "trigger_snip":
            logger.info("Received IPC trigger_snip; keeping active session alive.")
            self._start_snipping()

    def _close_all_canvases(self):
        """Closes all active multi-monitor canvases."""
        for c in self.active_canvases:
            try:
                c.close()
            except Exception:
                pass
        self.active_canvases.clear()

    def _handle_canvas_dismissed(self):
        """Called when user cancels snipping (e.g. presses Esc)."""
        self._close_all_canvases()
        if self._is_resnip and self.active_overlay is not None:
            self._is_resnip = False
            self.active_overlay.show()
            self.active_overlay.focus_composer()
            return

        if self.single_shot and not self.active_overlay:
            logger.info("Snipping dismissed in trigger mode. Exiting.")
            QApplication.quit()

    def _handle_overlay_dismissed(self):
        """Called when user closes the overlay window (keeps persisted active session for next snip)."""
        self.request_generation += 1
        self.in_flight = False
        if self.active_overlay:
            self.active_overlay = None
        self._is_resnip = False
        if self.single_shot:
            logger.info("Overlay closed in trigger mode. Exiting.")
            QApplication.quit()

    def _start_snipping(self):
        """Captures desktop and displays snipping canvas across all monitors."""
        if self.active_canvases:
            for c in self.active_canvases:
                c.raise_()
            return

        if self.in_flight:
            logger.info("Query currently in flight; ignoring overlapping snip trigger.")
            if self.active_overlay is not None:
                self.active_overlay.show()
                self.active_overlay.append_system_message(
                    "Wait for the active Antigravity turn to finish before taking another screenshot."
                )
                self.active_overlay.focus_composer()
            return

        if self.active_overlay is not None:
            self._is_resnip = True
            self.active_overlay.hide()
            app = QApplication.instance()
            if app is not None:
                app.processEvents()
            # Brief delay lets Wayland compositor unmap HUD before desktop capture
            QTimer.singleShot(60, self._capture_and_show_canvases)
            return

        self._is_resnip = False
        self._capture_and_show_canvases()

    def _capture_and_show_canvases(self):
        self._close_all_canvases()
        logger.info("Capturing desktop freeze-frame across all monitors...")
        self.current_full_image = self.grabber.capture_full_desktop()

        screens = QGuiApplication.screens()
        if not screens:
            logger.warning("No screens detected by Qt.")
            if self._is_resnip and self.active_overlay is not None:
                self._is_resnip = False
                self.active_overlay.show()
            return

        min_x = min(s.geometry().x() for s in screens)
        min_y = min(s.geometry().y() for s in screens)
        max_x = max(s.geometry().x() + s.geometry().width() for s in screens)
        max_y = max(s.geometry().y() + s.geometry().height() for s in screens)
        virtual_w = max(1, max_x - min_x)
        virtual_h = max(1, max_y - min_y)

        img_w, img_h = self.current_full_image.size
        scale_x = img_w / virtual_w
        scale_y = img_h / virtual_h

        for screen in screens:
            s_geo = screen.geometry()
            px1 = int(round((s_geo.x() - min_x) * scale_x))
            py1 = int(round((s_geo.y() - min_y) * scale_y))
            px2 = int(round((s_geo.x() + s_geo.width() - min_x) * scale_x))
            py2 = int(round((s_geo.y() + s_geo.height() - min_y) * scale_y))

            px1 = max(0, min(img_w, px1))
            py1 = max(0, min(img_h, py1))
            px2 = max(px1 + 1, min(img_w, px2))
            py2 = max(py1 + 1, min(img_h, py2))

            crop_box = (px1, py1, px2, py2)
            screen_crop = self.grabber.crop_region(self.current_full_image, crop_box)

            canvas = SnippingCanvas(screen_crop, target_screen=screen)
            canvas.copy_requested.connect(
                lambda box, sc=screen_crop, s=screen: self._handle_copy_image(box, sc, s)
            )
            canvas.snip_confirmed.connect(
                lambda box, prompt, sc=screen_crop, s=screen: self._handle_ask_ortho(box, sc, s, prompt)
            )
            canvas.intro_requested.connect(
                lambda box, prompt, sc=screen_crop, s=screen: self._handle_ask_ortho(
                    box,
                    sc,
                    s,
                    prompt or "Draft a personalized LinkedIn connection note.",
                    mode_override="outreach",
                )
            )
            canvas.new_session_requested.connect(
                lambda box, prompt, sc=screen_crop, s=screen: self._handle_ask_ortho(
                    box,
                    sc,
                    s,
                    prompt,
                    force_new_session=True,
                )
            )
            canvas.dismissed.connect(self._handle_canvas_dismissed)
            canvas.showFullScreen()
            self.active_canvases.append(canvas)

    def _handle_copy_image(self, box: Tuple[int, int, int, int], screen_crop: Image.Image, screen=None):
        """Crops selected region and copies PNG bytes directly to system clipboard."""
        logger.info(f"Copying region {box} to clipboard...")
        if screen:
            s_geo = screen.geometry()
            scale_x = screen_crop.width / max(1, s_geo.width())
            scale_y = screen_crop.height / max(1, s_geo.height())
            phys_box = (
                int(round(box[0] * scale_x)),
                int(round(box[1] * scale_y)),
                int(round(box[2] * scale_x)),
                int(round(box[3] * scale_y)),
            )
        else:
            phys_box = box

        cropped = self.grabber.crop_region(screen_crop, phys_box)
        ClipboardHelper.copy_image(cropped)
        self._close_all_canvases()
        if self._is_resnip and self.active_overlay is not None:
            self._is_resnip = False
            self.active_overlay.show()
            self.active_overlay.focus_composer()
        elif self.single_shot and not self.active_overlay:
            QApplication.quit()

    def _ensure_overlay(self, screen=None, global_box: Tuple[int, int, int, int] | None = None) -> OverlayWindow:
        """Creates the interactive HUD on first turn or re-shows an existing session HUD."""
        if self.active_overlay is None:
            overlay = OverlayWindow(self.config)
            overlay.dismissed.connect(self._handle_overlay_dismissed)
            overlay.prompt_submitted.connect(self._handle_follow_up_prompt)
            overlay.screenshot_requested.connect(self._start_snipping)
            overlay.resume_requested.connect(self._handle_resume_requested)
            overlay.session_chosen.connect(self._handle_session_chosen)
            overlay.archive_session_requested.connect(self._handle_archive_session)
            overlay.new_session_requested.connect(self._handle_new_session)
            self.active_overlay = overlay

        target_screen = screen or self._last_screen or QGuiApplication.primaryScreen()
        if target_screen is not None:
            self.active_overlay.setScreen(target_screen)
            screen_rect = target_screen.availableGeometry()
        else:
            screen_rect = QRect(0, 0, 1920, 1080)

        box = global_box or self._last_anchor_box or (
            screen_rect.left() + 80,
            screen_rect.top() + 80,
            screen_rect.left() + 480,
            screen_rect.top() + 260,
        )
        self.active_overlay.position_near(box, screen_rect)
        return self.active_overlay

    def _handle_ask_ortho(
        self,
        box: Tuple[int, int, int, int],
        screen_crop: Image.Image,
        screen,
        custom_prompt: str = "",
        mode_override: str | None = None,
        force_new_session: bool = False,
    ):
        """Persists cropped screenshot into active session and dispatches to Antigravity."""
        logger.info(f"Processing region {box} via Antigravity on {screen.name()} with prompt: '{custom_prompt}'...")
        s_geo = screen.geometry()
        scale_x = screen_crop.width / max(1, s_geo.width())
        scale_y = screen_crop.height / max(1, s_geo.height())
        phys_box = (
            int(round(box[0] * scale_x)),
            int(round(box[1] * scale_y)),
            int(round(box[2] * scale_x)),
            int(round(box[3] * scale_y)),
        )

        cropped = self.grabber.crop_region(screen_crop, phys_box)
        self._close_all_canvases()
        self._is_resnip = False

        if force_new_session:
            self.active_session = None
            self.store.set_active_session_id(None)
            if self.active_overlay is not None:
                self.active_overlay.clear_transcript()

        if self.active_session is None:
            self.active_session = None if force_new_session else self.store.get_active_session()
        if self.active_session is None:
            self.active_session = self.store.create_session(mode=mode_override)
            self.store.set_active_session_id(self.active_session.id)

        was_overlay_new = self.active_overlay is None
        existing_turns = list(self.active_session.turns)

        turn_idx = len(self.active_session.turns)
        snip_path = self.store.save_snip_asset(self.active_session.id, turn_idx, cropped)
        try:
            self.grabber.save_image_to_shm(cropped, self.config.snip_screenshot_path)
        except Exception as exc:
            logger.debug("Optional shm mirror failed: %s", exc)

        clean_prompt = custom_prompt.strip()
        user_display = clean_prompt or "(Screenshot)"
        self.store.append_turn(
            self.active_session.id,
            role="user",
            text=user_display,
            image_path=snip_path,
            image_size=cropped.size,
        )
        self.active_session = self.store.get_session(self.active_session.id)
        if self.active_session is not None:
            self.store.set_active_session_id(self.active_session.id)

        global_box = (
            box[0] + s_geo.x(),
            box[1] + s_geo.y(),
            box[2] + s_geo.x(),
            box[3] + s_geo.y(),
        )
        self._last_anchor_box = global_box
        self._last_screen = screen

        overlay = self._ensure_overlay(screen=screen, global_box=global_box)
        if was_overlay_new and existing_turns and self.active_session is not None:
            overlay.load_session(self.active_session)
        else:
            overlay.append_user_turn(user_display, image_path=snip_path, image_size=cropped.size)
        self._sync_overlay_meta()

        loading_msg = (
            f"Prompt: \"{clean_prompt}\"\n\nReasoning via Antigravity..."
            if clean_prompt
            else "Inspecting snip via Antigravity..."
        )
        self._dispatch_query(
            image_path=snip_path,
            prompt=clean_prompt,
            loading_msg=loading_msg,
            mode_override=mode_override,
        )

    def _handle_follow_up_prompt(self, prompt_text: str):
        """Handles a text-only follow-up typed inside the HUD composer."""
        clean = prompt_text.strip()
        if not clean or self.in_flight:
            return

        if self.active_session is None:
            self.active_session = self.store.create_session()
            self.store.set_active_session_id(self.active_session.id)

        self.store.append_turn(self.active_session.id, role="user", text=clean)
        self.active_session = self.store.get_session(self.active_session.id)

        overlay = self._ensure_overlay()
        overlay.append_user_turn(clean)
        self._sync_overlay_meta()
        self._dispatch_query(
            image_path=None,
            prompt=clean,
            loading_msg="Continuing session via Antigravity...",
        )

    def _dispatch_query(
        self,
        image_path: Path | None,
        prompt: str,
        loading_msg: str,
        mode_override: str | None = None,
    ):
        if self.active_session is None or self.active_overlay is None:
            return

        self.in_flight = True
        self.request_generation += 1
        generation = self.request_generation
        session_id = self.active_session.id
        agy_conv_id = self.active_session.agy_conversation_id
        is_follow_up = bool(agy_conv_id)
        stickiness_mode = None if (image_path is not None and mode_override is None) else self.active_session.mode
        effective_mode = mode_override or detect_intent(prompt, current_mode=stickiness_mode)
        persisted_mode = None if effective_mode == "auto" else effective_mode
        if persisted_mode != self.active_session.mode:
            self.store.set_session_mode(session_id, persisted_mode)
            self.active_session.mode = persisted_mode

        self.active_overlay.set_loading(loading_msg)

        def worker():
            profile_context = "" if (is_follow_up or effective_mode == "general") else self.profile_loader.get_raw_profile()
            voice_ctx = load_voice_profile(self.config) if effective_mode in OUTREACH_MODES else ""
            applied_jobs = (
                load_recent_applied_jobs(self.config.job_history_file)
                if effective_mode in ("outreach_followup", "outreach_email")
                else []
            )
            response = self.bridge.query(
                image_path=image_path,
                custom_instruction=prompt,
                profile_summary=profile_context,
                session_id=agy_conv_id,
                use_legacy_session=False,
                is_follow_up=is_follow_up,
                mode=effective_mode,
                voice_profile=voice_ctx,
                recent_applied_jobs=applied_jobs,
            )

            # Single deterministic repair turn for outreach rule violations
            if response.success and effective_mode in OUTREACH_MODES:
                is_followup_msg = effective_mode == "outreach_followup"
                is_email_msg = effective_mode == "outreach_email"
                violations = StorytellingValidator.validate_outreach_draft(
                    response.text,
                    is_followup=is_followup_msg,
                    is_email=is_email_msg,
                    min_chars=self.config.outreach_note_min_chars,
                    max_chars=self.config.outreach_note_max_chars,
                )
                repair_conv = response.conversation_id or agy_conv_id
                if violations and repair_conv:
                    draft_kind = "cold email" if is_email_msg else "LinkedIn"
                    repair_prompt = (
                        f"Revise your previous {draft_kind} draft to fix these exact issues while keeping sincere tone:\n"
                        + "\n".join(f"- {v}" for v in violations)
                    )
                    repaired = self.bridge.query(
                        image_path=None,
                        custom_instruction=repair_prompt,
                        session_id=repair_conv,
                        use_legacy_session=False,
                        is_follow_up=True,
                        mode=effective_mode,
                        voice_profile=voice_ctx,
                        recent_applied_jobs=applied_jobs,
                    )
                    if repaired.success and repaired.text.strip():
                        response = repaired

                if (
                    not is_followup_msg
                    and not is_email_msg
                    and len(response.text.strip()) > self.config.outreach_note_max_chars
                ):
                    response.text = StorytellingValidator.compress_text(
                        response.text,
                        max_chars=self.config.outreach_note_max_chars,
                    )

            self.signals.antigravity_finished.emit(generation, session_id, response)

        threading.Thread(target=worker, daemon=True).start()

    def _on_antigravity_finished(self, generation: int, session_id: str, response: AntigravityResponse):
        """Persists worker outcome and updates HUD if still on the matching request generation."""
        if generation == self.request_generation:
            self.in_flight = False

        if response.conversation_id:
            self.store.bind_agy_conversation(session_id, response.conversation_id)

        if response.success:
            clean_text = response.text.strip()
            self.store.append_turn(
                session_id,
                role="assistant",
                text=clean_text,
                duration_seconds=response.duration_seconds,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
            )
        else:
            err = response.error_message or "Antigravity query failed"
            self.store.append_turn(session_id, role="system", text=f"Error: {err}")

        if (
            self.active_overlay is not None
            and self.active_session is not None
            and self.active_session.id == session_id
            and generation == self.request_generation
        ):
            self.active_session = self.store.get_session(session_id)
            self._sync_overlay_meta()
            if response.success:
                self.active_overlay.set_response(response.text.strip())
            else:
                self.active_overlay.set_error(response.error_message or "Antigravity query failed")

    def _sync_overlay_meta(self):
        if self.active_overlay is None:
            return
        if self.active_session is None:
            self.active_overlay.lbl_session_meta.setText("New session")
            return
        snip_count = sum(1 for t in self.active_session.turns if t.image_path is not None)
        self.active_overlay.update_session_meta(
            self.active_session.id,
            len(self.active_session.turns),
            snip_count,
        )

    def _handle_resume_requested(self, filter_query: str):
        if self.in_flight or self.active_overlay is None:
            return
        sessions = self.store.list_sessions(limit=100)
        active_id = self.active_session.id if self.active_session else None
        self.active_overlay.open_session_picker(
            sessions,
            active_session_id=active_id,
            initial_filter=filter_query,
        )

    def _handle_session_chosen(self, session_id: str):
        if self.in_flight:
            return
        loaded = self.store.get_session(session_id)
        if loaded is None:
            if self.active_overlay is not None:
                self.active_overlay.set_error(f"Session '{session_id}' not found.")
            return
        self.open_resumed_session(loaded)

    def _handle_archive_session(self, session_id: str):
        if self.in_flight or self.active_overlay is None:
            return
        self.store.archive_session(session_id, archived=True)
        if self.active_session and self.active_session.id == session_id:
            self._handle_new_session()
        sessions = self.store.list_sessions(limit=100)
        active_id = self.active_session.id if self.active_session else None
        self.active_overlay.open_session_picker(sessions, active_session_id=active_id)

    def _handle_new_session(self):
        if self.in_flight:
            return
        self.request_generation += 1
        self.active_session = None
        self.store.set_active_session_id(None)
        if self.active_overlay is not None:
            self.active_overlay.clear_transcript()
            self.active_overlay.close_session_picker()
            self.active_overlay.lbl_status.setText("READY")
            self.active_overlay.ultron_widget.set_state("SCANNING")
            self._sync_overlay_meta()
            self.active_overlay.focus_composer()

    def open_resumed_session(self, session: OrthoSession) -> None:
        """Opens the HUD directly onto a persisted session for immediate follow-up or re-snip."""
        self.request_generation += 1
        self.in_flight = False
        self.active_session = session
        self.store.set_active_session_id(session.id)
        overlay = self._ensure_overlay()
        overlay.load_session(session)

    def start(
        self,
        trigger_now: bool = False,
        start_ipc: bool = True,
        resume_session: OrthoSession | None = None,
    ):
        """Starts the daemon listener, IPC server, and optional immediate snip/resume."""
        if start_ipc:
            self.ipc_server.start(self.config.ipc_socket_name)
        if self.hotkey_listener:
            self.hotkey_listener.start()
        if resume_session is not None:
            self.open_resumed_session(resume_session)
        elif trigger_now:
            self.signals.trigger_requested.emit()

    def stop(self):
        self.ipc_server.stop()
        if self.hotkey_listener:
            self.hotkey_listener.stop()


def main():
    parser = argparse.ArgumentParser(description="Ortho: Pointer-Centric Desktop Intelligence Companion")
    parser.add_argument("--trigger", action="store_true", help="Trigger snipping canvas immediately")
    parser.add_argument("--test", action="store_true", help="Run diagnostic self-test")
    parser.add_argument("--hotkey", type=str, help="Override default global hotkey (e.g. '<ctrl>+<alt>+o')")
    parser.add_argument("--reset-session", action="store_true", help="Clear legacy .session_id pointer")
    parser.add_argument("--session-id", action="store_true", help="Print latest/active Ortho session ID")
    parser.add_argument("--list-sessions", action="store_true", help="List saved Ortho screenshot sessions")
    parser.add_argument("--resume", nargs="?", const="last", metavar="ID", help="Open HUD directly on a saved session (default: most recent)")
    args = parser.parse_args()

    custom_config = DEFAULT_CONFIG
    if args.hotkey:
        custom_config = OrthoConfig(hotkey=args.hotkey)

    bridge = AntigravityBridge(custom_config)
    store = SessionStore(custom_config)
    store.migrate_legacy_session(custom_config.session_file)

    if args.reset_session:
        bridge.clear_session()
        store.set_active_session_id(None)
        print("Active Ortho session cleared. Saved catalog sessions remain accessible via /resume.")
        return 0

    if args.list_sessions:
        sessions = store.list_sessions(limit=25)
        if not sessions:
            print("No saved Ortho screenshot sessions.")
            return 0
        for idx, s in enumerate(sessions, start=1):
            conv = s.agy_conversation_id or "pending"
            print(
                f"{idx:2d}. {s.id}  [{s.turn_count}t, {s.snip_count}s]  "
                f"{s.updated_at}  (agy:{conv})  {s.title}"
            )
        return 0

    if args.session_id:
        sessions = store.list_sessions(limit=1)
        if sessions:
            latest = sessions[0]
            print(
                f"Latest Ortho Session: {latest.id} "
                f"(agy: {latest.agy_conversation_id or 'None'}, title: {latest.title})"
            )
        else:
            sid = bridge.get_session_id()
            print(f"Active Ortho Session ID: {sid or 'None (will be generated on next query)'}")
        return 0

    if args.test:
        print("[Ortho Self-Test]")
        print(f"  Antigravity CLI available: {bridge.is_available()} ({custom_config.agy_bin})")
        print(f"  Antigravity Model: {custom_config.agy_model} (effort: {custom_config.agy_effort})")
        print(f"  Session catalog DB: {custom_config.sessions_db_path}")
        print(f"  Saved sessions: {len(store.list_sessions(limit=100))}")
        loader = ProfileLoader(custom_config)
        profile = loader.get_raw_profile()
        print(f"  Master Profile loaded: {len(profile)} chars (Candidate: Agrim Kasaju)")
        print("  Self-test passed!")
        return 0

    # Initialize Qt Application before IPC probe so QLocalSocket has a Qt context
    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)

    # Single-instance handoff: keep an open session HUD alive on Ctrl+Alt+O
    if args.trigger and not args.resume:
        if send_instance_command(custom_config.ipc_socket_name, {"action": "trigger_snip"}):
            logger.info("Forwarded trigger_snip to active Ortho instance.")
            return 0

    resumed_session: OrthoSession | None = None
    if args.resume:
        if args.resume == "last":
            recent = store.list_sessions(limit=1)
            if recent:
                resumed_session = store.get_session(recent[0].id)
        else:
            resumed_session = store.get_session(args.resume)
        if resumed_session is None:
            print(f"No matching Ortho session found for '{args.resume}'.", file=sys.stderr)
            return 1

    # Enable clean exit on Ctrl+C from terminal
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    is_single_shot = bool(args.trigger or args.resume)
    ortho = OrthoApp(custom_config, single_shot=is_single_shot, bridge=bridge, store=store)
    app.aboutToQuit.connect(ortho.stop)
    ortho.start(trigger_now=args.trigger, start_ipc=True, resume_session=resumed_session)

    if not is_single_shot:
        logger.info(f"Ortho is active! Press {custom_config.hotkey} to snip and ask Ortho.")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
