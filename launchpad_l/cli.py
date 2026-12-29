"""Command line. Handles what it can without loading GTK."""

from __future__ import annotations

import sys

from . import __version__, ipc

USAGE = """\
usage: launchpad [command]

  (none), --toggle   show the launcher, or hide it if it is open
  --show             show the launcher
  --hide             hide the launcher
  --daemon           start in the background, ready to open instantly
  --reload           re-read config.json, style.css and the applications
  --next-bg          switch to the next background preset
  --quit             stop the background process
  --help, --version
"""

COMMANDS = ("toggle", "show", "hide", "daemon", "reload", "next-bg", "quit")


def main(argv: list[str]) -> int:
    args = argv[1:]
    if "-h" in args or "--help" in args:
        print(USAGE, end="")
        return 0
    if "--version" in args:
        print(f"launchpad {__version__}")
        return 0
    if len(args) > 1 or (args and args[0].removeprefix("--") not in COMMANDS):
        print(f"launchpad: unknown arguments: {' '.join(args)}", file=sys.stderr)
        print(USAGE, end="", file=sys.stderr)
        return 2
    command = args[0].removeprefix("--") if args else "toggle"

    if ipc.send(command):
        return 0
    if command in ("quit", "hide", "reload"):
        return 0  # nothing is running
    if command == "next-bg":
        from .config import Config
        from .paths import Paths

        config = Config(Paths.from_env())
        config.load()
        print(config.next_preset()["name"])
        return 0

    from . import app

    return app.main(argv[:1], command)
