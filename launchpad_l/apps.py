"""Discovery and launching of XDG desktop entries."""

from __future__ import annotations

import configparser
import os
import re
import shlex
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from .paths import Paths, expand_path
from .search import fold
from .storage import log

TERMINAL_CANDIDATES = (
    "ghostty",
    "kitty",
    "foot",
    "wezterm",
    "alacritty",
    "cosmic-term",
    "ptyxis",
    "kgx",
    "konsole",
    "gnome-terminal",
    "xfce4-terminal",
    "mate-terminal",
    "xterm",
)
# How each terminal is told "run the rest of the command line". Default: -e.
_TERMINAL_SEPARATORS = {
    "gnome-terminal": ["--"],
    "ptyxis": ["--"],
    "kgx": ["--"],
    "wezterm": ["start", "--"],
    "xfce4-terminal": ["-x"],
    "mate-terminal": ["-x"],
}
_FIELD_CODE = re.compile(r"%(.)")
_ESCAPE = re.compile(r"\\([sntr\\])")
_ESCAPES = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}


@dataclass(frozen=True)
class AppAction:
    """An extra the app offers, such as "New Private Window"."""

    id: str
    name: str
    exec_cmd: str


@dataclass
class AppEntry:
    desktop_id: str
    name: str
    exec_cmd: str
    icon: str = ""
    generic_name: str = ""
    comment: str = ""
    keywords: str = ""
    path: str = ""
    terminal: bool = False
    categories: tuple[str, ...] = ()
    filename: str = ""
    untranslated_name: str = ""
    wm_class: str = ""
    actions: tuple[AppAction, ...] = ()
    name_fold: str = field(init=False)
    alt_fold: str = field(init=False)
    tags_fold: str = field(init=False)

    def __post_init__(self) -> None:
        self.name_fold = fold(self.name)
        self.alt_fold = fold(self.untranslated_name)
        self.tags_fold = fold(" ".join((self.generic_name, self.keywords, self.comment)))


def application_dirs(paths: Paths, env: Mapping[str, str] | None = None) -> list[Path]:
    """Application directories from lowest to highest priority."""
    env = os.environ if env is None else env
    ordered = [
        Path("/usr/share/applications"),
        Path("/usr/local/share/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
        paths.data_home / "flatpak" / "exports" / "share" / "applications",
        paths.data_home / "applications",
    ]
    extras: list[Path] = []
    for entry in reversed(env.get("XDG_DATA_DIRS", "").split(":")):
        if entry:
            candidate = Path(entry) / "applications"
            if candidate not in ordered and candidate not in extras:
                extras.append(candidate)
    return extras + ordered


def locale_keys(env: Mapping[str, str] | None = None) -> list[str]:
    """Locale suffixes to try for keys such as ``Name[de_DE]``, best first."""
    env = os.environ if env is None else env
    current = env.get("LC_ALL") or env.get("LC_MESSAGES") or env.get("LANG") or ""
    if current in ("", "C", "POSIX") or current.startswith("C."):
        return []
    wanted = [item for item in env.get("LANGUAGE", "").split(":") if item] or [current]
    keys: list[str] = []
    for item in wanted:
        item, _, modifier = item.partition("@")
        item = item.split(".")[0]
        language, _, country = item.partition("_")
        candidates = []
        if country and modifier:
            candidates.append(f"{language}_{country}@{modifier}")
        if country:
            candidates.append(f"{language}_{country}")
        if modifier:
            candidates.append(f"{language}@{modifier}")
        candidates.append(language)
        keys += [c for c in candidates if c not in keys]
    return keys


def _unescape(value: str) -> str:
    return _ESCAPE.sub(lambda m: _ESCAPES[m.group(1)], value.strip())


def _list_value(value: str) -> list[str]:
    return [item.strip() for item in value.split(";") if item.strip()]


def parse_desktop_file(
    filepath: Path,
    desktop_id: str,
    locales: list[str] | None = None,
    desktops: frozenset[str] = frozenset(),
) -> tuple[str, AppEntry | None]:
    """Return ('ok', entry), ('hidden', None) or ('skip', None)."""
    parser = configparser.ConfigParser(
        interpolation=None,
        strict=False,
        delimiters=("=",),
        comment_prefixes=("#",),
        empty_lines_in_values=False,
    )
    parser.optionxform = str
    try:
        with open(filepath, encoding="utf-8", errors="replace") as handle:
            parser.read_file(handle)
    except (OSError, configparser.Error):
        return ("skip", None)
    if not parser.has_section("Desktop Entry"):
        return ("skip", None)
    section = parser["Desktop Entry"]

    def text(key: str, source: configparser.SectionProxy = section) -> str:
        for suffix in locales or []:
            localized = source.get(f"{key}[{suffix}]", "")
            if localized.strip():
                return _unescape(localized)
        return _unescape(source.get(key, ""))

    def flag(key: str) -> bool:
        return section.get(key, "").strip().lower() == "true"

    if flag("Hidden") or flag("NoDisplay"):
        return ("hidden", None)
    if desktops:
        only = {d.casefold() for d in _list_value(section.get("OnlyShowIn", ""))}
        never = {d.casefold() for d in _list_value(section.get("NotShowIn", ""))}
        if (only and not only & desktops) or never & desktops:
            return ("hidden", None)
    if section.get("Type", "Application").strip() not in ("", "Application"):
        return ("skip", None)

    name = text("Name")
    exec_cmd = _unescape(section.get("Exec", ""))
    if not name or not exec_cmd:
        return ("skip", None)

    try_exec = _unescape(section.get("TryExec", ""))
    if try_exec:
        candidate = expand_path(try_exec)
        if candidate.is_absolute():
            if not (candidate.is_file() and os.access(candidate, os.X_OK)):
                return ("skip", None)
        elif shutil.which(try_exec) is None:
            return ("skip", None)

    actions = []
    for action_id in _list_value(section.get("Actions", "")):
        group = f"Desktop Action {action_id}"
        if parser.has_section(group):
            action = parser[group]
            label, command = text("Name", action), _unescape(action.get("Exec", ""))
            if label and command:
                actions.append(AppAction(action_id, label, command))

    return (
        "ok",
        AppEntry(
            desktop_id=desktop_id,
            name=name,
            exec_cmd=exec_cmd,
            icon=text("Icon"),
            generic_name=text("GenericName"),
            comment=text("Comment"),
            keywords=" ".join(_list_value(text("Keywords"))),
            path=_unescape(section.get("Path", "")),
            terminal=flag("Terminal"),
            categories=tuple(_list_value(section.get("Categories", ""))),
            filename=str(filepath),
            untranslated_name=_unescape(section.get("Name", "")),
            wm_class=_unescape(section.get("StartupWMClass", "")),
            actions=tuple(actions),
        ),
    )


def scan(paths: Paths, env: Mapping[str, str] | None = None) -> list[AppEntry]:
    """All visible applications, sorted by name, honouring XDG precedence."""
    env = os.environ if env is None else env
    locales = locale_keys(env)
    desktops = frozenset(
        d.casefold() for d in env.get("XDG_CURRENT_DESKTOP", "").split(":") if d
    )
    entries: dict[str, AppEntry] = {}
    for app_dir in application_dirs(paths, env):
        try:
            files = sorted(app_dir.rglob("*.desktop")) if app_dir.is_dir() else []
        except OSError:
            continue
        for filepath in files:
            if not filepath.is_file():
                continue
            desktop_id = "-".join(filepath.relative_to(app_dir).parts)
            status, entry = parse_desktop_file(filepath, desktop_id, locales, desktops)
            if status == "hidden":
                entries.pop(desktop_id, None)
            elif entry is not None:
                entries[desktop_id] = entry
    return sorted(entries.values(), key=lambda e: (e.name_fold, e.desktop_id))


def find_terminal(env: Mapping[str, str] | None = None) -> list[str]:
    env = os.environ if env is None else env
    try:
        preferred = shlex.split(env.get("TERMINAL", ""))
    except ValueError:
        preferred = []
    if preferred and shutil.which(preferred[0]):
        return preferred
    for terminal in TERMINAL_CANDIDATES:
        if shutil.which(terminal):
            return [terminal]
    return ["xterm"]


def build_argv(entry: AppEntry, terminal: list[str] | None = None) -> list[str]:
    """Turn an Exec line into an argument vector with field codes expanded."""
    try:
        tokens = shlex.split(entry.exec_cmd)
    except ValueError:
        tokens = entry.exec_cmd.split()
    codes = {"%": "%", "c": entry.name, "k": entry.filename}
    argv: list[str] = []
    for token in tokens:
        if token == "%i":
            if entry.icon:
                argv += ["--icon", entry.icon]
            continue
        expanded = _FIELD_CODE.sub(lambda m: codes.get(m.group(1), ""), token)
        if expanded or not token:
            argv.append(expanded)
    if argv and entry.terminal:
        term = terminal or find_terminal()
        separator = _TERMINAL_SEPARATORS.get(os.path.basename(term[0]), ["-e"])
        return term + separator + argv
    return argv


def with_action(entry: AppEntry, action: AppAction) -> AppEntry:
    """The entry, set up to run one of its actions when launched."""
    return replace(entry, exec_cmd=action.exec_cmd)


def launch(entry: AppEntry, extra_env: Mapping[str, str] | None = None) -> bool:
    argv = build_argv(entry)
    if not argv:
        return False
    cwd = Path.home()
    if entry.path and expand_path(entry.path).is_dir():
        cwd = expand_path(entry.path)
    env = None
    if extra_env:
        env = {**os.environ, **extra_env}
    try:
        subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        log(f"Failed to launch {entry.name}: {exc}")
        return False
    return True
