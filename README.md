# Ortho: Pointer-Centric Desktop Intelligence & Snipping Companion

Ortho is a low-latency Linux desktop companion and interactive visual intelligence system for Pop!_OS, COSMIC, X11, and Wayland environments. It combines an interactive snipping canvas, a real-time 3D holographic neural visualizer, and an Antigravity CLI bridge to analyze on-screen code and synthesize copy-pastable application answers grounded in verified candidate engineering profiles.

---

## About

When navigating technical job applications, developers often encounter tightly constrained text areas requiring concise, factual explanations of low-level systems, concurrency models, or security pipelines. Manually cross-referencing past project metrics, verifying character counts, and reformatting experiences under pressure is slow and error-prone.

Ortho resolves this by acting as an on-demand screen companion. Triggered via a global keyboard shortcut, it freezes the display in memory, allows the user to snip an application text box or code snippet with interactive resize handles, and immediately routes the visual context to the local Antigravity CLI agent runtime. Ortho automatically injects the candidate's verified master profile and enforces the Authentic Engineering Storytelling framework ([Action & Component] + [Mechanism] + [Defensible Impact]), producing copy-pastable answers that fit within strict character limits without consuming raw Gemini API developer quotas.

---

## Architecture

```
+-------------------------------------------------------------------------+
|                              Linux Desktop                              |
|  (Pop!_OS / COSMIC / X11 / Wayland)                                     |
+-------------------------------------------------------------------------+
       |
       | Global Hotkey (Ctrl+Alt+O) / CLI Trigger (--trigger)
       v
+-------------------------------------------------------------------------+
| Snipping Canvas (PyQt6 Translucent Window)                              |
| - In-memory multi-monitor grab (/dev/shm tmpfs buffer)                  |
| - 8 interactive corner and edge resize handles                          |
| - Whole-window auto-snapping on hover                                   |
| - Dimension tag HUD (e.g., 850 x 420 px)                                |
+-------------------------------------------------------------------------+
       |
       +-----------------------+-----------------------+
       | [Copy Screenshot]                             | [Ask Ortho]
       v                                               v
+-----------------------------+         +---------------------------------+
| System Clipboard            |         | 3D Ultron OpenGL Visualizer     |
| (wl-copy / xclip / QClip)   |         | (GLSL 330 Curl-Noise Lattice)   |
+-----------------------------+         +---------------------------------+
                                                       |
                                                       | In-Memory Image Buffer
                                                       v
                                        +---------------------------------+
                                        | Antigravity Bridge              |
                                        | (agy -p ... --output-format json|
                                        |  --dangerously-skip-permissions)|
                                        +---------------------------------+
                                                       |
                                        +--------------+--------------+
                                        |                             |
                                        v                             v
                                 +--------------+              +--------------+
                                 | MASTER_      |              | Storytelling |
                                 | PROFILE      |              | Validators   |
                                 +--------------+              +--------------+
                                        |                             |
                                        +--------------+--------------+
                                                       |
                                                       v
                                        +---------------------------------+
                                        | Glassmorphic Session HUD        |
                                        | - Multi-turn transcript         |
                                        | - Follow-up composer & /resume  |
                                        | - [Screenshot Again] re-snip    |
                                        | - 1-Click Copy & char counter   |
                                        +---------------------------------+
```

---

## Technical Specifications

### Interactive Snipping Engine
- Zero-Disk RAM Capture: Multi-monitor frame captures write directly to `/dev/shm` shared memory via `grim` (Wayland/COSMIC) or `mss` (X11), eliminating disk I/O latency.
- Handle Geometry: Eight interactive drag handles support real-time resizing and translating of the selection rectangle with boundary clamping.
- Instant Clipboard Export: Supports single-click copying of cropped image buffers directly to `wl-copy`, `xclip`, or `QClipboard`.

### 3D Neural Particle Visualizer
- Rendering Pipeline: Implemented in `PyQt6.QtOpenGLWidgets` running GLSL 330 core shaders.
- Point-Cloud Topology: 2,200 particle nodes partitioned into three concentric spherical shells:
  - Core Nucleus (25%): High-luminance white-cyan nodes undergoing micro-turbulent vibration.
  - Synaptic Cortex (55%): Electric cyan/azure nodes driven by procedural 3D Simplex curl-noise advection in the vertex shader.
  - Outer Corona (20%): Deep cobalt nodes with radial distance alpha falloff.
- Dynamic Synaptic Filaments: 1,400 proximal line segments evaluated with exponential distance-decayed alpha (`GL_LINES`).
- Additive Premultiplied Blending: Uses `glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)` to render glowing transparent holograms without black-box artifacts.

### Antigravity Runtime Integration
- Quota Isolation: Operates as a local bridge to the `agy` CLI binary (`agy -p ... --output-format json`), using Antigravity subscription and session credits rather than depleting personal API token allotments.
- Storytelling Guardrails: Enforces the core bullet formula, eliminates parenthetical function call syntax (e.g. forbidding `(pthread_mutex_lock())`), and validates every metric against `MASTER_PROFILE` in `ai_job_search`.
- Deterministic Compression: Bounded post-validation tightens text under character limits (such as `<= 200` characters for Workday or greenhouse forms) without omitting verified technical mechanisms.

### Interactive Screenshot Sessions & `/resume`
- **Multi-Turn Session HUD:** After any snip, type follow-up instructions directly in the HUD composer (`Enter` to send, `Shift+Enter` for newline) to continue the same Antigravity `--conversation` without taking a new screenshot.
- **In-Session Re-Snip:** Click **Screenshot Again** (or press `Ctrl+Alt+O` via single-instance IPC) to hide the HUD, capture another region into the active session, or press `Esc` to return to the session intact.
- **Codex-Style `/resume` Picker:** Type `/resume` (or `/resume <query>`) inside the HUD composer to browse, filter, archive (`Del`), and resume saved Ortho screenshot sessions stored in `~/.local/share/ortho/sessions.db` alongside persisted snip PNGs. Use `/new` to start a fresh session or `/help` for commands.

---

## Installation

Ensure Python 3.10+ and the Antigravity CLI (`agy`) are installed.

```bash
git clone https://github.com/agrimkasaju/ortho.git
cd ortho

# Using uv with the existing Anubis virtual environment or system Python:
uv pip install -e .
```

System dependencies for Linux clipboards and screenshots:
```bash
# Pop!_OS / Ubuntu / Debian:
sudo apt-get install -y grim wl-clipboard xclip xdotool
```

---

## Usage

### Run Daemon with Global Hotkey
```bash
python -m ortho
```
Press `Ctrl+Alt+O` from any application to freeze the screen and snip a region.

### Immediate Trigger via CLI
To integrate Ortho directly with Pop!_OS or GNOME Settings > Keyboard Shortcuts:
```bash
python -m ortho --trigger
```

### Diagnostic Self-Test & Session CLI
Verify that the Antigravity CLI binary and master profile are correctly discovered, or manage saved screenshot sessions from the terminal:
```bash
python -m ortho --test
python -m ortho --list-sessions
python -m ortho --resume          # Open HUD on most recent saved session
python -m ortho --resume <id>     # Open HUD on a specific session ID or prefix
```

---

## Repository Structure

```
ortho/
|-- ortho/
|   |-- __init__.py
|   |-- __main__.py              # Composition root, session lifecycle, and CLI
|   |-- config.py                # Configuration, XDG paths, and IPC socket setup
|   |-- brain/
|   |   |-- antigravity_bridge.py# Antigravity CLI IPC runner (snip + text turns)
|   |   |-- session_store.py     # SQLite WAL session catalog and snip PNG store
|   |   |-- profile_loader.py    # Master profile ingestion
|   |   |-- validators.py        # Storytelling formula and character validators
|   |   `-- orion_bridge.py      # Integration with Anubis actions
|   |-- capture/
|   |   |-- screen_grabber.py    # RAM-backed multi-monitor screenshot capture
|   |   `-- clipboard_helper.py  # Image and text system clipboard bridge
|   |-- input/
|   |   `-- hotkey_listener.py   # Global shortcut listener daemon
|   |-- ipc/
|   |   `-- single_instance.py   # QLocalServer/QLocalSocket trigger handoff
|   `-- ui/
|       |-- action_bar.py        # Floating selection toolbar
|       |-- overlay_window.py    # Glassmorphic session HUD, composer, and controls
|       |-- session_picker.py    # Codex-style filterable /resume session picker
|       |-- selection_box.py     # Resizable selection box geometry
|       |-- snipping_canvas.py   # Interactive fullscreen capture canvas
|       |-- ultron_gl_widget.py  # 3D OpenGL neural particle visualizer
|       `-- shaders/
|           |-- lattice.frag     # Radial Gaussian point-sprite shader
|           |-- lattice.vert     # 3D Simplex curl-noise particle vertex shader
|           |-- synapse.frag     # Exponential distance-faded filament fragment shader
|           `-- synapse.vert     # Synaptic filament line vertex shader
|-- tests/
|   |-- test_antigravity_bridge.py
|   |-- test_session_lifecycle.py
|   |-- test_session_picker.py
|   |-- test_session_store.py
|   |-- test_single_instance_ipc.py
|   |-- test_snipping_geometry.py
|   |-- test_ui_components.py
|   `-- test_validators.py
|-- pyproject.toml
`-- README.md
```

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
