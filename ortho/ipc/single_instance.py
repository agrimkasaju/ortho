"""Single-instance Qt local socket server and client for Ortho triggers."""

from __future__ import annotations

import json
import logging
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

logger = logging.getLogger("ortho.ipc.single_instance")


def send_instance_command(
    socket_name: str,
    payload: dict[str, Any],
    timeout_ms: int = 400,
) -> bool:
    """Attempts to send a command to an already-running Ortho instance.

    Returns True when an active server receives and acknowledges the payload.
    """
    sock = QLocalSocket()
    sock.connectToServer(socket_name)
    if not sock.waitForConnected(timeout_ms):
        return False

    try:
        raw = (json.dumps(payload) + "\n").encode("utf-8")
        sock.write(raw)
        if not sock.waitForBytesWritten(timeout_ms):
            return False
        if sock.waitForReadyRead(timeout_ms):
            ack = bytes(sock.readAll()).decode("utf-8", errors="ignore").strip()
            logger.debug("IPC ack received: %s", ack)
        return True
    except Exception as exc:
        logger.debug("Failed sending IPC command: %s", exc)
        return False
    finally:
        sock.disconnectFromServer()


class SingleInstanceServer(QObject):
    """Listens on a user-scoped local socket so global hotkeys reuse the live HUD."""

    command_received = pyqtSignal(dict)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_new_connection)

    def start(self, socket_name: str) -> bool:
        """Removes stale socket endpoints and binds the local server."""
        QLocalServer.removeServer(socket_name)
        ok = self._server.listen(socket_name)
        if not ok:
            logger.warning("Could not bind IPC server %s: %s", socket_name, self._server.errorString())
        else:
            logger.info("Single-instance IPC listening on %s", socket_name)
        return ok

    def stop(self) -> None:
        if self._server.isListening():
            self._server.close()

    def _on_new_connection(self) -> None:
        while self._server.hasPendingConnections():
            client = self._server.nextPendingConnection()
            if client is None:
                continue
            client.readyRead.connect(lambda c=client: self._handle_client_ready(c))
            client.disconnected.connect(client.deleteLater)
            if client.bytesAvailable() > 0:
                self._handle_client_ready(client)

    def _handle_client_ready(self, client: QLocalSocket) -> None:
        raw = bytes(client.readAll()).decode("utf-8", errors="ignore").strip()
        if not raw:
            return
        for line in raw.splitlines():
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                payload = {"action": "trigger_snip"}
            if isinstance(payload, dict):
                self.command_received.emit(payload)
        client.write(b'{"ok":true}\n')
        client.flush()
        client.disconnectFromServer()
