import json
import os
import socket
import struct
import tempfile
import threading
import unittest

from launchpad_l import windows
from launchpad_l.apps import AppEntry
from launchpad_l.windows import OpenWindow

SWAY_TREE = {
    "id": 1,
    "focus": [3, 2],
    "nodes": [
        {"id": 2, "pid": 10, "app_id": "firefox", "name": "News", "nodes": []},
        {"id": 3, "pid": 11, "app_id": None, "window_properties": {"class": "Steam"}, "name": "S"},
    ],
    "floating_nodes": [{"id": 4, "pid": 12, "app_id": "foot", "name": "~"}],
}


class FakeServer:
    """Answers each connection with ``reply(request)``."""

    def __init__(self, case, reply):
        directory = tempfile.TemporaryDirectory()
        case.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, "socket")
        self.requests = []
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(self.path)
        listener.listen()
        case.addCleanup(listener.close)

        def serve():
            while True:
                try:
                    connection, _ = listener.accept()
                except OSError:
                    return
                with connection:
                    request = connection.recv(4096)
                    self.requests.append(request)
                    connection.sendall(reply(request))

        threading.Thread(target=serve, daemon=True).start()


def i3(payload):
    body = json.dumps(payload).encode()
    return b"i3-ipc" + struct.pack("=II", len(body), 0) + body


class CompositorTests(unittest.TestCase):
    def test_sway(self):
        def reply(request):
            return i3(SWAY_TREE if request[10:14] == struct.pack("=I", 4) else [{"success": True}])

        server = FakeServer(self, reply)
        sway = windows.detect({"SWAYSOCK": server.path})
        found = sway.windows()
        self.assertEqual([w.app_id for w in found], ["Steam", "firefox", "foot"])
        self.assertTrue(sway.focus("3"))
        self.assertTrue(server.requests[-1].endswith(b"[con_id=3] focus"))

    def test_hyprland(self):
        clients = [
            {"address": "0xa", "class": "foot", "title": "~", "focusHistoryID": 1},
            {"address": "0xb", "class": "firefox", "title": "News", "focusHistoryID": 0},
            {"address": "0xc", "class": ""},
        ]
        server = FakeServer(
            self, lambda r: json.dumps(clients).encode() if r == b"j/clients" else b"ok"
        )
        hyprland = windows.Hyprland(server.path)
        self.assertEqual([w.id for w in hyprland.windows()], ["0xb", "0xa"])
        self.assertTrue(hyprland.focus("0xa"))
        self.assertEqual(server.requests[-1], b"dispatch focuswindow address:0xa")

    def test_niri(self):
        listed = [
            {"id": 5, "app_id": "foot", "title": "~", "is_focused": False},
            {"id": 6, "app_id": "firefox", "title": None, "is_focused": True},
        ]

        def reply(request):
            ok = {"Windows": listed} if json.loads(request) == "Windows" else "Handled"
            return json.dumps({"Ok": ok}).encode() + b"\n"

        server = FakeServer(self, reply)
        niri = windows.detect({"NIRI_SOCKET": server.path})
        self.assertEqual([w.id for w in niri.windows()], ["6", "5"])
        self.assertTrue(niri.focus("5"))

    def test_failures_mean_nothing_is_running(self):
        garbage = FakeServer(self, lambda _r: b"not what was asked for")
        for env in (
            {},
            {"SWAYSOCK": "/nonexistent"},
            {"SWAYSOCK": garbage.path},
            {"NIRI_SOCKET": garbage.path},
        ):
            with self.subTest(env):
                compositor = windows.detect(env)
                self.assertEqual(compositor.windows(), [])
                self.assertFalse(compositor.focus("1"))


class MatchingTests(unittest.TestCase):
    def test_by_desktop_file_name_and_wm_class(self):
        entries = [
            AppEntry("org.gnome.Nautilus.desktop", "Files", "x"),
            AppEntry("code.desktop", "Code", "x", wm_class="Code-OSS"),
            AppEntry("foot.desktop", "Foot", "foot"),
            AppEntry("htop.desktop", "Htop", "htop", wm_class="foot", terminal=True),
        ]
        opened = [
            OpenWindow("1", "org.gnome.nautilus"),
            OpenWindow("2", "code-oss"),
            OpenWindow("3", "foot"),
            OpenWindow("4", "foot"),
            OpenWindow("5", "something-else"),
        ]
        found = windows.by_app(entries, opened)
        self.assertEqual(
            {k: [w.id for w in v] for k, v in found.items()},
            {
                "org.gnome.Nautilus.desktop": ["1"],
                "code.desktop": ["2"],
                "foot.desktop": ["3", "4"],
            },
        )


if __name__ == "__main__":
    unittest.main()
