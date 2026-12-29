"""One icon with its label: an application or a folder."""

from __future__ import annotations

import os
from collections.abc import Callable

from gi.repository import Gio, Gtk, Pango

from ..geometry import LABEL_GAP
from ..model import is_folder

FALLBACK_ICONS = ("application-x-executable", "application-x-generic")
_IMAGE_SUFFIXES = (".png", ".svg", ".xpm", ".jpg", ".webp")


def icon_image(name: str, size: int) -> Gtk.Image:
    """An image for a desktop entry's Icon value (theme name or file path)."""
    image = Gtk.Image()
    image.set_pixel_size(size)
    if name and os.path.isabs(name) and os.path.isfile(name):
        image.set_from_file(name)
        return image
    names = list(FALLBACK_ICONS)
    if name:
        stem, suffix = os.path.splitext(name)
        names.insert(0, stem if suffix.lower() in _IMAGE_SUFFIXES else name)
    image.set_from_gicon(Gio.ThemedIcon.new_from_names(names))
    return image


def folder_icon(icons: tuple[str, ...], size: int) -> Gtk.Widget:
    """A rounded square holding a 3 x 3 preview of the folder's apps."""
    box = Gtk.Box()
    box.add_css_class("lp-folder-icon")
    box.set_size_request(size, size)
    grid = Gtk.Grid(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, hexpand=True)
    gap = max(1, round(size * 0.045))
    grid.set_row_spacing(gap)
    grid.set_column_spacing(gap)
    mini = max(6, int((size * 0.78 - 2 * gap) / 3))
    for index in range(9):
        cell = icon_image(icons[index], mini) if index < len(icons) else Gtk.Box()
        cell.set_size_request(mini, mini)
        grid.attach(cell, index % 3, index // 3, 1, 1)
    box.append(grid)
    return box


class Tile(Gtk.Box):
    def __init__(
        self,
        key: str,
        size: int,
        on_delete: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=LABEL_GAP,
            accessible_role=Gtk.AccessibleRole.BUTTON,
        )
        self.add_css_class("lp-tile")
        self.key = key
        self.size = size
        self._content: tuple | None = None

        self.wrap = Gtk.Overlay(halign=Gtk.Align.CENTER)
        self.wrap.add_css_class("lp-icon-wrap")
        self.append(self.wrap)

        self.badge: Gtk.Button | None = None
        if on_delete is not None and not is_folder(key):
            badge = Gtk.Button(icon_name="window-close-symbolic")
            badge.add_css_class("lp-delete")
            badge.set_halign(Gtk.Align.START)
            badge.set_valign(Gtk.Align.START)
            badge.set_focus_on_click(False)
            badge.set_focusable(False)
            badge.set_tooltip_text("Hide from Launchpad")
            badge.set_visible(False)
            badge.connect("clicked", lambda _button: on_delete(self.key))
            self.wrap.add_overlay(badge)
            self.badge = badge

        self.label = Gtk.Label(
            ellipsize=Pango.EllipsizeMode.END, max_width_chars=1, xalign=0.5
        )
        self.label.add_css_class("lp-label")
        self.append(self.label)

    def update(self, name: str, icon: str, folder_icons: tuple[str, ...], size: int) -> None:
        content = (icon, folder_icons, size)
        if content != self._content:
            self._content = content
            self.size = size
            if is_folder(self.key):
                self.wrap.set_child(folder_icon(folder_icons, size))
            else:
                self.wrap.set_child(icon_image(icon, size))
        if self.label.get_label() != name:
            self.label.set_label(name)
            self.update_property([Gtk.AccessibleProperty.LABEL], [name])

    def set_flag(self, css_class: str, on: bool) -> None:
        if on:
            self.add_css_class(css_class)
        else:
            self.remove_css_class(css_class)

    def set_jiggle(self, on: bool, odd: bool) -> None:
        self.set_flag("jiggle", on)
        self.set_flag("odd", on and odd)
        if self.badge is not None:
            self.badge.set_visible(on)
