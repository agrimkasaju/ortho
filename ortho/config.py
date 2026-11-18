"""Configuration and environment paths for Ortho."""

from __future__ import annotations
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class OrthoConfig:
    # Keybindings
    hotkey: str = os.getenv("ORTHO_HOTKEY", "<ctrl>+<alt>+o")
    
    # Filesystem Paths
    ortho_dir: Path = Path("/home/grim/Downloads/ortho").resolve()
    anubis_dir: Path = Path("/home/grim/Downloads/Anubis").resolve()
    ai_job_search_dir: Path = Path("/home/grim/Downloads/ai_job_search").resolve()
    skills_dir: Path = Path.home() / ".gemini" / "config" / "skills"
    
    # Fast Shared Memory (RAM-backed tmpfs)
    shm_dir: Path = Path("/dev/shm") if Path("/dev/shm").is_dir() else Path("/tmp")
    full_screenshot_path: Path = field(init=False)
    snip_screenshot_path: Path = field(init=False)
    
    # Antigravity CLI
    agy_bin: str = field(init=False)
    agy_timeout: int = int(os.getenv("ORTHO_AGY_TIMEOUT", "300"))
    agy_effort: str = os.getenv("ORTHO_AGY_EFFORT", "high")
    session_file: Path = field(init=False)
    
    # UI & Particles
    target_fps: int = 60
    particle_count: int = 2200
    synapse_count: int = 1400
    theme_cyan: str = "#00E5FF"
    theme_core_white: str = "#E0FFFF"
    theme_cobalt: str = "#0033AA"
    
    def __post_init__(self):
        object.__setattr__(self, "full_screenshot_path", self.shm_dir / "ortho_full.png")
        object.__setattr__(self, "snip_screenshot_path", self.shm_dir / "ortho_snip.png")
        
        # Locate agy binary
        env_agy = os.getenv("ANTIGRAVITY_BIN") or os.getenv("ANUBIS_ANTIGRAVITY_BIN")
        if env_agy and (shutil.which(env_agy) or os.access(env_agy, os.X_OK)):
            resolved_agy = env_agy
        else:
            resolved_agy = shutil.which("agy") or str(Path.home() / ".local" / "bin" / "agy")
        object.__setattr__(self, "agy_bin", resolved_agy)

        # Persistent Antigravity session ID file
        session_file_env = os.getenv("ORTHO_SESSION_FILE")
        resolved_session = Path(session_file_env) if session_file_env else (self.ortho_dir / ".session_id")
        object.__setattr__(self, "session_file", resolved_session)


DEFAULT_CONFIG = OrthoConfig()
