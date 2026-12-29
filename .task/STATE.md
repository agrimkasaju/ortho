# ORTHO: Runtime State

## Active Milestone
**Goal Complete (Milestones 1–7 Verified)**
- Milestone 7 (Interactive Screenshot Session HUD, Re-Snip & `/resume`) implemented and verified with 37/37 automated unit/offscreen tests passing.
- Remaining live-desktop check (deferred to user): interactive COSMIC Wayland keyboard focus verification on physical compositor.

## Completed Milestones
- **Milestone 1: Task Bootstrap & Antigravity Bridge Foundation** [DONE]
  - Initialized repository and task state (`PLAN.md`, `STATE.md`, `FINDINGS.md`, `LEDGER.md`).
  - Created `ortho/config.py` with dataclass configs and path resolution.
  - Implemented `ortho/brain/antigravity_bridge.py` interfacing with `agy -p`.
  - 4 unit tests passing in `tests/test_antigravity_bridge.py`.
- **Milestone 2: Keyboard Shortcut & Interactive Snipping Canvas** [DONE]
  - Built fast in-memory screen grabber (`ortho/capture/screen_grabber.py`).
  - Built clipboard image/text bridge (`ortho/capture/clipboard_helper.py`).
  - Built 8-handle selection box geometry (`ortho/ui/selection_box.py`).
  - Built action bar toolbar (`ortho/ui/action_bar.py`).
  - Built interactive snipping canvas (`ortho/ui/snipping_canvas.py`).
  - Built global hotkey listener (`ortho/input/hotkey_listener.py`).
  - 10 unit tests passing.
- **Milestone 3: 3D Ultron OpenGL Neural Visualizer & HUD** [DONE]
  - Implemented GLSL 330 shaders (`lattice.vert`, `lattice.frag`, `synapse.vert`, `synapse.frag`).
  - Implemented `UltronGLWidget` with 2,200 particle nodes and 1,400 synaptic lines.
  - Implemented `OverlayWindow` with glassmorphic styling, character counter, and copy buttons.
  - 12 unit tests passing.
- **Milestone 4: Context Engine & Storytelling Guardrails** [DONE]
  - Built `ProfileLoader` in `ortho/brain/profile_loader.py` dynamically loading Agrim Kasaju's verified profile.
  - Built `StorytellingValidator` in `ortho/brain/validators.py` enforcing character budgets, anti-cliché filters, parenthetical syntax prohibition, and deterministic compression.
  - 17 unit tests passing.
- **Milestone 5: Orion Actions Integration & End-to-End Delivery** [DONE]
  - Built `OrionBridge` connecting to Anubis actions (`ortho/brain/orion_bridge.py`).
  - Built composition root and CLI dispatcher (`ortho/__main__.py`).
  - Built `pyproject.toml` and documentation `README.md` adhering to `readme-standard`.
  - Staged and committed initial release into Git (`08c2447`).
  - 17/17 tests passing cleanly.
- **Milestone 6: Single-Session Query Persistence & Process Lifecycle** [DONE]
  - Persisted Antigravity conversation ID in `.session_id` using `--conversation <id>` in `AntigravityBridge`.
  - Consolidated all sequential Ctrl+Alt+O screenshot queries into a single continuous Antigravity session.
  - Implemented single-shot process teardown for `--trigger` to eliminate process accumulation in COSMIC/Wayland.
  - Added PID lockfile management in `/dev/shm/ortho.pid` and CLI flags `--reset-session` and `--session-id`.
  - 20/20 unit tests passing cleanly.
