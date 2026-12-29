"""Tests for single-instance QLocalServer / QLocalSocket IPC."""

import os
import subprocess
import sys
import uuid

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication
import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from ortho.ipc.single_instance import SingleInstanceServer, send_instance_command


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_send_instance_command_returns_false_without_server(qapp):
    sock_name = f"ortho-missing-{uuid.uuid4().hex[:8]}"
    assert send_instance_command(sock_name, {"action": "trigger_snip"}, timeout_ms=100) is False


def test_single_instance_server_receives_cross_process_trigger(qapp):
    sock_name = f"ortho-test-{uuid.uuid4().hex[:8]}"
    server = SingleInstanceServer()
    assert server.start(sock_name) is True

    received = []
    loop = QEventLoop()

    def on_cmd(payload):
        received.append(payload)
        loop.quit()

    server.command_received.connect(on_cmd)

    child_code = (
        "import os, sys; os.environ['QT_QPA_PLATFORM']='offscreen'; "
        "from PyQt6.QtWidgets import QApplication; "
        "from ortho.ipc.single_instance import send_instance_command; "
        "app = QApplication([]); "
        f"ok = send_instance_command({sock_name!r}, {{'action': 'trigger_snip'}}, timeout_ms=1000); "
        "sys.exit(0 if ok else 1)"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", child_code],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    QTimer.singleShot(2500, loop.quit)
    loop.exec()
    proc.wait(timeout=3)

    server.stop()
    assert proc.returncode == 0
    assert received == [{"action": "trigger_snip"}]
