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
- Refinements applied:
  - Fixed black screen on Wayland via `cosmic-screenshot` stdout parsing.
  - Reduced latency to 12.07s via `--effort low`.
  - Upgraded to simultaneous multi-monitor canvas spanning across all connected screens (`eDP-1` laptop display + `DP-7` HDMI display).
  - Integrated inline custom prompt bar directly inside the floating action bar.
  - Styled response text container and HUD card with elevated translucency (alpha ~0.48 - 0.68) to harmoniously match the floating 3D Ultron particle lattice while preserving text legibility.
  - Committed in git commits `de66c37` and `d4d114c`.
- Completed Milestone 6: Single-Session Query Persistence & Process Lifecycle.
  - Bound all Ortho queries to a single persistent conversation session via `--conversation <id>` stored in `.session_id`.
  - Added single-shot process teardown and `/dev/shm/ortho.pid` lock management for `--trigger` mode.
  - Added `--reset-session` and `--session-id` CLI utilities.
  - 20/20 unit tests passing.

## 2026-11-27
- Planned and executed Milestone 7 (Interactive Screenshot Session HUD, Re-Snip & Codex-Style `/resume`):
  - Saved full implementation plan and rendered diagrams under `.claudedocs/plan/20261127/`.
  - Added `ortho/brain/session_store.py` (SQLite WAL catalog `sessions.db` + persistent snip PNG assets + legacy `.session_id` one-time migration).
  - Extended `ortho/brain/antigravity_bridge.py` for optional-image text follow-ups and explicit `session_id` routing.
  - Added `ortho/ipc/single_instance.py` (`QLocalServer` / `QLocalSocket`) replacing `SIGTERM` process-killing on `--trigger` so `Ctrl+Alt+O` preserves an active HUD session.
  - Built `ortho/ui/session_picker.py` (Codex-style filterable `/resume` picker) and upgraded `ortho/ui/overlay_window.py` with multi-turn transcript, bottom composer (`/resume`, `/new`, `/snip`, `/help`), and **Screenshot Again** button.
  - Guarded `UltronGLWidget` against missing/offscreen GL contexts and bound `OverlayWindow` scroll timer to widget lifetime.
  - Updated `ortho/__main__.py` (`OrthoApp` lifecycle, `--list-sessions`, `--resume`), `README.md`, and `.task/` records.
  - Verified 37/37 tests passing under `QT_QPA_PLATFORM=offscreen` plus CLI smoke checks (`--test`, `--list-sessions`, `--session-id`).

## 2026-12-01
- Investigated `agy` failure/hang (`cli-20261201_233811.log` showed `model=""` resolving `gemini-4-carbon-high` after `gemini-3.8-flash` deprecation).
- Added explicit `agy_model = "gemini-4-hydrogen-medium"` (`ORTHO_AGY_MODEL`) and updated `agy_effort = "medium"` (`ORTHO_AGY_EFFORT`) in `ortho/config.py`, wired `--model` into `AntigravityBridge.query()`, updated `--test` output in `ortho/__main__.py`, and updated `tests/test_antigravity_bridge.py`.
