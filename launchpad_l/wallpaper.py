"""Find the desktop wallpaper and produce a blurred copy of it."""

from __future__ import annotations

import configparser
import hashlib
import os
import re
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path
from urllib.parse import unquote, urlparse

from .paths import Paths, expand_path
from .storage import log

IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
# Blurred copies only need to be coarse; this keeps blurring fast.
_WORK_SIZE = 720


def _image(raw: str | None) -> Path | None:
    if not raw:
        return None
    raw = raw.strip().strip("'\"")
    if raw.startswith("file://"):
        raw = unquote(urlparse(raw).path)
    if not raw:
        return None
    path = expand_path(raw)
    return path if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES else None


def from_swaybg(argv: list[str]) -> str | None:
    """The image given to a running ``swaybg``."""
    for flag, value in zip(argv[1:], argv[2:]):
        if flag in ("-i", "--image"):
            return value
    return None


def from_swww(output: str) -> str | None:
    match = re.search(r"image:\s*(.+)$", output, re.MULTILINE)
    return match.group(1).strip() if match else None


def from_hyprpaper(config: str) -> str | None:
    """Both the ``wallpaper = monitor,path`` and the block syntax."""
    for pattern in (
        r"^\s*path\s*=\s*(.+)$",
        r"^\s*wallpaper\s*=\s*[^,\n]*,\s*(?:contain:|tile:|cover:)?(.+)$",
        r"^\s*preload\s*=\s*(.+)$",
    ):
        match = re.search(pattern, config, re.MULTILINE)
        if match:
            return match.group(1).split("#")[0].strip()
    return None


def from_sway_config(config: str) -> str | None:
    match = re.search(
        r"""^\s*output\s+\S+\s+(?:bg|background)\s+("[^"]+"|'[^']+'|\S+)\s+\w+""",
        config,
        re.MULTILINE,
    )
    return match.group(1).strip("'\"") if match else None


def from_waypaper(config: str) -> str | None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(config)
    except configparser.Error:
        return None
    return parser.get("Settings", "wallpaper", fallback=None)


def from_plasma(config: str) -> str | None:
    match = re.search(r"^Image=(.+)$", config, re.MULTILINE)
    return match.group(1).strip() if match else None


def from_cosmic(config: str) -> str | None:
    match = re.search(r'source:\s*Path\("([^"]+)"\)', config)
    return match.group(1) if match else None


def _processes(proc: Path = Path("/proc")) -> Iterable[list[str]]:
    """Command lines of this user's processes."""
    uid = os.getuid()
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != uid:
                continue
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        argv = [part.decode(errors="replace") for part in raw.split(b"\0") if part]
        if argv:
            yield argv


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _gsettings_wallpaper() -> str | None:
    from gi.repository import Gio

    source = Gio.SettingsSchemaSource.get_default()
    if source is None:
        return None
    schema = source.lookup("org.gnome.desktop.background", True)
    if schema is None:
        return None
    settings = Gio.Settings.new("org.gnome.desktop.background")
    key = "picture-uri"
    interface = source.lookup("org.gnome.desktop.interface", True)
    if interface is not None and interface.has_key("color-scheme"):
        scheme = Gio.Settings.new("org.gnome.desktop.interface").get_string("color-scheme")
        if scheme == "prefer-dark" and schema.has_key("picture-uri-dark"):
            key = "picture-uri-dark"
    return settings.get_string(key)


def detect(paths: Paths, env: Mapping[str, str] | None = None) -> Path | None:
    """The wallpaper currently on screen, as far as we can tell."""
    env = os.environ if env is None else env
    config = paths.config_home
    desktop = env.get("XDG_CURRENT_DESKTOP", "").lower()

    try:
        running = list(_processes())
    except OSError:
        running = []
    names = {os.path.basename(argv[0]) for argv in running}

    if names & {"swww-daemon", "awww-daemon"}:
        tool = "awww" if "awww-daemon" in names else "swww"
        try:
            output = subprocess.run(
                [tool, "query"], capture_output=True, text=True, timeout=1.0
            ).stdout
        except (OSError, subprocess.SubprocessError):
            output = ""
        if found := _image(from_swww(output)):
            return found
    for argv in running:
        if os.path.basename(argv[0]) == "swaybg":
            if found := _image(from_swaybg(argv)):
                return found
    if "hyprpaper" in names:
        if found := _image(from_hyprpaper(_read(config / "hypr" / "hyprpaper.conf"))):
            return found
    if found := _image(from_waypaper(_read(config / "waypaper" / "config.ini"))):
        return found
    if env.get("SWAYSOCK"):
        if found := _image(from_sway_config(_read(config / "sway" / "config"))):
            return found
    if "kde" in desktop:
        plasma = config / "plasma-org.kde.plasma.desktop-appletsrc"
        if found := _image(from_plasma(_read(plasma))):
            return found
    if "cosmic" in desktop:
        cosmic = config / "cosmic" / "com.system76.CosmicBackground" / "v1" / "all"
        if found := _image(from_cosmic(_read(cosmic))):
            return found
    if any(name in desktop for name in ("gnome", "unity", "budgie", "pantheon")):
        try:
            if found := _image(_gsettings_wallpaper()):
                return found
        except Exception as exc:  # a broken schema must not stop the launcher
            log(f"Could not read the desktop wallpaper setting: {exc}")

    for suffix in IMAGE_SUFFIXES:
        if found := _image(str(paths.backgrounds_dir / f"default{suffix}")):
            return found
    return None


def blurred(source: Path, radius: float, cache_dir: Path) -> Path:
    """A blurred (and cached) copy of ``source``; ``source`` itself if not needed."""
    if radius <= 0.1:
        return source
    stat = source.stat()
    key = f"{source.resolve()}|{stat.st_mtime_ns}|{stat.st_size}|{radius:.1f}"
    target = cache_dir / f"bg_{hashlib.sha256(key.encode()).hexdigest()[:20]}.png"
    if target.is_file():
        return target
    cache_dir.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".tmp.png")
    try:
        _blur_with_pillow(source, radius, partial)
    except ImportError:
        _blur_with_pixbuf(source, radius, partial)
    partial.replace(target)
    # One blurred image is in use at a time; drop older ones.
    for old in cache_dir.glob("bg_*"):
        if old != target:
            old.unlink(missing_ok=True)
    return target


def _blur_with_pillow(source: Path, radius: float, target: Path) -> None:
    from PIL import Image, ImageFilter, ImageOps

    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
    # ``radius`` is meant for a 1920-pixel-wide picture.
    width = min(image.width, _WORK_SIZE)
    height = max(1, round(image.height * width / image.width))
    image = image.resize((width, height), Image.Resampling.BILINEAR)
    image = image.filter(ImageFilter.GaussianBlur(radius * width / 1920))
    image.save(target, format="PNG")


def _blur_with_pixbuf(source: Path, radius: float, target: Path) -> None:
    from gi.repository import GdkPixbuf

    image = GdkPixbuf.Pixbuf.new_from_file_at_size(str(source), _WORK_SIZE, _WORK_SIZE)
    small = max(8, round(1920 / max(8.0, radius * 2)))
    height = max(1, round(image.get_height() * small / image.get_width()))
    tiny = image.scale_simple(small, height, GdkPixbuf.InterpType.BILINEAR)
    full = tiny.scale_simple(image.get_width(), image.get_height(), GdkPixbuf.InterpType.BILINEAR)
    full.savev(str(target), "png", [], [])
