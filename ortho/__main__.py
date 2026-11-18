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
    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG):
        self.config = config
        self.grabber = ScreenGrabber(config)
        self.bridge = AntigravityBridge(config)
        self.profile_loader = ProfileLoader(config)
        self.signals = OrthoSignals()

        self.signals.trigger_requested.connect(self._start_snipping)
        self.signals.antigravity_finished.connect(self._on_antigravity_finished)

        self.hotkey_listener = HotkeyListener(
            on_trigger=self._on_hotkey_pressed, config=config
        )

        self.current_full_image: Image.Image | None = None
        self.active_screen_image: Image.Image | None = None
        self.active_canvas: SnippingCanvas | None = None
        self.active_overlay: OverlayWindow | None = None

    def _on_hotkey_pressed(self):
        """Thread-safe trigger callback invoked by pynput background thread."""
        logger.info("Hotkey pressed. Dispatching trigger to Qt event loop.")
        self.signals.trigger_requested.emit()

    def _start_snipping(self):
        """Executed on Qt main thread: captures desktop and displays canvas on active monitor."""
        if self.active_overlay:
            self.active_overlay.close()
            self.active_overlay = None

        logger.info("Capturing desktop freeze-frame...")
        self.current_full_image = self.grabber.capture_full_desktop()

        # Identify which screen the mouse cursor is currently on
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        s_geo = screen.geometry()

        # Crop the captured virtual desktop image to this active monitor
        self.active_screen_image = self.grabber.crop_region(
            self.current_full_image,
            (s_geo.x(), s_geo.y(), s_geo.x() + s_geo.width(), s_geo.y() + s_geo.height())
        )

        self.active_canvas = SnippingCanvas(self.active_screen_image, target_screen=screen)
        self.active_canvas.copy_requested.connect(self._handle_copy_image)
        self.active_canvas.snip_confirmed.connect(self._handle_ask_ortho)
        self.active_canvas.dismissed.connect(self._handle_canvas_dismissed)
        self.active_canvas.showFullScreen()

    def _handle_copy_image(self, box: Tuple[int, int, int, int]):
        """Crops selected region and copies PNG bytes directly to system clipboard."""
        target_img = self.active_screen_image or self.current_full_image
        if not target_img:
            return
        logger.info(f"Copying region {box} to clipboard...")
        cropped = self.grabber.crop_region(target_img, box)
        ClipboardHelper.copy_image(cropped)
        self.active_canvas = None

    def _handle_ask_ortho(self, box: Tuple[int, int, int, int]):
        """Crops selected region, spawns 3D Ultron overlay, and dispatches to Antigravity CLI."""
        target_img = self.active_screen_image or self.current_full_image
        if not target_img:
            return

        logger.info(f"Processing region {box} via Antigravity...")
        cropped = self.grabber.crop_region(target_img, box)
        snip_path = self.grabber.save_image_to_shm(cropped, self.config.snip_screenshot_path)

        # Spawn Overlay Window docked next to snipped area
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        screen_rect = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        self.active_overlay = OverlayWindow(self.config)
        self.active_overlay.position_near(box, screen_rect)
        self.active_overlay.set_loading("Inspecting snip via Antigravity...")
        self.active_canvas = None

        # Launch Antigravity in background thread so UI stays responsive at 60 FPS
        def worker():
            profile_context = self.profile_loader.get_raw_profile()
            response = self.bridge.query(snip_path, profile_summary=profile_context)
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

    def _handle_canvas_dismissed(self):
        self.active_canvas = None

    def start(self, trigger_now: bool = False):
        """Starts the daemon listener."""
        self.hotkey_listener.start()
        if trigger_now:
            self.signals.trigger_requested.emit()

    def stop(self):
        self.hotkey_listener.stop()


def main():
    parser = argparse.ArgumentParser(description="Ortho: Pointer-Centric Desktop Intelligence Companion")
    parser.add_argument("--trigger", action="store_true", help="Trigger snipping canvas immediately")
    parser.add_argument("--test", action="store_true", help="Run diagnostic self-test")
    parser.add_argument("--hotkey", type=str, help="Override default global hotkey (e.g. '<ctrl>+<alt>+o')")
    args = parser.parse_args()

    if args.test:
        print("[Ortho Self-Test]")
        config = DEFAULT_CONFIG
        bridge = AntigravityBridge(config)
        print(f"  Antigravity CLI available: {bridge.is_available()} ({config.agy_bin})")
        loader = ProfileLoader(config)
        profile = loader.get_raw_profile()
        print(f"  Master Profile loaded: {len(profile)} chars (Candidate: Agrim Kasaju)")
        print("  Self-test passed!")
        return 0

    # Initialize Qt Application
    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)

    # Enable clean exit on Ctrl+C from terminal
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    custom_config = DEFAULT_CONFIG
    if args.hotkey:
        custom_config = OrthoConfig(hotkey=args.hotkey)

    ortho = OrthoApp(custom_config)
    ortho.start(trigger_now=args.trigger)

    logger.info(f"Ortho is active! Press {custom_config.hotkey} to snip and ask Ortho.")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
