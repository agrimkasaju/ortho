"""3D Ultron Neural Particle Visualizer using QOpenGLWidget and GLSL 330."""

from __future__ import annotations
import math
import os
from pathlib import Path
import random
import time
from typing import Tuple

import numpy as np
from OpenGL import GL as gl
from PyQt6.QtCore import QPoint, QRect, QTimer, Qt
from PyQt6.QtGui import QSurfaceFormat
from PyQt6.QtOpenGLWidgets import QOpenGLWidget

from ortho.config import DEFAULT_CONFIG, OrthoConfig


class UltronGLWidget(QOpenGLWidget):
    def __init__(self, config: OrthoConfig = DEFAULT_CONFIG, parent=None):
        # Configure surface format for 3.3 Core profile and 8-bit alpha channel
        fmt = QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        fmt.setAlphaBufferSize(8)
        fmt.setSamples(4)
        QSurfaceFormat.setDefaultFormat(fmt)

        super().__init__(parent)
        self.config = config
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("background: transparent;")

        # Visual state
        self._state_name = "SCANNING"  # SCANNING, THINKING, ANSWERING
        self._state_val = 0.0
        self._start_time = time.time()
        self._time = 0.0
        self._pulse = 0.0

        # OpenGL handles
        self._lattice_shader = 0
        self._synapse_shader = 0
        self._lattice_vao = 0
        self._lattice_vbo = 0
        self._synapse_vao = 0
        self._synapse_vbo = 0

        self._particle_count = config.particle_count
        self._synapse_vertex_count = 0
        self._gl_ready = False

        # Animation timer (60 FPS)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start(int(1000 / config.target_fps))

    def set_state(self, state: str):
        """Transitions particle state: 'SCANNING', 'THINKING', or 'ANSWERING'."""
        self._state_name = state.upper()
        if self._state_name == "THINKING":
            self._state_val = 1.0
        elif self._state_name == "ANSWERING":
            self._state_val = 2.0
        else:
            self._state_val = 0.0

    def _on_tick(self):
        self._time = time.time() - self._start_time
        # Pulse cycle: 6 Hz for thinking, 2 Hz for idle
        freq = 6.0 if self._state_val == 1.0 else 2.0
        self._pulse = math.sin(self._time * freq) * 0.5 + 0.5
        self.update()

    def initializeGL(self):
        ctx = self.context()
        if ctx is None or not ctx.isValid() or os.getenv("QT_QPA_PLATFORM") == "offscreen":
            self._gl_ready = False
            self._timer.stop()
            return

        try:
            gl.glClearColor(0.0, 0.0, 0.0, 0.0)
            gl.glEnable(gl.GL_PROGRAM_POINT_SIZE)
            gl.glEnable(gl.GL_BLEND)
            gl.glBlendFunc(gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA)
            gl.glDisable(gl.GL_DEPTH_TEST)

            shader_dir = Path(__file__).parent / "shaders"
            self._lattice_shader = self._compile_shader_program(
                shader_dir / "lattice.vert", shader_dir / "lattice.frag"
            )
            self._synapse_shader = self._compile_shader_program(
                shader_dir / "synapse.vert", shader_dir / "synapse.frag"
            )

            self._generate_geometry()
            self._gl_ready = True
        except Exception:
            self._gl_ready = False
            self._timer.stop()

    def stop_animation(self):
        if self._timer.isActive():
            self._timer.stop()

    def _compile_shader_program(self, vert_path: Path, frag_path: Path) -> int:
        vert_code = vert_path.read_text(encoding="utf-8")
        frag_code = frag_path.read_text(encoding="utf-8")

        v_shader = gl.glCreateShader(gl.GL_VERTEX_SHADER)
        gl.glShaderSource(v_shader, vert_code)
        gl.glCompileShader(v_shader)
        if not gl.glGetShaderiv(v_shader, gl.GL_COMPILE_STATUS):
            err = gl.glGetShaderInfoLog(v_shader).decode("utf-8")
            raise RuntimeError(f"Vertex shader compilation error ({vert_path.name}): {err}")

        f_shader = gl.glCreateShader(gl.GL_FRAGMENT_SHADER)
        gl.glShaderSource(f_shader, frag_code)
        gl.glCompileShader(f_shader)
        if not gl.glGetShaderiv(f_shader, gl.GL_COMPILE_STATUS):
            err = gl.glGetShaderInfoLog(f_shader).decode("utf-8")
            raise RuntimeError(f"Fragment shader compilation error ({frag_path.name}): {err}")

        prog = gl.glCreateProgram()
        gl.glAttachShader(prog, v_shader)
        gl.glAttachShader(prog, f_shader)
        gl.glLinkProgram(prog)
        if not gl.glGetProgramiv(prog, gl.GL_LINK_STATUS):
            err = gl.glGetProgramInfoLog(prog).decode("utf-8")
            raise RuntimeError(f"Shader program link error: {err}")

        gl.glDeleteShader(v_shader)
        gl.glDeleteShader(f_shader)
        return prog

    def _generate_geometry(self):
        # 1. Generate concentric shells of nodes
        num_particles = self._particle_count
        vertices = []
        cortex_points = []

        random.seed(42)
        for i in range(num_particles):
            # Uniform point on sphere
            u = random.random()
            v = random.random()
            theta = u * 2.0 * math.pi
            phi = math.acos(2.0 * v - 1.0)

            # Determine shell
            ratio = i / num_particles
            if ratio < 0.25:
                # Core Nucleus: radius 0.15 - 0.45
                shell = 0.0
                r = 0.15 + random.random() * 0.30
            elif ratio < 0.80:
                # Synaptic Cortex: radius 0.55 - 1.15
                shell = 1.0
                r = 0.55 + random.random() * 0.60
            else:
                # Outer Corona: radius 1.20 - 1.60
                shell = 2.0
                r = 1.20 + random.random() * 0.40

            x = r * math.sin(phi) * math.cos(theta)
            y = r * math.sin(phi) * math.sin(theta)
            z = r * math.cos(phi)

            vertices.extend([x, y, z, shell])
            if shell == 1.0:
                cortex_points.append((x, y, z))

        # Setup Lattice VAO/VBO
        vertex_data = np.array(vertices, dtype=np.float32)
        self._lattice_vao = gl.glGenVertexArrays(1)
        self._lattice_vbo = gl.glGenBuffers(1)

        gl.glBindVertexArray(self._lattice_vao)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self._lattice_vbo)
        gl.glBufferData(gl.GL_ARRAY_BUFFER, vertex_data.nbytes, vertex_data, gl.GL_STATIC_DRAW)

        # Attribute 0: vec3 aPos
        gl.glEnableVertexAttribArray(0)
        gl.glVertexAttribPointer(0, 3, gl.GL_FLOAT, gl.GL_FALSE, 4 * 4, gl.ctypes.c_void_p(0))
        # Attribute 1: float aShell
        gl.glEnableVertexAttribArray(1)
        gl.glVertexAttribPointer(1, 1, gl.GL_FLOAT, gl.GL_FALSE, 4 * 4, gl.ctypes.c_void_p(3 * 4))

        # 2. Build Synaptic Filaments between proximate cortex nodes
        synapse_vertices = []
        max_dist = 0.38
        line_count = 0
        max_lines = self.config.synapse_count

        for j in range(len(cortex_points)):
            p1 = cortex_points[j]
            for k in range(j + 1, min(j + 25, len(cortex_points))):
                p2 = cortex_points[k]
                d = math.dist(p1, p2)
                if d < max_dist:
                    ratio = d / max_dist
                    synapse_vertices.extend([p1[0], p1[1], p1[2], ratio])
                    synapse_vertices.extend([p2[0], p2[1], p2[2], ratio])
                    line_count += 1
                    if line_count >= max_lines:
                        break
            if line_count >= max_lines:
                break

        self._synapse_vertex_count = len(synapse_vertices) // 4
        synapse_data = np.array(synapse_vertices, dtype=np.float32)

        self._synapse_vao = gl.glGenVertexArrays(1)
        self._synapse_vbo = gl.glGenBuffers(1)

        gl.glBindVertexArray(self._synapse_vao)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self._synapse_vbo)
        gl.glBufferData(gl.GL_ARRAY_BUFFER, synapse_data.nbytes, synapse_data, gl.GL_STATIC_DRAW)

        gl.glEnableVertexAttribArray(0)
        gl.glVertexAttribPointer(0, 3, gl.GL_FLOAT, gl.GL_FALSE, 4 * 4, gl.ctypes.c_void_p(0))
        gl.glEnableVertexAttribArray(1)
        gl.glVertexAttribPointer(1, 1, gl.GL_FLOAT, gl.GL_FALSE, 4 * 4, gl.ctypes.c_void_p(3 * 4))

        gl.glBindVertexArray(0)

    @staticmethod
    def _create_perspective_matrix(fov_deg: float, aspect: float, near: float, far: float) -> np.ndarray:
        fov_rad = math.radians(fov_deg)
        f = 1.0 / math.tan(fov_rad / 2.0)
        mat = np.zeros((4, 4), dtype=np.float32)
        mat[0, 0] = f / aspect
        mat[1, 1] = f
        mat[2, 2] = (far + near) / (near - far)
        mat[2, 3] = (2.0 * far * near) / (near - far)
        mat[3, 2] = -1.0
        return mat

    @staticmethod
    def _create_view_matrix(eye_z: float = 4.2) -> np.ndarray:
        mat = np.identity(4, dtype=np.float32)
        mat[2, 3] = -eye_z
        return mat

    def paintGL(self):
        if not self._gl_ready:
            return
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)

        w = max(1, self.width())
        h = max(1, self.height())
        aspect = w / h

        proj = self._create_perspective_matrix(45.0, aspect, 0.1, 100.0)
        view = self._create_view_matrix(4.2)
        model = np.identity(4, dtype=np.float32)

        # 1. Render Synaptic Lines
        if self._synapse_vertex_count > 0:
            gl.glUseProgram(self._synapse_shader)
            gl.glUniformMatrix4fv(gl.glGetUniformLocation(self._synapse_shader, "uProjection"), 1, gl.GL_TRUE, proj)
            gl.glUniformMatrix4fv(gl.glGetUniformLocation(self._synapse_shader, "uView"), 1, gl.GL_TRUE, view)
            gl.glUniformMatrix4fv(gl.glGetUniformLocation(self._synapse_shader, "uModel"), 1, gl.GL_TRUE, model)
            gl.glUniform1f(gl.glGetUniformLocation(self._synapse_shader, "uTime"), self._time)
            gl.glUniform1f(gl.glGetUniformLocation(self._synapse_shader, "uState"), self._state_val)

            gl.glBindVertexArray(self._synapse_vao)
            gl.glDrawArrays(gl.GL_LINES, 0, self._synapse_vertex_count)

        # 2. Render Point-Cloud Particles
        gl.glUseProgram(self._lattice_shader)
        gl.glUniformMatrix4fv(gl.glGetUniformLocation(self._lattice_shader, "uProjection"), 1, gl.GL_TRUE, proj)
        gl.glUniformMatrix4fv(gl.glGetUniformLocation(self._lattice_shader, "uView"), 1, gl.GL_TRUE, view)
        gl.glUniformMatrix4fv(gl.glGetUniformLocation(self._lattice_shader, "uModel"), 1, gl.GL_TRUE, model)
        gl.glUniform1f(gl.glGetUniformLocation(self._lattice_shader, "uTime"), self._time)
        gl.glUniform1f(gl.glGetUniformLocation(self._lattice_shader, "uState"), self._state_val)
        gl.glUniform1f(gl.glGetUniformLocation(self._lattice_shader, "uPulse"), self._pulse)

        gl.glBindVertexArray(self._lattice_vao)
        gl.glDrawArrays(gl.GL_POINTS, 0, self._particle_count)

        gl.glBindVertexArray(0)
        gl.glUseProgram(0)

    def resizeGL(self, w: int, h: int):
        gl.glViewport(0, 0, w, h)
