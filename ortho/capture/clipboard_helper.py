"""Clipboard integration for Ortho: Copies PNG images and text to system clipboard."""

from __future__ import annotations
import io
import logging
from pathlib import Path
import shutil
import subprocess

from PIL import Image

logger = logging.getLogger("ortho.capture.clipboard_helper")


class ClipboardHelper:
    @staticmethod
    def copy_image(image: Image.Image | Path) -> bool:
        """Copies an image to the Linux system clipboard using Qt or system tools."""
        # Get raw PNG bytes
        if isinstance(image, Path):
            png_bytes = image.read_bytes()
        else:
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            png_bytes = buf.getvalue()

        # Try Wayland native wl-copy
        if shutil.which("wl-copy"):
            try:
                proc = subprocess.run(
                    ["wl-copy", "-t", "image/png"],
                    input=png_bytes,
                    check=True,
                    timeout=3,
                )
                if proc.returncode == 0:
                    logger.info("Image copied to clipboard via wl-copy.")
                    return True
            except Exception as e:
                logger.debug(f"wl-copy failed: {e}")

        # Try X11 xclip
        if shutil.which("xclip"):
            try:
                proc = subprocess.run(
                    ["xclip", "-selection", "clipboard", "-t", "image/png"],
                    input=png_bytes,
                    check=True,
                    timeout=3,
                )
                if proc.returncode == 0:
                    logger.info("Image copied to clipboard via xclip.")
                    return True
            except Exception as e:
                logger.debug(f"xclip failed: {e}")

        # Try PyQt6 GUI clipboard
        try:
            from PyQt6.QtGui import QGuiApplication, QImage
            app = QGuiApplication.instance()
            if app:
                qimg = QImage()
                qimg.loadFromData(png_bytes, "PNG")
                app.clipboard().setImage(qimg)
                logger.info("Image copied to clipboard via PyQt6 QClipboard.")
                return True
        except Exception as e:
            logger.debug(f"QClipboard image copy failed: {e}")

        logger.warning("Could not copy image to clipboard (no tool succeeded).")
        return False

    @staticmethod
    def copy_text(text: str) -> bool:
        """Copies string to system clipboard."""
        if shutil.which("wl-copy"):
            try:
                subprocess.run(["wl-copy"], input=text.encode("utf-8"), check=True, timeout=3)
                logger.info("Text copied to clipboard via wl-copy.")
                return True
            except Exception:
                pass

        if shutil.which("xclip"):
            try:
                subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode("utf-8"), check=True, timeout=3)
                logger.info("Text copied to clipboard via xclip.")
                return True
            except Exception:
                pass

        try:
            from PyQt6.QtGui import QGuiApplication
            app = QGuiApplication.instance()
            if app:
                app.clipboard().setText(text)
                logger.info("Text copied to clipboard via PyQt6 QClipboard.")
                return True
        except Exception as e:
            logger.debug(f"QClipboard text copy failed: {e}")

        return False
