"""The list of keyboard shortcuts (F1)."""

from __future__ import annotations

from collections.abc import Callable

from gi.repository import Gdk, GLib, Gtk

SHORTCUTS = (
    ("Find", (
        ("Type", "Search apps, actions, sums, units"),
        ("↑ from the top row", "Reach the answer and actions"),
        ("Enter", "Open, or switch to the open window"),
        ("Ctrl+Enter", "Always open a new window"),
        ("Ctrl+1 … 9", "Open that app on the page"),
        ("Ctrl+← →  or  Tab", "Change page"),
    )),
    ("Arrange", (
        ("Ctrl+E, or hold Alt", "Edit mode"),
        ("Ctrl+click, or Space", "Select several apps"),
        ("Ctrl+Shift+arrows", "Move the selected icon"),
        ("Delete", "Hide (in edit mode)"),
        ("Ctrl+Z", "Undo"),
        ("Ctrl+Shift+Z", "Redo"),
    )),
    ("Launchpad", (
        ("Ctrl+B", "Next background"),
        ("Ctrl+Shift+B", "Choose a picture"),
        ("Ctrl+R", "Reload"),
        ("Esc", "Back, then close"),
    )),
)


def popup(parent: Gtk.Widget, on_closed: Callable[[Gtk.Popover], None]) -> Gtk.Popover:
    grid = Gtk.Grid(column_spacing=22, row_spacing=7)
    grid.add_css_class("lp-shortcuts")
    row = 0
    for title, entries in SHORTCUTS:
        header = Gtk.Label(label=title, xalign=0)
        header.add_css_class("lp-menu-header")
        grid.attach(header, 0, row, 2, 1)
        row += 1
        for keys, meaning in entries:
            combo = Gtk.Label(label=keys, xalign=0)
            combo.add_css_class("lp-keys")
            grid.attach(combo, 0, row, 1, 1)
            grid.attach(Gtk.Label(label=meaning, xalign=0), 1, row, 1, 1)
            row += 1

    popover = Gtk.Popover(has_arrow=False, child=grid)
    popover.add_css_class("lp-menu")
    popover.set_parent(parent)
    height = grid.measure(Gtk.Orientation.VERTICAL, -1)[1]
    rect = Gdk.Rectangle()
    rect.x, rect.width, rect.height = parent.get_width() // 2, 1, 1
    rect.y = max(0, (parent.get_height() - height) // 2 - 20)
    popover.set_pointing_to(rect)

    def closed(pop: Gtk.Popover) -> None:
        on_closed(pop)
        GLib.idle_add(lambda: pop.unparent() and False)

    popover.connect("closed", closed)
    popover.popup()
    return popover
