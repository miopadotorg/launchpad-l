"""The three CSS layers: built-in look, settings from config.json, user overrides."""

from __future__ import annotations

import hashlib
from pathlib import Path

from gi.repository import Gdk, Gtk

from ..paths import Paths
from ..storage import log, write_text_atomic

BASE_CSS = Path(__file__).resolve().parent.parent / "style.css"

USER_STUB = """\
/* Your overrides for Launchpad. Saved changes apply immediately.
 *
 * Useful selectors: .lp-window  .lp-scrim  .lp-search  .lp-tile  .lp-label
 * .lp-folder-icon  .lp-folder-panel  .lp-folder-title  .lp-dot  .lp-menu
 *
 * Example:
 *   .lp-label { font-size: 14px; }
 */
"""

# style.css files shipped by 1.x. An untouched copy holds no user changes and
# would fight the new design, so it is set aside.
_V1_STYLE_HASHES = frozenset(
    {
        "f599d6b3cfa2fb3ba4277fb74c8baa77d087f0d42ab4b05bfaddec66a9ed6827",
        "730e5630153ac96c6794d2268ffb336c601ce688473bfd95a6dd3e49bd7a95f7",
        "97c334b6e96e18ada579780b6d91e4bb8b843c5efc4de9727b37aa9c34f36d53",
    }
)


def load_css(provider: Gtk.CssProvider, css: str) -> None:
    if hasattr(provider, "load_from_string"):  # GTK 4.12+
        provider.load_from_string(css)
    else:
        provider.load_from_data(css.encode())


class StyleManager:
    def __init__(self, paths: Paths, background: Gtk.CssProvider) -> None:
        self.paths = paths
        base = Gtk.CssProvider()
        base.load_from_path(str(BASE_CSS))
        self.settings = Gtk.CssProvider()
        self.user = Gtk.CssProvider()
        self.user.connect("parsing-error", self._report)

        display = Gdk.Display.get_default()
        application = Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        for provider, priority in (
            (base, application),
            (self.settings, application + 1),
            (background, application + 1),
            (self.user, Gtk.STYLE_PROVIDER_PRIORITY_USER),
        ):
            Gtk.StyleContext.add_provider_for_display(display, provider, priority)
        self._prepare_user_file()
        self.load_user()

    def _report(self, _provider, section, error) -> None:
        line = section.get_start_location().lines + 1
        log(f"style.css line {line}: {error.message}")

    def _prepare_user_file(self) -> None:
        path = self.paths.style_file
        try:
            if path.is_file():
                if hashlib.sha256(path.read_bytes()).hexdigest() not in _V1_STYLE_HASHES:
                    return
                path.replace(path.with_name("style.v1.css.bak"))
            write_text_atomic(path, USER_STUB)
        except OSError as exc:
            log(f"Could not prepare style.css: {exc}")

    def load_user(self) -> None:
        try:
            css = self.paths.style_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            css = ""
        load_css(self.user, css)

    def apply_config(self, cfg) -> None:
        duration = cfg["animation_duration_ms"]
        load_css(
            self.settings,
            f"""
.lp-window {{ font-family: "{cfg['font_family']}", "Cantarell", sans-serif; }}
.lp-window.card .lp-root {{ border-radius: {cfg['corner_radius']}px; }}
.lp-content, .lp-background, .lp-tile.launching .lp-icon-wrap {{
  transition-duration: {duration}ms;
}}
""",
        )
