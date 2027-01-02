"""User configuration: defaults, validation and migration from version 1."""

from __future__ import annotations

import copy
import shutil
from typing import Any

from .paths import SYSTEM_DATA_DIR, Paths
from .storage import log, read_json, write_json

CONFIG_VERSION = 2
BACKGROUND_MODES = ("wallpaper", "solid", "gradient", "image")
SORT_MODES = ("manual", "frecency")

WALLPAPER_BACKGROUND: dict[str, Any] = {
    "mode": "wallpaper",
    "value": "",
    "blur_radius": 36,
    "overlay_opacity": 0.3,
}

DEFAULT_PRESETS: list[dict[str, Any]] = [
    {"name": "Blurred Wallpaper", **WALLPAPER_BACKGROUND},
    {
        "name": "Obsidian Glass",
        "mode": "solid",
        "value": "rgba(22, 24, 34, 0.72)",
        "blur_radius": 0,
        "overlay_opacity": 0.0,
    },
    {
        "name": "Lavender Mist",
        "mode": "gradient",
        "value": "linear-gradient(135deg, rgba(30, 30, 46, 0.88) 0%, "
        "rgba(49, 50, 68, 0.84) 50%, rgba(69, 71, 90, 0.82) 100%)",
        "blur_radius": 0,
        "overlay_opacity": 0.08,
    },
    {
        "name": "Tahoe Wallpaper",
        "mode": "image",
        "value": "~/.config/launchpad/backgrounds/default.jpg",
        "blur_radius": 18,
        "overlay_opacity": 0.42,
    },
]

DEFAULTS: dict[str, Any] = {
    "config_version": CONFIG_VERSION,
    "grid_columns": 7,
    "grid_rows": 5,
    "icon_size": 0,
    "corner_radius": 22,
    "animation_duration_ms": 260,
    "background": WALLPAPER_BACKGROUND,
    "presets": DEFAULT_PRESETS,
    "font_family": "Inter",
    "sort_mode": "manual",
    "fullscreen": True,
    "close_on_focus_loss": True,
    "show_menu_button": True,
    "switch_to_running": True,
}

# Values written by 1.x. A key still holding its old default is treated as
# "never customised" and picks up the new default.
_V1_DEFAULTS: dict[str, Any] = {
    "grid_columns": 6,
    "grid_rows": 4,
    "icon_size": 56,
    "corner_radius": 22,
    "animation_duration_ms": 240,
    "background": {
        "mode": "solid",
        "value": "rgba(22, 24, 34, 0.72)",
        "blur_radius": 0.0,
        "overlay_opacity": 0.0,
    },
    "font_family": "Inter",
    "sort_mode": "alpha",
    "fullscreen": False,
    "close_on_focus_loss": True,
}
_V1_PRESET_NAMES = ["Obsidian Glass", "Lavender Mist", "Tahoe Wallpaper"]


def needs_migration(raw: dict[str, Any]) -> bool:
    version = raw.get("config_version")
    return not isinstance(version, int) or version < CONFIG_VERSION


def migrate(raw: dict[str, Any]) -> dict[str, Any]:
    """Upgrade a 1.x configuration, keeping only values the user changed."""
    out = {k: v for k, v in raw.items() if not (k in _V1_DEFAULTS and v == _V1_DEFAULTS[k])}
    presets = out.get("presets")
    if isinstance(presets, list):
        names = [p.get("name") for p in presets if isinstance(p, dict)]
        if names == _V1_PRESET_NAMES:
            del out["presets"]
    out["config_version"] = CONFIG_VERSION
    return out


def _number(value: Any, default: float, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return default
    return max(low, min(high, value))


def sanitize_background(raw: Any) -> dict[str, Any]:
    bg = raw if isinstance(raw, dict) else {}
    mode = str(bg.get("mode", "")).lower()
    if mode not in BACKGROUND_MODES:
        return dict(WALLPAPER_BACKGROUND)
    default_blur = WALLPAPER_BACKGROUND["blur_radius"] if mode == "wallpaper" else 0
    return {
        "mode": mode,
        # Keep CSS values inside a single declaration.
        "value": str(bg.get("value", "")).strip().rstrip(";").replace("{", "").replace("}", ""),
        "blur_radius": _number(bg.get("blur_radius"), default_blur, 0, 200),
        "overlay_opacity": _number(bg.get("overlay_opacity"), 0.0, 0.0, 1.0),
    }


def sanitize(raw: dict[str, Any]) -> dict[str, Any]:
    """Merge ``raw`` over the defaults, replacing unusable values."""
    cfg = copy.deepcopy(DEFAULTS)
    cfg.update({k: v for k, v in raw.items() if k not in DEFAULTS})

    for key, low, high in (
        ("grid_columns", 2, 12),
        ("grid_rows", 1, 10),
        ("corner_radius", 0, 64),
        ("animation_duration_ms", 0, 2000),
    ):
        cfg[key] = int(_number(raw.get(key), cfg[key], low, high))

    icon = int(_number(raw.get("icon_size"), 0, 0, 256))
    cfg["icon_size"] = max(32, icon) if icon else 0

    for key in ("fullscreen", "close_on_focus_loss", "show_menu_button", "switch_to_running"):
        if isinstance(raw.get(key), bool):
            cfg[key] = raw[key]

    font = str(raw.get("font_family", cfg["font_family"]))
    cfg["font_family"] = "".join(c for c in font if c not in '"\\;{}\n').strip() or "Inter"

    sort_mode = str(raw.get("sort_mode", "manual")).lower()
    cfg["sort_mode"] = sort_mode if sort_mode in SORT_MODES else "manual"

    if "background" in raw:
        cfg["background"] = sanitize_background(raw["background"])

    presets = raw.get("presets")
    if isinstance(presets, list):
        valid = [
            {"name": str(p.get("name") or "Preset"), **sanitize_background(p)}
            for p in presets
            if isinstance(p, dict)
        ]
        if valid:
            cfg["presets"] = valid
    cfg["config_version"] = CONFIG_VERSION
    return cfg


class Config:
    """The user's config.json plus the effective (validated) values."""

    def __init__(self, paths: Paths) -> None:
        self.paths = paths
        self._user: dict[str, Any] = {}
        self.data: dict[str, Any] = sanitize({})

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def load(self) -> None:
        path = self.paths.config_file
        raw = read_json(path)
        if raw is None:
            system = SYSTEM_DATA_DIR / "config.json"
            raw = (read_json(system) if system.is_file() else None) or copy.deepcopy(DEFAULTS)
            if not path.exists():
                write_json(path, raw)
        if needs_migration(raw):
            backup = path.with_name("config.json.v1.bak")
            try:
                if path.is_file() and not backup.exists():
                    shutil.copy2(path, backup)
            except OSError as exc:
                log(f"Could not back up config.json: {exc}")
            raw = migrate(raw)
            write_json(path, raw)
        self._user = raw
        self.data = sanitize(raw)

    def set(self, key: str, value: Any) -> None:
        """Change one setting and persist it, leaving the other keys as written."""
        self._user[key] = value
        self._user.setdefault("config_version", CONFIG_VERSION)
        self.data = sanitize(self._user)
        write_json(self.paths.config_file, self._user)

    def next_preset(self) -> dict[str, Any]:
        """Switch to the preset following the current background and return it."""
        presets = self.data["presets"]
        current = self.preset_index()
        preset = presets[(current + 1) % len(presets)]
        self.apply_preset(preset)
        return preset

    def preset_index(self) -> int:
        background = self.data["background"]
        for index, preset in enumerate(self.data["presets"]):
            if preset["mode"] == background["mode"] and preset["value"] == background["value"]:
                return index
        return -1

    def apply_preset(self, preset: dict[str, Any]) -> None:
        self.set("background", {k: v for k, v in preset.items() if k != "name"})
