"""The GTK application: single instance, warm daemon and its control socket."""

from __future__ import annotations

import ctypes
import os
import signal
import socket

# gtk4-layer-shell must be loaded before libwayland-client, i.e. before GTK.
for _soname in ("libgtk4-layer-shell.so.0", "libgtk4-layer-shell.so"):
    try:
        ctypes.CDLL(_soname, mode=ctypes.RTLD_GLOBAL)
        break
    except OSError:
        continue

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")

try:
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gtk4LayerShell
except (ValueError, ImportError):
    Gtk4LayerShell = None

from gi.repository import Gio, GLib, Gtk

from . import ipc
from .config import Config
from .paths import Paths
from .storage import log
from .ui.window import LaunchpadWindow

APP_ID = "dev.local.launchpad"


def layer_shell():
    """The layer-shell module if this compositor supports it, else None."""
    if Gtk4LayerShell is not None and Gtk4LayerShell.is_supported():
        return Gtk4LayerShell
    return None


class CommandSocket:
    """Lets ``launchpad`` invocations reach the daemon without starting GTK."""

    def __init__(self, path: str, handler) -> None:
        self.path = path
        self.handler = handler
        directory = os.path.dirname(path)
        os.makedirs(directory, mode=0o700, exist_ok=True)
        if os.stat(directory).st_uid != os.getuid():
            raise OSError(f"{directory} belongs to another user")
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.bind(path)
        os.chmod(path, 0o600)
        self.socket.listen(8)
        self.socket.setblocking(False)
        self.watch = GLib.io_add_watch(
            self.socket.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, self._accept
        )

    def _accept(self, *_args) -> bool:
        try:
            connection, _ = self.socket.accept()
            with connection:
                connection.settimeout(0.2)
                command = connection.recv(128).decode("utf-8", "replace").strip()
        except OSError:
            return True
        if command:
            self.handler(command)
        return True

    def close(self) -> None:
        GLib.source_remove(self.watch)
        self.socket.close()
        try:
            os.unlink(self.path)
        except OSError:
            pass


class LaunchpadApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window: LaunchpadWindow | None = None
        self.server: CommandSocket | None = None
        self._held = False

    def do_command_line(self, command_line: Gio.ApplicationCommandLine) -> int:
        # A second process reaches us here when the socket was unavailable;
        # it passes its command as the only argument after the program name.
        args = command_line.get_arguments()[1:]
        command = args[0] if args else "toggle"
        if self.window is None:
            self._create()
            if command == "show" or command == "toggle":
                self.window.show_launcher()
        else:
            self.handle(command)
        return 0

    def _create(self) -> None:
        self.hold()
        self._held = True
        paths = Paths.from_env()
        config = Config(paths)
        config.load()
        self.window = LaunchpadWindow(self, paths, config, layer_shell(), self.stop)
        try:
            self.server = CommandSocket(ipc.socket_path(), self.handle)
        except OSError as exc:
            log(f"No control socket: {exc}")
        for number in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, number, self.stop)

    def handle(self, command: str) -> None:
        window = self.window
        if command == "quit":
            self.stop()
        elif window is None:
            return
        elif command == "toggle":
            window.toggle()
        elif command == "show":
            window.show_launcher()
        elif command == "hide":
            window.dismiss()
        elif command == "reload":
            window.reload()
        elif command == "next-bg":
            window.next_background()

    def stop(self) -> bool:
        if self.server is not None:
            self.server.close()
            self.server = None
        if self._held:
            self._held = False
            self.release()
        self.quit()
        return False


def main(argv: list[str], command: str) -> int:
    GLib.set_prgname("launchpad")
    app = LaunchpadApp()
    return app.run([*argv, command])
