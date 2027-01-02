"""The row under the search field: an answer, and things apps can do."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from gi.repository import Gtk, Pango

from .tile import icon_image


@dataclass
class Quick:
    label: str
    run: Callable[[], None]
    icon: str = ""
    hint: str = ""
    answer: bool = False


class QuickRow(Gtk.Box):
    def __init__(self) -> None:
        super().__init__(halign=Gtk.Align.CENTER, visible=False)
        self.add_css_class("lp-quick")
        self.items: list[Quick] = []
        self.selected: int | None = None
        self._buttons: list[Gtk.Button] = []

    def set_items(self, items: list[Quick]) -> None:
        for button in self._buttons:
            self.remove(button)
        self._buttons = []
        self.items = items
        self.selected = None
        for item in items:
            content = Gtk.Box(spacing=7)
            if item.icon:
                content.append(icon_image(item.icon, 18))
            content.append(
                Gtk.Label(label=item.label, ellipsize=Pango.EllipsizeMode.END, max_width_chars=34)
            )
            if item.hint:
                hint = Gtk.Label(label=item.hint)
                hint.add_css_class("lp-quick-hint")
                content.append(hint)
            button = Gtk.Button(child=content)
            button.add_css_class("lp-quick-item")
            if item.answer:
                button.add_css_class("answer")
            button.set_focus_on_click(False)
            button.set_focusable(False)
            button.update_property([Gtk.AccessibleProperty.LABEL], [item.label])
            button.connect("clicked", lambda _b, run=item.run: run())
            self.append(button)
            self._buttons.append(button)
        self.set_visible(bool(items))

    def select(self, index: int | None) -> None:
        if index is not None:
            index = max(0, min(index, len(self.items) - 1)) if self.items else None
        self.selected = index
        for number, button in enumerate(self._buttons):
            if number == index:
                button.add_css_class("selected")
            else:
                button.remove_css_class("selected")

    def activate_selected(self) -> bool:
        if self.selected is None:
            return False
        self.items[self.selected].run()
        return True
