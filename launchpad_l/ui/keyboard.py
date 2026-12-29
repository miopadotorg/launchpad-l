"""Keyboard: type to search, arrows to choose, Return to open, Esc to back out."""

from __future__ import annotations

from gi.repository import Gdk, GLib, Gtk

from ..model import ident, is_folder

ALT_JIGGLE_MS = 250
_ALT = (Gdk.KEY_Alt_L, Gdk.KEY_Alt_R)
_RETURN = (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter)
_ARROWS = {
    Gdk.KEY_Left: (-1, 0),
    Gdk.KEY_Right: (1, 0),
    Gdk.KEY_Up: (0, -1),
    Gdk.KEY_Down: (0, 1),
}


class Keyboard:
    def __init__(self, window) -> None:
        self.window = window
        self.navigating = False  # the user is choosing with the keyboard
        self._alt_timer = 0
        self._alt_jiggle = False

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._pressed)
        keys.connect("key-released", self._released)
        window.add_controller(keys)

    def reset(self) -> None:
        self._cancel_alt()
        self._alt_jiggle = False

    def stand_down(self) -> None:
        """The pointer took over, so the keyboard's selection box goes away."""
        if self.navigating and not self.window.query:
            self.navigating = False
            self.window.grid.set_selected(None)
            self.window.folder_view.grid.set_selected(None)

    def _cancel_alt(self) -> None:
        if self._alt_timer:
            GLib.source_remove(self._alt_timer)
            self._alt_timer = 0

    def _within(self, widget: Gtk.Widget) -> bool:
        focus = self.window.get_focus()
        return focus is not None and (focus is widget or focus.is_ancestor(widget))

    def _pressed(self, _controller, keyval: int, _code: int, state: Gdk.ModifierType) -> bool:
        window = self.window
        if not window.opened:
            return False
        if keyval in _ALT:  # holding Alt edits the layout, like Option
            if not self._alt_timer and not window.jiggle:
                self._alt_timer = GLib.timeout_add(ALT_JIGGLE_MS, self._alt_held)
            return False
        self._cancel_alt()
        if window.popover is not None:
            return False

        control = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)

        if self._within(window.folder_view.title):
            if keyval == Gdk.KEY_Escape:
                window.folder_view.revert_title()
            elif keyval in _RETURN:
                window.folder_view.commit_title()
            else:
                return False
            window.focus_search()
            return True

        if keyval == Gdk.KEY_Escape:
            self._escape()
            return True
        if keyval in _RETURN:
            self._activate()
            return True
        if control:
            return self._shortcut(keyval, shift)
        if keyval in (Gdk.KEY_Page_Up, Gdk.KEY_Page_Down):
            self._turn(-1 if keyval == Gdk.KEY_Page_Up else 1)
            return True
        if keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            self._turn(-1 if shift or keyval == Gdk.KEY_ISO_Left_Tab else 1)
            return True
        if keyval in _ARROWS:
            if shift:
                return False  # selecting text in the search field
            self._move(*_ARROWS[keyval])
            return True
        if keyval == Gdk.KEY_Delete and window.jiggle:
            key = window.active_grid.selected
            if key is not None and not is_folder(key):
                window.hide_app(key)
                return True

        if not self._within(window.search):
            # Typing always searches, wherever focus ended up.
            char = chr(Gdk.keyval_to_unicode(keyval))
            if char.isprintable():
                window.focus_search()
                window.search.set_text(window.search.get_text() + char)
                window.search.set_position(-1)
                return True
        return False

    def _released(self, _controller, keyval: int, _code: int, _state) -> None:
        if keyval in _ALT:
            self._cancel_alt()
            if self._alt_jiggle:
                self._alt_jiggle = False
                self.window.set_jiggle(False)

    def _alt_held(self) -> bool:
        self._alt_timer = 0
        self.window.set_jiggle(True)
        self._alt_jiggle = self.window.jiggle
        return False

    def _shortcut(self, keyval: int, shift: bool) -> bool:
        window = self.window
        key = Gdk.keyval_to_lower(keyval)
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
            self._turn(-1 if keyval == Gdk.KEY_Left else 1)
        elif key == Gdk.KEY_e:
            window.set_jiggle(not window.jiggle)
        elif key == Gdk.KEY_b and shift:
            window.choose_image()
        elif key == Gdk.KEY_b:
            window.next_background()
        elif key == Gdk.KEY_r:
            window.reload()
        else:
            return False
        return True

    def _escape(self) -> None:
        window = self.window
        if window.pointer.drag is not None:
            window.pointer.cancel()
        elif window.folder_view.is_open:
            window.close_folder()
        elif window.search.get_text():
            window.search.set_text("")
        elif window.jiggle:
            window.set_jiggle(False)
        else:
            window.dismiss()

    def _turn(self, step: int) -> None:
        grid = self.window.active_grid
        grid.set_selected(None)
        grid.go_to(grid.page + step)

    def _activate(self) -> None:
        window = self.window
        grid = window.active_grid
        key = grid.selected
        if key not in grid.current_items():
            self._move(0, 0)
        elif is_folder(key):
            window.open_folder(ident(key))
            items = window.folder_view.grid.current_items()
            if items:
                window.folder_view.grid.set_selected(items[0])
        else:
            window.launch(ident(key))

    def _move(self, dx: int, dy: int) -> None:
        """Move the selection; the first key press only shows it."""
        grid = self.window.active_grid
        items = grid.current_items()
        if not items:
            return
        self.navigating = True
        if grid.selected not in items:
            grid.set_selected(items[0])
            return
        page, index = grid.page, items.index(grid.selected)
        if dx:
            index += dx
            if index < 0:
                if page == 0:
                    return
                page -= 1
                index = len(grid.pages[page]) - 1
            elif index >= len(items):
                if page + 1 >= len(grid.pages):
                    return
                page += 1
                index = 0
        elif dy:
            target = index + dy * grid.cols
            if target < 0:
                return
            if target >= len(items):
                if (len(items) - 1) // grid.cols == index // grid.cols:
                    return
                target = len(items) - 1
            index = target
        if page != grid.page:
            grid.go_to(page)
        grid.set_selected(grid.pages[page][index])
