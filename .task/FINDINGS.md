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
- **Wayland Global Pointer Isolation:**
  - Under Wayland, unfocused background processes cannot query global cursor coordinates via `QCursor.pos()` (it defaults to `(0, 0)` on the primary display).
  - Attempting to single-target a screen based on `QCursor.pos()` caused Ortho to default to the HDMI monitor (`DP-7`).
  - **Resolution:** Ortho spawns a dedicated fullscreen `SnippingCanvas` across **every connected monitor** (`eDP-1` and `DP-7`) simultaneously. Both monitors freeze and dim at the exact same moment. The user can click and drag on whichever monitor they are currently looking at.
- **Pre-Execution Prompting UX:**
  - Added an auto-focused `QLineEdit` prompt bar directly inside the floating `ActionBar` attached to the snip box.
  - Users can drag a box and immediately type a prompt and press `Enter`.
- **Translucent Glassmorphism:**
  - Adjusted `#hudCard` background alpha to `0.68` (`rgba(10, 16, 26, 0.68)`) and text response area `#responseEdit` alpha to `0.48` (`rgba(6, 10, 18, 0.48)`).
  - Matches the ethereal, floating aesthetic of the 3D Ultron particle lattice while maintaining high text contrast and legibility.
- **Antigravity CLI Latency:**
  - Removing `--mode plan` and configuring `--effort low` reduced inference duration from a 90s+ timeout down to **12.07s** for full multimodal vision.

## 3. Offscreen Qt & Single-Instance IPC Findings (2026-11-27)
- **`UltronGLWidget` Offscreen Guard:** `QOpenGLWidget` aborts under `QT_QPA_PLATFORM=offscreen` when `initializeGL()` invokes PyOpenGL without a valid GL context; guarding `initializeGL()` / `paintGL()` and stopping the 60 FPS timer when `offscreen` or context is invalid avoids test crashes.
- **Timer Lifetime Safety:** `QTimer.singleShot(0, lambda: ...)` inside `OverlayWindow` can outlive a closed window across sequential Qt event loops and raise `RuntimeError: wrapped C/C++ object ... has been deleted` (triggering Qt `abort()`). Binding a parented single-shot `QTimer(self)` cleanly cancels pending scroll callbacks on close.
- **`QLocalSocket` Thread Affinity:** Creating `QLocalSocket` inside a raw Python `threading.Thread` after Qt GUI initialization aborts Qt's event dispatcher; cross-process `QLocalSocket` clients (`ortho --trigger`) run on the client's main thread and communicate cleanly with `SingleInstanceServer`.

## 4. Antigravity Model Selection Fix (2026-12-01)
- **Root Cause:** `AntigravityBridge.query()` previously omitted `--model` (`printmode.go: model=""`). After `gemini-3.8-flash` was removed from `agy models`, `agy` resolved `gemini-4-carbon-high`, causing long multi-minute loops instead of quick responses.
- **Resolution:** Configured `agy_model = "gemini-4-hydrogen-medium"` (`ORTHO_AGY_MODEL`) and `agy_effort = "medium"` (`ORTHO_AGY_EFFORT`) in `OrthoConfig`, and passed `--model` explicitly in `AntigravityBridge.query()`. Verified `agy -p ... --model gemini-4-hydrogen-medium --effort medium --output-format json` succeeds in `1.69s`.
