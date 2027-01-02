"""XDG locations used by Launchpad."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

SYSTEM_DATA_DIR = Path("/usr/share/launchpad-l")


def _xdg(env: Mapping[str, str], var: str, fallback: Path) -> Path:
    raw = env.get(var, "")
    return Path(raw) if os.path.isabs(raw) else fallback


def expand_path(raw: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(raw)))


@dataclass(frozen=True)
class Paths:
    config_home: Path
    cache_home: Path
    data_home: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Paths":
        env = os.environ if env is None else env
        home = Path(env.get("HOME") or Path.home())
        return cls(
            config_home=_xdg(env, "XDG_CONFIG_HOME", home / ".config"),
            cache_home=_xdg(env, "XDG_CACHE_HOME", home / ".cache"),
            data_home=_xdg(env, "XDG_DATA_HOME", home / ".local" / "share"),
        )

    @property
    def config_dir(self) -> Path:
        return self.config_home / "launchpad"

    @property
    def cache_dir(self) -> Path:
        return self.cache_home / "launchpad"

    @property
    def config_file(self) -> Path:
        return self.config_dir / "config.json"

    @property
    def style_file(self) -> Path:
        return self.config_dir / "style.css"

    @property
    def layout_file(self) -> Path:
        return self.config_dir / "layout.json"

    @property
    def backgrounds_dir(self) -> Path:
        return self.config_dir / "backgrounds"

    @property
    def usage_file(self) -> Path:
        return self.data_home / "launchpad" / "usage.json"
