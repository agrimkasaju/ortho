"""Profile loader: Dynamically loads and parses Agrim Kasaju's MASTER_PROFILE from ai_job_search."""

from __future__ import annotations
import logging
from pathlib import Path
import re

from ortho.config import DEFAULT_CONFIG, OrthoConfig

logger = logging.getLogger("ortho.brain.profile_loader")


class ProfileLoader:
    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG):
        self.config = config
        self._raw_profile: str | None = None

    def get_raw_profile(self) -> str:
        """Loads the full MASTER_PROFILE raw string from ai_job_search."""
        if self._raw_profile:
            return self._raw_profile

        main_py = self.config.ai_job_search_dir / "ai_job_search" / "framework" / "__main__.py"
        if not main_py.exists():
            # Fallback path if directory hierarchy differs
            main_py = self.config.ai_job_search_dir / "framework" / "__main__.py"

        if main_py.exists():
            try:
                content = main_py.read_text(encoding="utf-8")
                match = re.search(r'MASTER_PROFILE\s*=\s*r?"""(.*?)"""', content, re.DOTALL)
                if match:
                    self._raw_profile = match.group(1).strip()
                    logger.info("Successfully loaded MASTER_PROFILE from ai_job_search.")
                    return self._raw_profile
            except Exception as e:
                logger.warning(f"Failed to read MASTER_PROFILE from file: {e}")

        # Static fallback if ai_job_search is moved
        self._raw_profile = """
Candidate: Agrim Kasaju
Education: Bachelor of Engineering, Computer Systems, Carleton University (Sep 2022 - Apr 2028). GPA: 3.33/4.0.
Technical Skills: C, C++, Go, Python, Bash, C#, TypeScript, JavaScript, Java, SQL, Verilog, Linux POSIX APIs, POSIX Threads, Semaphores, Shared Memory, ARM SoC, Raspberry Pi, ONNX Runtime, TensorFlow Lite INT8, mTLS, X.509, gRPC, React, Node.js.
Professional Experience:
1. Software Developer (Co-op) | Lumentum (Sep 2026 - Present): Automated OCS firmware and cross-connect validation in C#/.NET, reducing manual regression test duration by 35%. Automated 50+ test suites.
2. Software Developer (Co-op) | Lumentum (May 2026 - Aug 2026): Implemented mTLS verification in Python across hardware devices; automated 40+ security validation suites. Engineered C# file event monitor with Go backend reducing snapshot storage overhead by 88%.
Projects:
1. Anubis Voice AI Assistant: Async voice assistant orchestrating 15+ local tools; trained custom Orion ONNX wake-word model with streaming inference.
2. CPU Scheduling Simulator (C/C++): FCFS, Round Robin, preemptive priority scheduling in C/C++ on Linux; concurrent producer-consumer processes using POSIX threads, semaphores, and shared memory.
3. Smart Inventory (Embedded/ML): Raspberry Pi TFLite pipeline with INT8 quantization, shrinking memory footprint by 75% and increasing throughput to 15-20 FPS.
Academic:
1. Computer Systems Design: Bare-metal C ISRs on ARM SoC, UART 115200 baud, I2C 400kHz, SPI, AMD Vivado / Xilinx FPGA synthesis.
2. Real-Time Systems: Fixed-priority preemptive scheduling in C, Rate-Monotonic and EDF, mutexes with priority inheritance protocols.
""".strip()
        return self._raw_profile

    def get_condensed_summary(self) -> str:
        """Returns a high-signal condensed profile ideal for prompt injection."""
        return self.get_raw_profile()
