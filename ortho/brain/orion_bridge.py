"""Bridge connecting Ortho to Orion/Anubis local actions (code_helper, desktop automation)."""

from __future__ import annotations
import logging
from pathlib import Path
import shutil
import subprocess
import sys

from ortho.config import DEFAULT_CONFIG, OrthoConfig

logger = logging.getLogger("ortho.brain.orion_bridge")


class OrionBridge:
    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG):
        self.config = config
        self._inject_anubis_path()

    def _inject_anubis_path(self):
        """Adds Anubis directory to sys.path so actions can be imported."""
        anubis_str = str(self.config.anubis_dir)
        if anubis_str not in sys.path and self.config.anubis_dir.exists():
            sys.path.insert(0, anubis_str)

    def type_at_cursor(self, text: str) -> bool:
        """Types text at current active cursor location using xdotool or ydotool."""
        if shutil.which("xdotool"):
            try:
                subprocess.run(["xdotool", "type", "--delay", "5", text], check=True, timeout=5)
                logger.info("Typed text at cursor via xdotool.")
                return True
            except Exception as e:
                logger.debug(f"xdotool type failed: {e}")

        if shutil.which("ydotool"):
            try:
                subprocess.run(["ydotool", "type", text], check=True, timeout=5)
                logger.info("Typed text at cursor via ydotool.")
                return True
            except Exception as e:
                logger.debug(f"ydotool type failed: {e}")

        return False

    def execute_code_helper(self, action: str, code: str, language: str = "python") -> str:
        """Invokes code_helper from Anubis actions."""
        try:
            from actions import code_helper
            params = {
                "action": action,
                "code": code,
                "language": language,
            }
            if hasattr(code_helper, "code_helper"):
                return code_helper.code_helper(params)
        except Exception as e:
            logger.warning(f"Could not invoke Anubis code_helper: {e}")
        return "Anubis code_helper not available."
