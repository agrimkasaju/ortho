# ORTHO: Execution Ledger

## 2026-11-17
- Initialized standalone Git repository in `/home/grim/Downloads/ortho/`.
- Verified Python 3.11 virtual environment in `/home/grim/Downloads/Anubis/.venv/`.
- Installed missing dependencies via `uv pip install`: `pynput`, `pyopengl`, `evdev`, `python-xlib`.
- Initialized durable task artifacts in `/home/grim/Downloads/ortho/.task/`: `PLAN.md`, `STATE.md`, `FINDINGS.md`, `LEDGER.md`.
- Completed Milestone 1: Task Bootstrap & Antigravity Bridge Foundation.
- Completed Milestone 2: Keyboard Shortcut & Interactive Snipping Canvas.
- Completed Milestone 3: 3D Ultron OpenGL Neural Visualizer & HUD.
- Completed Milestone 4: Context Engine & Storytelling Guardrails.
- Completed Milestone 5: Orion Actions Integration & End-to-End Delivery.
- Investigated user feedback:
  - Fixed black screen caused by `cosmic-screenshot` filename parsing.
  - Fixed 90s timeout by configuring `--effort low` and removing `--mode plan`.
  - Investigated multi-monitor targeting: on Wayland, `QCursor.pos()` returns `(0, 0)` for background processes, locking focus to HDMI `DP-7`.
  - Upgraded Ortho to span dedicated fullscreen snipping canvases across **all connected monitors** simultaneously (`eDP-1` laptop screen + `DP-7` HDMI monitor).
  - Users can now click and drag on whichever screen they are working on with zero monitor mismatch.
  - Committed in git commit `fe9769d`.
