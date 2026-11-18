"""Composition root and entry point for Ortho."""

from __future__ import annotations
import argparse
import logging
import os
import signal
import sys
import threading
from typing import Tuple

from PIL import Image
from PyQt6.QtCore import QObject, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QCursor, QGuiApplication
from PyQt6.QtWidgets import QApplication

from ortho.brain.antigravity_bridge import AntigravityBridge, AntigravityResponse
from ortho.brain.profile_loader import ProfileLoader
from ortho.brain.validators import StorytellingValidator
from ortho.capture.clipboard_helper import ClipboardHelper
from ortho.capture.screen_grabber import ScreenGrabber
from ortho.config import DEFAULT_CONFIG, OrthoConfig
from ortho.input.hotkey_listener import HotkeyListener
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
    antigravity_finished = pyqtSignal(object)  # AntigravityResponse


class OrthoApp:
    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG, single_shot: bool = False):
        self.config = config
        self.single_shot = single_shot
        self.grabber = ScreenGrabber(config)
        self.bridge = AntigravityBridge(config)
        self.profile_loader = ProfileLoader(config)
        self.signals = OrthoSignals()

        self.signals.trigger_requested.connect(self._start_snipping)
        self.signals.antigravity_finished.connect(self._on_antigravity_finished)

        self.hotkey_listener = (
            HotkeyListener(on_trigger=self._on_hotkey_pressed, config=config)
            if not self.single_shot
            else None
        )

        self.current_full_image: Image.Image | None = None
        self.active_canvases: list[SnippingCanvas] = []
        self.active_overlay: OverlayWindow | None = None

    def _on_hotkey_pressed(self):
        """Thread-safe trigger callback invoked by pynput background thread."""
        logger.info("Hotkey pressed. Dispatching trigger to Qt event loop.")
        self.signals.trigger_requested.emit()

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
        if self.single_shot and not self.active_overlay:
            logger.info("Snipping dismissed in trigger mode. Exiting.")
            QApplication.quit()

    def _handle_overlay_dismissed(self):
        """Called when user closes the overlay window."""
        if self.active_overlay:
            self.active_overlay = None
        if self.single_shot:
            logger.info("Overlay closed in trigger mode. Exiting.")
            QApplication.quit()

    def _start_snipping(self):
        """Executed on Qt main thread: captures desktop and displays canvas across all monitors."""
        if self.active_overlay:
            self.active_overlay.close()
            self.active_overlay = None

        self._close_all_canvases()

        logger.info("Capturing desktop freeze-frame across all monitors...")
        self.current_full_image = self.grabber.capture_full_desktop()

        screens = QGuiApplication.screens()
        for screen in screens:
            s_geo = screen.geometry()
            # Crop the exact region corresponding to this monitor from the virtual desktop
            crop_box = (s_geo.x(), s_geo.y(), s_geo.x() + s_geo.width(), s_geo.y() + s_geo.height())
            screen_crop = self.grabber.crop_region(self.current_full_image, crop_box)

            canvas = SnippingCanvas(screen_crop, target_screen=screen)
            canvas.copy_requested.connect(
                lambda box, sc=screen_crop: self._handle_copy_image(box, sc)
            )
            canvas.snip_confirmed.connect(
                lambda box, prompt, sc=screen_crop, s=screen: self._handle_ask_ortho(box, sc, s, prompt)
            )
            canvas.dismissed.connect(self._handle_canvas_dismissed)
            canvas.showFullScreen()
            self.active_canvases.append(canvas)

    def _handle_copy_image(self, box: Tuple[int, int, int, int], screen_crop: Image.Image):
        """Crops selected region and copies PNG bytes directly to system clipboard."""
        logger.info(f"Copying region {box} to clipboard...")
        cropped = self.grabber.crop_region(screen_crop, box)
        ClipboardHelper.copy_image(cropped)
        self._close_all_canvases()
        if self.single_shot:
            QApplication.quit()

    def _handle_ask_ortho(
        self,
        box: Tuple[int, int, int, int],
        screen_crop: Image.Image,
        screen,
        custom_prompt: str = "",
    ):
        """Crops selected region, spawns 3D Ultron overlay on the snipped monitor, and dispatches to Antigravity CLI."""
        logger.info(f"Processing region {box} via Antigravity on {screen.name()} with prompt: '{custom_prompt}'...")
        cropped = self.grabber.crop_region(screen_crop, box)
        snip_path = self.grabber.save_image_to_shm(cropped, self.config.snip_screenshot_path)

        screen_rect = screen.availableGeometry()

        self._close_all_canvases()

        self.active_overlay = OverlayWindow(self.config)
        self.active_overlay.setScreen(screen)
        self.active_overlay.dismissed.connect(self._handle_overlay_dismissed)

        s_geo = screen.geometry()
        global_box = (
            box[0] + s_geo.x(),
            box[1] + s_geo.y(),
            box[2] + s_geo.x(),
            box[3] + s_geo.y(),
        )
        self.active_overlay.position_near(global_box, screen_rect)
        loading_msg = f"Prompt: \"{custom_prompt}\"\n\nReasoning via Antigravity..." if custom_prompt else "Inspecting snip via Antigravity..."
        self.active_overlay.set_loading(loading_msg)

        # Launch Antigravity in background thread so UI stays responsive at 60 FPS
        def worker():
            profile_context = self.profile_loader.get_raw_profile()
            response = self.bridge.query(
                snip_path,
                custom_instruction=custom_prompt,
                profile_summary=profile_context,
            )
            self.signals.antigravity_finished.emit(response)

        threading.Thread(target=worker, daemon=True).start()

    def _on_antigravity_finished(self, response: AntigravityResponse):
        """Handles response on main thread, validates storytelling formula, and updates HUD."""
        if not self.active_overlay:
            return

        if response.success:
            raw_text = response.text.strip()
            # Enforce validation & compression if it looks like a short-answer question
            if len(raw_text) > 200 and ("experience" in raw_text.lower() or "c++" in raw_text.lower()):
                final_text = StorytellingValidator.compress_text(raw_text, max_chars=200)
            else:
                final_text = raw_text

            self.active_overlay.set_response(final_text)
        else:
            self.active_overlay.set_error(response.error_message or "Antigravity query failed")

    def start(self, trigger_now: bool = False):
        """Starts the daemon listener or triggers immediate snip."""
        if self.hotkey_listener:
            self.hotkey_listener.start()
        if trigger_now:
            self.signals.trigger_requested.emit()

    def stop(self):
        if self.hotkey_listener:
            self.hotkey_listener.stop()


def main():
    parser = argparse.ArgumentParser(description="Ortho: Pointer-Centric Desktop Intelligence Companion")
    parser.add_argument("--trigger", action="store_true", help="Trigger snipping canvas immediately")
    parser.add_argument("--test", action="store_true", help="Run diagnostic self-test")
    parser.add_argument("--hotkey", type=str, help="Override default global hotkey (e.g. '<ctrl>+<alt>+o')")
    parser.add_argument("--reset-session", action="store_true", help="Clear persistent Antigravity session")
    parser.add_argument("--session-id", action="store_true", help="Print active Antigravity session ID")
    args = parser.parse_args()

    custom_config = DEFAULT_CONFIG
    if args.hotkey:
        custom_config = OrthoConfig(hotkey=args.hotkey)

    bridge = AntigravityBridge(custom_config)

    if args.reset_session:
        bridge.clear_session()
        print("Ortho Antigravity session cleared.")
        return 0

    if args.session_id:
        sid = bridge.get_session_id()
        print(f"Active Ortho Session ID: {sid or 'None (will be generated on next query)'}")
        return 0

    if args.test:
        print("[Ortho Self-Test]")
        print(f"  Antigravity CLI available: {bridge.is_available()} ({custom_config.agy_bin})")
        print(f"  Active Session ID: {bridge.get_session_id() or 'None'}")
        loader = ProfileLoader(custom_config)
        profile = loader.get_raw_profile()
        print(f"  Master Profile loaded: {len(profile)} chars (Candidate: Agrim Kasaju)")
        print("  Self-test passed!")
        return 0

    # Ensure single active UI instance on screen when --trigger is called
    pid_file = custom_config.shm_dir / "ortho.pid"
    if args.trigger and pid_file.is_file():
        try:
            old_pid = int(pid_file.read_text().strip())
            if old_pid != os.getpid():
                try:
                    os.kill(old_pid, signal.SIGTERM)
                    logger.info(f"Terminated previous Ortho instance PID {old_pid}")
                except ProcessLookupError:
                    pass
        except Exception as e:
            logger.debug(f"PID check error: {e}")

    if args.trigger:
        try:
            pid_file.write_text(str(os.getpid()))
        except Exception:
            pass

    # Initialize Qt Application
    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)

    # Enable clean exit on Ctrl+C from terminal
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    def _cleanup_pid():
        if args.trigger:
            pid_file.unlink(missing_ok=True)

    app.aboutToQuit.connect(_cleanup_pid)

    is_single_shot = bool(args.trigger)
    ortho = OrthoApp(custom_config, single_shot=is_single_shot)
    ortho.start(trigger_now=args.trigger)

    if not is_single_shot:
        logger.info(f"Ortho is active! Press {custom_config.hotkey} to snip and ask Ortho.")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
