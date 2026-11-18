# ORTHO: Canonical Implementation Plan

## 1. Project Goal
Develop **Ortho**, an autonomous desktop companion and interactive visual intelligence system for Linux (Pop!_OS / COSMIC / X11 / Wayland) that:
1. Triggers via global keyboard shortcut (`Ctrl+Alt+O` or CLI hook `ortho --trigger`).
2. Provides an interactive Linux/Windows-style snipping canvas with 8 resize handles, window auto-snip, and `[Copy Screenshot]`.
3. Materializes an Animal Logic Ultron-inspired 3D neural particle lattice (PyQt6 + OpenGL, GLSL 330, Simplex curl-noise advection, dynamic synaptic lines).
4. Routes reasoning multimodally through **Antigravity CLI (`agy`)**, preserving developer API limits, reading in-memory `/dev/shm` image buffers, and leveraging installed skills (`engineering-storytelling-resume-construction`, `coding-best-practices`) and `MASTER_PROFILE`.
5. Connects to Orion's local actions (`actions/code_helper.py`, `actions/desktop.py`) with a glassmorphic HUD for 1-click text copying and inline code actions.

---

## 2. Milestones & Checklist

### Milestone 1: Task Bootstrap & Antigravity Bridge Foundation
- [ ] Initialize durable task state: `PLAN.md`, `STATE.md`, `FINDINGS.md`, `LEDGER.md`.
- [ ] Implement `ortho/config.py` (dataclasses, defaults, paths).
- [ ] Implement `ortho/brain/antigravity_bridge.py` (`agy -p` subprocess wrapper, JSON response parser, error handling).
- [ ] Implement `tests/test_antigravity_bridge.py` and verify passing test suite.

### Milestone 2: Keyboard Shortcut & Interactive Snipping Canvas
- [ ] Implement `ortho/input/hotkey_listener.py` (`pynput.keyboard` global shortcut daemon + CLI `--trigger`).
- [ ] Implement `ortho/capture/screen_grabber.py` (in-memory multi-monitor grab via `grim` / `mss` to `/dev/shm`).
- [ ] Implement `ortho/ui/snipping_canvas.py` and `ortho/ui/selection_box.py` (tinted background, cut-out rect, 8 resize handles, window bounds auto-snap).
- [ ] Implement `ortho/ui/action_bar.py` and `ortho/capture/clipboard_helper.py` (`[Copy Screenshot]` writes PNG bytes to system clipboard).
- [ ] Implement `tests/test_snipping_geometry.py` and verify passing.

### Milestone 3: 3D Ultron OpenGL Neural Visualizer & HUD
- [ ] Implement `ortho/ui/shaders/lattice.vert`, `lattice.frag`, and `synapse.frag` (GLSL 330, curl-noise advection, distance-decayed filaments).
- [ ] Implement `ortho/ui/ultron_gl_widget.py` (QOpenGLWidget, VBO/VAO management, state uniforms: `SCANNING`, `THINKING`, `ANSWERING`).
- [ ] Implement `ortho/ui/overlay_window.py` (glassmorphic HUD card, response presentation, `[Copy Text]`, `[Paste at Cursor]`, `Esc` auto-dismiss).
- [ ] Implement tests / validation scripts for visualizer states.

### Milestone 4: Context Engine & Storytelling Integration
- [ ] Implement `ortho/brain/profile_loader.py` (links `MASTER_PROFILE` from `ai_job_search`).
- [ ] Implement `ortho/brain/validators.py` (hard character-bound compression check, forbidden parenthetical function syntax check).
- [ ] Implement `tests/test_validators.py` verifying character limits ($\le 200$ chars) and storytelling formula compliance.

### Milestone 5: Orion Actions Integration & End-to-End Delivery
- [ ] Implement `ortho/brain/orion_bridge.py` (adapter for `Anubis/actions/code_helper.py` and desktop utilities).
- [ ] Wire composition root `ortho/__main__.py` with graceful signal handling (`SIGINT`, `SIGTERM`) and CLI argument parser.
- [ ] Create `pyproject.toml` and clean `README.md`.
- [ ] Run full end-to-end integration test verifying hotkey/CLI invocation, screenshot crop, clipboard copy, and Antigravity response.
- [ ] Update `STATE.md`, `LEDGER.md`, and complete goal.
