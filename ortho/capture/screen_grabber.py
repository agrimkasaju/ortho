"""Fast in-memory screen grabber for Linux (COSMIC / Wayland / X11)."""

from __future__ import annotations
import io
import logging
import os
from pathlib import Path
import shutil
import subprocess
from typing import Tuple

import mss
from PIL import Image

from ortho.config import DEFAULT_CONFIG, OrthoConfig

logger = logging.getLogger("ortho.capture.screen_grabber")


class ScreenGrabber:
    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG):
        self.config = config

    def capture_full_desktop(self) -> Image.Image:
        """Captures the entire desktop across all monitors into a PIL Image."""
        # 1. Primary: Native COSMIC desktop screenshot tool (reads output file from stdout)
        if shutil.which("cosmic-screenshot"):
            try:
                res = subprocess.run(
                    ["cosmic-screenshot", "--interactive=false", "--notify=false", "--save-dir", str(self.config.shm_dir)],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                out_path = res.stdout.strip()
                if out_path and os.path.exists(out_path):
                    with Image.open(out_path) as img:
                        img_loaded = img.convert("RGB")
                    try:
                        os.unlink(out_path)
                    except Exception:
                        pass
                    return img_loaded
            except Exception as e:
                logger.warning(f"cosmic-screenshot capture failed: {e}. Falling back...")

        # 2. Native Wayland / wlroots capture via grim directly to stdout
        if shutil.which("grim"):
            try:
                res = subprocess.run(
                    ["grim", "-t", "png", "-"],
                    capture_output=True,
                    check=True,
                    timeout=5,
                )
                img = Image.open(io.BytesIO(res.stdout))
                return img.convert("RGB")
            except Exception as e:
                logger.warning(f"grim capture failed: {e}. Falling back...")

        # 3. Universal X11 / XWayland fallback using mss
        with mss.mss() as sct:
            # Monitor 0 encompasses all monitors in mss
            all_monitors = sct.monitors[0]
            shot = sct.grab(all_monitors)
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
            return img

    def crop_region(self, full_image: Image.Image, box: Tuple[int, int, int, int]) -> Image.Image:
        """Crops (x1, y1, x2, y2) from full_image with boundary clamping."""
        w, h = full_image.size
        x1, y1, x2, y2 = box

        # Normalize coordinates so x1 < x2 and y1 < y2
        left = max(0, min(x1, x2))
        top = max(0, min(y1, y2))
        right = min(w, max(x1, x2))
        bottom = min(h, max(y1, y2))

        # Enforce minimum size of at least 1x1
        if right <= left:
            right = min(w, left + 1)
        if bottom <= top:
            bottom = min(h, top + 1)

        return full_image.crop((left, top, right, bottom))

    def save_image_to_shm(self, image: Image.Image, target_path: Path) -> Path:
        """Saves a PIL Image to fast RAM shared memory buffer."""
        target_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(target_path, format="PNG", optimize=False)
        return target_path
