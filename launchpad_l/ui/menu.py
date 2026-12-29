"""A small context menu."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from gi.repository import Gdk, GLib, Gtk


@dataclass
class Item:
    label: str
    action: Callable[[], None]
    checked: bool | None = None
    danger: bool = False


@dataclass
class Header:
    label: str


SEPARATOR = None


def popup(
    parent: Gtk.Widget,
    x: float,
    y: float,
    items: list,
    on_closed: Callable[[Gtk.Popover], None],
) -> Gtk.Popover:
    popover = Gtk.Popover()
    popover.add_css_class("lp-menu")
    popover.set_has_arrow(False)
    popover.set_parent(parent)
    rect = Gdk.Rectangle()
    rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
    popover.set_pointing_to(rect)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    for item in items:
        if item is SEPARATOR:
            box.append(Gtk.Separator())
        elif isinstance(item, Header):
            label = Gtk.Label(label=item.label, xalign=0)
            label.add_css_class("lp-menu-header")
            box.append(label)
        else:
            text = item.label
            if item.checked is not None:
                text = ("✓  " if item.checked else "     ") + text
            button = Gtk.Button()
            button.set_child(Gtk.Label(label=text, xalign=0))
            button.add_css_class("lp-menu-item")
            if item.danger:
                button.add_css_class("danger")

            def activate(_button, action=item.action) -> None:
                popover.popdown()
                action()

            button.connect("clicked", activate)
            box.append(button)

    scroller = Gtk.ScrolledWindow(
        hscrollbar_policy=Gtk.PolicyType.NEVER,
        propagate_natural_height=True,
        propagate_natural_width=True,
        max_content_height=max(240, parent.get_height() - 80),
    )
    scroller.set_child(box)
    popover.set_child(scroller)

    def closed(pop: Gtk.Popover) -> None:
        on_closed(pop)
        GLib.idle_add(lambda: pop.unparent() and False)

    popover.connect("closed", closed)
    popover.popup()
    return popover
