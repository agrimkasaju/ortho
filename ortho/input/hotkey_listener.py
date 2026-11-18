"""Global hotkey listener daemon using pynput."""

from __future__ import annotations
import logging
import threading
from typing import Callable

from pynput import keyboard

from ortho.config import DEFAULT_CONFIG, OrthoConfig

logger = logging.getLogger("ortho.input.hotkey_listener")


class HotkeyListener:
    def __init__(self, on_trigger: Callable[[], None], config: OrthoConfig = DEFAULT_CONFIG):
        self.on_trigger = on_trigger
        self.config = config
        self._listener: keyboard.GlobalHotKeys | None = None
        self._is_running = False

    def start(self):
        """Starts the global hotkey listener in a background daemon thread."""
        if self._is_running:
            return

        hotkey_str = self.config.hotkey
        logger.info(f"Registering global shortcut: {hotkey_str}")

        hotkey_map = {
            hotkey_str: self._handle_trigger
        }

        try:
            self._listener = keyboard.GlobalHotKeys(hotkey_map)
            self._listener.daemon = True
            self._listener.start()
            self._is_running = True
            logger.info("Hotkey listener active.")
        except Exception as e:
            logger.error(f"Failed to start global hotkey listener: {e}")

    def _handle_trigger(self):
        logger.info(f"Global hotkey triggered ({self.config.hotkey})!")
        try:
            self.on_trigger()
        except Exception as e:
            logger.exception(f"Error executing hotkey callback: {e}")

    def stop(self):
        """Stops the hotkey listener."""
        if self._listener and self._is_running:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._is_running = False
            logger.info("Hotkey listener stopped.")
