"""Talking to a running launcher. Standard library only, so it starts fast."""

from __future__ import annotations

import os
import socket


def socket_path() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/launchpad-{os.getuid()}"
    return os.path.join(runtime, "launchpad.sock")


def send(command: str) -> bool:
    """Hand ``command`` to the running daemon. False if there is none."""
    path = socket_path()
    if not os.path.exists(path):
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(0.3)
            client.connect(path)
            client.sendall(f"{command}\n".encode())
    except OSError:
        return False
    return True
