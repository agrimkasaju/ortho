# ORTHO: Empirical Findings & Discoveries

## 1. Environment & Package Verification
- Virtualenv in `/home/grim/Downloads/Anubis/.venv/` manages dependencies with `uv`.
- `PyQt6` was pre-installed with full `QtOpenGLWidgets` support.
- Added `pynput`, `pyopengl`, `evdev`, and `python-xlib` via `uv pip install`.
- `agy` CLI binary is available on PATH (`/home/grim/.local/bin/agy`) and executes non-interactively via:
  ```bash
  agy -p "<prompt>" --output-format json --dangerously-skip-permissions
  ```
- Empirically confirmed that `agy` can inspect in-memory images saved to `/dev/shm` via its built-in `read_file` tool, running in ~2.4s for text and ~23s for full multimodal image analysis without consuming raw Gemini API tokens (utilizing Antigravity session allotment).

## 2. Windowing & Snipping Semantics
- Linux compositors (COSMIC / Wayland) require screen grabs before mapping fullscreen translucent windows to avoid self-occlusion.
- `/dev/shm` (RAM-backed `tmpfs`) allows instantaneous inter-process image exchange between Python and `agy` without spinning mechanical disks or writing flash storage.
