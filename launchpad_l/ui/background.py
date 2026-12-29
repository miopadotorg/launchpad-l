"""The layer behind the icons: blurred wallpaper, colour or gradient, and scrim."""

from __future__ import annotations

import threading

from gi.repository import GLib, Gtk

from .. import wallpaper
from ..paths import Paths, expand_path
from ..storage import log
from .style import load_css

FALLBACK_COLOR = "rgba(20, 22, 30, 0.86)"


class Background(Gtk.Overlay):
    def __init__(self, paths: Paths) -> None:
        super().__init__()
        self.paths = paths
        self.set_can_target(False)
        self.fill = Gtk.Box(hexpand=True, vexpand=True)
        self.fill.add_css_class("lp-bg-fill")
        self.set_child(self.fill)
        self.picture = Gtk.Picture(can_shrink=True)
        self.picture.set_content_fit(Gtk.ContentFit.COVER)
        self.picture.set_visible(False)
        self.add_overlay(self.picture)
        self.scrim = Gtk.Box()
        self.scrim.add_css_class("lp-scrim")
        self.add_overlay(self.scrim)
        self.css = Gtk.CssProvider()
        self._request = 0
        self._shown: str | None = None

    def apply(self, background: dict) -> None:
        """Show ``background`` (a sanitised config entry). Cheap to repeat."""
        mode, value = background["mode"], background["value"]
        self._request += 1
        fill = FALLBACK_COLOR
        if mode in ("solid", "gradient") and value:
            fill = value
        load_css(
            self.css,
            f".lp-bg-fill {{ background: {fill}; }}\n"
            f".lp-scrim {{ background: rgba(0, 0, 0, {background['overlay_opacity']:.3f}); }}\n",
        )
        if mode not in ("wallpaper", "image"):
            self._set_picture(None)
            return
        threading.Thread(
            target=self._prepare,
            args=(self._request, mode, value, background["blur_radius"]),
            daemon=True,
        ).start()

    def _prepare(self, request: int, mode: str, value: str, radius: float) -> None:
        result = None
        try:
            if mode == "image" and value:
                source = expand_path(value)
                source = source if source.is_file() else None
            else:
                source = None
            source = source or wallpaper.detect(self.paths)
            if source is not None:
                result = str(wallpaper.blurred(source, radius, self.paths.cache_dir))
        except Exception as exc:  # an unreadable picture must not break the launcher
            log(f"Could not prepare the background: {exc}")
        GLib.idle_add(self._ready, request, result)

    def _ready(self, request: int, path: str | None) -> bool:
        if request == self._request:
            self._set_picture(path)
        return False

    def _set_picture(self, path: str | None) -> None:
        if path != self._shown:
            self._shown = path
            self.picture.set_filename(path)
        self.picture.set_visible(path is not None)
        self.fill.set_opacity(0.0 if path else 1.0)
