"""Open windows, asked from the compositor over its own socket. No GTK.

Supported: Sway (and others speaking the i3 protocol), Hyprland and niri.
Elsewhere there is no common way to ask, so nothing is reported as running.
"""

from __future__ import annotations

import json
import os
import socket
import struct
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .apps import AppEntry

_TIMEOUT = 0.15  # opening the launcher must never wait for a stuck compositor


@dataclass(frozen=True)
class OpenWindow:
    id: str
    app_id: str
    title: str = ""


class Compositor:
    """Base: a compositor that cannot be asked."""

    def windows(self) -> list[OpenWindow]:
        """Open windows, most recently used first where that is known."""
        return []

    def focus(self, window_id: str) -> bool:
        return False


def _connect(path: str) -> socket.socket:
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.settimeout(_TIMEOUT)
    try:
        connection.connect(path)
    except OSError:
        connection.close()
        raise
    return connection


def _read_exactly(connection: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        part = connection.recv(size - len(data))
        if not part:
            raise OSError("connection closed early")
        data += part
    return data


class Sway(Compositor):
    _MAGIC = b"i3-ipc"
    _RUN_COMMAND, _GET_TREE = 0, 4

    def __init__(self, path: str) -> None:
        self.path = path

    def _request(self, kind: int, payload: str = "") -> Any:
        body = payload.encode()
        with _connect(self.path) as connection:
            connection.sendall(self._MAGIC + struct.pack("=II", len(body), kind) + body)
            header = _read_exactly(connection, 14)
            return json.loads(_read_exactly(connection, struct.unpack("=I", header[6:10])[0]))

    def windows(self) -> list[OpenWindow]:
        found: list[OpenWindow] = []

        def visit(node: dict[str, Any]) -> None:
            x11 = node.get("window_properties") or {}
            app_id = node.get("app_id") or x11.get("class")
            if app_id and node.get("pid"):
                found.append(OpenWindow(str(node["id"]), str(app_id), str(node.get("name") or "")))
            order = {child: i for i, child in enumerate(node.get("focus") or [])}
            children = (node.get("nodes") or []) + (node.get("floating_nodes") or [])
            for child in sorted(children, key=lambda c: order.get(c.get("id"), len(order))):
                visit(child)

        visit(self._request(self._GET_TREE))
        return found

    def focus(self, window_id: str) -> bool:
        reply = self._request(self._RUN_COMMAND, f"[con_id={int(window_id)}] focus")
        return bool(reply) and all(r.get("success") for r in reply)


class Hyprland(Compositor):
    def __init__(self, path: str) -> None:
        self.path = path

    def _request(self, command: str) -> str:
        with _connect(self.path) as connection:
            connection.sendall(command.encode())
            parts = []
            while part := connection.recv(65536):
                parts.append(part)
        return b"".join(parts).decode("utf-8", "replace")

    def windows(self) -> list[OpenWindow]:
        clients = [c for c in json.loads(self._request("j/clients")) if c.get("class")]
        clients.sort(key=lambda c: c.get("focusHistoryID", 0))
        return [OpenWindow(c["address"], c["class"], c.get("title") or "") for c in clients]

    def focus(self, window_id: str) -> bool:
        return self._request(f"dispatch focuswindow address:{window_id}").strip() == "ok"


class Niri(Compositor):
    def __init__(self, path: str) -> None:
        self.path = path

    def _request(self, request: Any) -> Any:
        with _connect(self.path) as connection:
            connection.sendall(json.dumps(request).encode() + b"\n")
            with connection.makefile("rb") as stream:
                reply = json.loads(stream.readline())
        if "Ok" not in reply:
            raise ValueError(f"niri refused the request: {reply}")
        return reply["Ok"]

    def windows(self) -> list[OpenWindow]:
        found = [w for w in self._request("Windows")["Windows"] if w.get("app_id")]
        found.sort(key=lambda w: not w.get("is_focused"))
        return [OpenWindow(str(w["id"]), w["app_id"], w.get("title") or "") for w in found]

    def focus(self, window_id: str) -> bool:
        self._request({"Action": {"FocusWindow": {"id": int(window_id)}}})
        return True


class Safe(Compositor):
    """Turns every failure of the wrapped compositor into "don't know"."""

    _ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, struct.error)

    def __init__(self, inner: Compositor) -> None:
        self.inner = inner

    def windows(self) -> list[OpenWindow]:
        try:
            return self.inner.windows()
        except self._ERRORS:
            return []

    def focus(self, window_id: str) -> bool:
        try:
            return self.inner.focus(window_id)
        except self._ERRORS:
            return False


def detect(env: Mapping[str, str] | None = None) -> Compositor:
    env = os.environ if env is None else env
    signature = env.get("HYPRLAND_INSTANCE_SIGNATURE")
    if signature:
        for base in (os.path.join(env.get("XDG_RUNTIME_DIR", ""), "hypr"), "/tmp/hypr"):
            path = os.path.join(base, signature, ".socket.sock")
            if os.path.exists(path):
                return Safe(Hyprland(path))
    if env.get("NIRI_SOCKET"):
        return Safe(Niri(env["NIRI_SOCKET"]))
    if env.get("SWAYSOCK"):
        return Safe(Sway(env["SWAYSOCK"]))
    return Compositor()


def by_app(
    entries: Iterable["AppEntry"], windows: Iterable[OpenWindow]
) -> dict[str, list[OpenWindow]]:
    """Open windows per desktop id.

    A window belongs to an app if its app id is the desktop file's name or its
    StartupWMClass. Nothing looser: switching to the wrong window is worse than
    not recognising one.
    """
    owners: dict[str, str] = {}
    for entry in entries:
        if entry.terminal:
            continue  # its window belongs to the terminal
        owners.setdefault(entry.desktop_id.removesuffix(".desktop").casefold(), entry.desktop_id)
    for entry in entries:
        if entry.wm_class and not entry.terminal:
            owners.setdefault(entry.wm_class.casefold(), entry.desktop_id)
    found: dict[str, list[OpenWindow]] = {}
    for window in windows:
        owner = owners.get(window.app_id.casefold())
        if owner:
            found.setdefault(owner, []).append(window)
    return found
