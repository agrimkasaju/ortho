# ORTHO: Empirical Findings & Discoveries

## 1. Environment & Package Verification
- Virtualenv in `/home/grim/Downloads/Anubis/.venv/` manages dependencies with `uv`.
- `PyQt6` was pre-installed with full `QtOpenGLWidgets` support.
- Added `pynput`, `pyopengl`, `evdev`, and `python-xlib` via `uv pip install`.
- `agy` CLI binary is available on PATH (`/home/grim/.local/bin/agy`) and executes non-interactively via:
  ```bash
  agy -p "<prompt>" --output-format json --dangerously-skip-permissions --effort low
  ```

## 2. Windowing & Snipping Semantics on COSMIC Wayland
- **Compositor Shortcuts:** Pop!_OS COSMIC uses Rusty Object Notation (`.ron`) config files in `~/.config/cosmic/com.system76.CosmicSettings.Shortcuts/v1/custom` instead of GNOME `gsettings`. Adding `Ctrl+Alt+O` triggers `/home/grim/Downloads/ortho/bin/ortho-trigger` globally across all native Wayland windows.
- **Screen Capture Fallback Bug & Resolution:**
  - `mss` on Wayland captures the empty/black XWayland root surface.
  - `cosmic-screenshot --save-dir /dev/shm` outputs a dynamic timestamped filename printed to `stdout` (e.g. `/dev/shm/Screenshot_...png`).
  - Parsing `res.stdout.strip()` directly captures the real, multi-monitor desktop image across all windows in **0.65s** with full color and dynamic range.
- **Multi-Monitor Geometry Matching:**
  - The multi-monitor desktop (`3627x1080` spanning `DP-7` and `eDP-1`) is cropped to the geometry of the active monitor where the mouse cursor is located (`QGuiApplication.screenAt(QCursor.pos())`).
  - The `SnippingCanvas` opens 1:1 pixel-perfect on that monitor.
- **Antigravity CLI Latency:**
  - Removing `--mode plan` and configuring `--effort low` reduced inference duration from a 90s+ timeout down to **12.07s** for full multimodal vision.
