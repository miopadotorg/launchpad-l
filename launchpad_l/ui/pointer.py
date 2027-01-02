"""Mouse, touch and scroll: click, long press, drag and drop, swipe."""

from __future__ import annotations

from dataclasses import dataclass

from gi.repository import Gdk, GLib, Gtk

from ..geometry import drop_intent
from ..model import Pages, folder_name, gathered, ident, is_folder, moved
from .grid import PagedGrid
from .tile import Tile

DRAG_THRESHOLD = 8
LONG_PRESS_MS = 500
INTENT_MS = 120  # dwell before icons move aside or a folder is offered
EDGE_PX = 60
EDGE_MS = 650  # dwell at a screen edge before the page turns
LEAVE_FOLDER_MS = 300
TOUCHPAD_GAIN = 1.6


@dataclass
class Press:
    x: float
    y: float
    key: str | None
    area: str  # "grid", "folder" or "outside" an open folder
    extend: bool = False  # Ctrl was held: add to the selection
    mode: str = "pressed"  # then "drag", "swipe" or "ignored"


@dataclass
class Drag:
    key: str
    offset: tuple[float, float]  # pointer position within the ghost
    ghost: Tile
    grid: PagedGrid
    folder_id: str | None
    base: Pages  # the pages when the drag (re)started
    pages: Pages  # the same with the dragged icon where it would land
    intent: tuple | None = None
    halo: str | None = None  # item currently offered as a folder target
    others: tuple[str, ...] = ()  # further selected icons coming along


class Pointer:
    def __init__(self, window) -> None:
        self.window = window
        self.press: Press | None = None
        self.drag: Drag | None = None
        self._timers: dict[str, int] = {}
        self._edge = 0
        self._last = (0.0, 0.0)
        self._samples: list[tuple[int, float]] = []
        self._scrolled = 0.0
        self._wheel_at = 0

        root = window.root
        self.gesture = Gtk.GestureDrag(button=1)
        self.gesture.connect("drag-begin", self._begin)
        self.gesture.connect("drag-update", self._update)
        self.gesture.connect("drag-end", self._end)
        self.gesture.connect("cancel", lambda *_: self.cancel())
        root.add_controller(self.gesture)

        context = Gtk.GestureClick(button=3)
        context.connect("pressed", self._context)
        root.add_controller(context)

        middle = Gtk.GestureClick(button=2)
        middle.connect("released", self._middle)
        root.add_controller(middle)

        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.connect("scroll", self._scroll)
        scroll.connect("scroll-begin", lambda _c: self._scroll_reset())
        scroll.connect("scroll-end", lambda _c: self._settle())
        root.add_controller(scroll)

    @property
    def busy(self) -> bool:
        return self.press is not None and self.press.mode in ("drag", "swipe")

    # ---- timers ------------------------------------------------------

    def _start(self, name: str, ms: int, callback) -> None:
        if name in self._timers:
            return

        def run() -> bool:
            again = bool(callback())
            if not again:
                self._timers.pop(name, None)
            return again

        self._timers[name] = GLib.timeout_add(ms, run)

    def _stop(self, *names: str) -> None:
        for name in names or tuple(self._timers):
            source = self._timers.pop(name, 0)
            if source:
                GLib.source_remove(source)

    # ---- hit testing -------------------------------------------------

    def _on_control(self, gesture: Gtk.Gesture, x: float, y: float) -> bool:
        """True for events that belong to a button, text field or menu."""
        event = gesture.get_current_event()
        if event is not None and event.get_surface() != self.window.get_surface():
            return True
        widget = self.window.root.pick(x, y, Gtk.PickFlags.DEFAULT)
        while widget is not None and widget is not self.window.root:
            if isinstance(widget, (Gtk.Button, Gtk.Entry, Gtk.Popover)):
                return True
            widget = widget.get_parent()
        return False

    def _hit(self, x: float, y: float) -> tuple[str, PagedGrid | None, str | None]:
        window = self.window
        view = window.folder_view
        if view.is_open:
            if not view.panel_contains(x, y, window.root):
                return ("outside", None, None)
            area, grid = "folder", view.grid
        else:
            area, grid = "grid", window.grid
        gx, gy = window.translate(window.root, grid, x, y)
        inside = 0 <= gx < grid.get_width() and 0 <= gy < grid.get_height()
        return (area, grid, grid.key_at(gx, gy) if inside else None)

    # ---- the left button ---------------------------------------------

    def _begin(self, gesture: Gtk.GestureDrag, x: float, y: float) -> None:
        if not self.window.opened or self._on_control(gesture, x, y):
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        self.cancel()
        self.window.keyboard.stand_down()
        area, grid, key = self._hit(x, y)
        control = gesture.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK
        self.press = Press(x, y, key, area, bool(control))
        self._last = (x, y)
        self._samples = [(GLib.get_monotonic_time(), 0.0)]
        if key is not None:
            grid.tiles[key].add_css_class("pressed")
            if not self.window.query:
                self._start("hold", LONG_PRESS_MS, self._held)

    def _unpress(self) -> None:
        window = self.window
        for grid in (window.grid, window.folder_view.grid):
            for tile in grid.tiles.values():
                tile.remove_css_class("pressed")

    def _update(self, gesture: Gtk.GestureDrag, dx: float, dy: float) -> None:
        press = self.press
        if press is None:
            return
        x, y = press.x + dx, press.y + dy
        if press.mode == "pressed" and dx * dx + dy * dy > DRAG_THRESHOLD**2:
            self._stop("hold")
            self._unpress()
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            if press.key is not None and self._lift():
                press.mode = "drag"
            else:
                press.mode = "ignored" if press.area == "outside" else "swipe"
        if press.mode == "drag":
            self._motion(x, y)
        elif press.mode == "swipe":
            self._sample(dx)
            self.window.active_grid.drag_by(dx)

    def _end(self, _gesture: Gtk.GestureDrag, dx: float, dy: float) -> None:
        press = self.press
        if press is None:
            return
        self._stop("hold")
        self._unpress()
        if press.mode == "drag":
            self._drop(press.x + dx, press.y + dy)
        elif press.mode == "swipe":
            self.window.active_grid.release_swipe(dx, self._velocity())
        self.press = None
        if press.mode == "pressed":
            self._click(press)

    def _click(self, press: Press) -> None:
        window = self.window
        if press.area == "outside":
            window.close_folder()
        elif press.key is None:
            if press.area == "grid" and window.jiggle:
                window.set_jiggle(False)
            elif press.area == "grid" and window.config["fullscreen"]:
                window.dismiss()
            window.focus_search()
        elif is_folder(press.key):
            window.open_folder(ident(press.key))
        elif window.jiggle or (press.extend and not window.query):
            if press.area == "grid":
                window.toggle_mark(press.key)
        else:
            window.activate(ident(press.key))

    def _held(self) -> bool:
        press = self.press
        if press is not None and press.mode == "pressed":
            self.window.set_jiggle(True)
            self._unpress()
            if self._lift():
                press.mode = "drag"
                self.gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        return False

    def cancel(self) -> None:
        """Abandon whatever the pointer is doing, leaving the layout alone."""
        press, self.press = self.press, None
        self._unpress()
        if self.drag is not None:
            self._finish(commit=False)
        elif press is not None and press.mode == "swipe":
            grid = self.window.active_grid
            grid.go_to(grid.page)
        self._stop()

    # ---- drag and drop -----------------------------------------------

    def _lift(self) -> bool:
        window, press = self.window, self.press
        if window.query or press is None or press.key is None:
            return False
        folder_id = window.folder_view.folder_id if press.area == "folder" else None
        if folder_id is None:
            window.materialize_sort()
        grid = window.folder_view.grid if folder_id else window.grid
        if press.key not in grid.tiles or grid.metrics is None:
            return False
        x, y = window.translate(grid, window.root, *grid.tile_position(press.key))
        ghost = Tile(press.key, grid.metrics.icon)
        ghost.update(window.describe(press.key), grid.metrics.icon)
        ghost.add_css_class("dragging")
        ghost.set_size_request(grid.metrics.tile_w, grid.metrics.tile_h)
        window.drag_layer.put(ghost, x, y)
        others: tuple[str, ...] = ()
        if folder_id is None and press.key in grid.marked:
            others = tuple(k for k in grid.marked if k != press.key)
        if others:
            ghost.set_count(len(others) + 1)
        pages = [[k for k in page if k not in others] for page in grid.pages]
        self.drag = Drag(
            key=press.key,
            offset=(press.x - x, press.y - y),
            ghost=ghost,
            grid=grid,
            folder_id=folder_id,
            base=pages,
            pages=[list(page) for page in pages],
            others=others,
        )
        self._edge = 0
        grid.set_dragged(press.key)
        if others:
            grid.set_pages(pages)
        return True

    def _motion(self, x: float, y: float) -> None:
        window, drag = self.window, self.drag
        if drag is None:
            return
        self._last = (x, y)
        window.drag_layer.move(drag.ghost, x - drag.offset[0], y - drag.offset[1])

        if drag.folder_id is not None:
            if window.folder_view.panel_contains(x, y, window.root):
                self._stop("leave")
            else:
                self._stop("edge")
                self._edge = 0
                self._set_intent(None)
                self._start("leave", LEAVE_FOLDER_MS, self._leave_folder)
                return

        grid = drag.grid
        if grid.metrics is None:
            return
        gx, gy = window.translate(window.root, grid, x, y)
        edge = -1 if gx < EDGE_PX else 1 if gx > grid.get_width() - EDGE_PX else 0
        if edge != self._edge:
            self._edge = edge
            self._stop("edge")
            if edge:
                self._start("edge", EDGE_MS, self._turn_page)
        if edge:
            self._set_intent(None)
            return
        can_merge = drag.folder_id is None and not is_folder(drag.key)
        self._set_intent(
            drop_intent(grid.metrics, gx, gy, grid.current_items(), drag.key, can_merge)
        )

    def _set_intent(self, intent: tuple | None) -> None:
        drag = self.drag
        if intent is not None and intent[0] == "none":
            intent = None
        if intent == drag.intent:
            return
        if drag.halo is not None and intent != ("merge", drag.halo):
            self._clear_halo()
        drag.intent = intent
        self._stop("intent")
        if intent is not None:
            self._start("intent", INTENT_MS, self._apply_intent)

    def _apply_intent(self) -> bool:
        drag = self.drag
        if drag is None or drag.intent is None:
            return False
        kind, value = drag.intent
        if kind == "move":
            self._preview(value)
        elif value in drag.grid.tiles:
            drag.grid.tiles[value].add_css_class("merge-target")
            drag.halo = value
        return False

    def _clear_halo(self) -> None:
        drag = self.drag
        if drag.halo in drag.grid.tiles:
            drag.grid.tiles[drag.halo].remove_css_class("merge-target")
        drag.halo = None

    def _preview(self, index: int) -> None:
        drag = self.drag
        grid = drag.grid
        drag.pages = moved(drag.base, drag.key, grid.page, index, grid.cols * grid.rows)
        grid.set_pages(drag.pages)

    def _turn_page(self) -> bool:
        drag = self.drag
        if drag is None or not self._edge:
            return False
        grid = drag.grid
        target = grid.page + self._edge
        if target < 0:
            return True
        if target >= len(grid.pages):
            # Offer a fresh page, unless the last holds only the dragged icon.
            if drag.folder_id or all(k == drag.key for k in grid.pages[-1]):
                return True
            drag.base.append([])
            drag.pages.append([])
            grid.set_pages(drag.pages)
        drag.intent = None
        grid.go_to(target)
        return True  # keep turning while the pointer stays at the edge

    def _leave_folder(self) -> bool:
        window, drag = self.window, self.drag
        if drag is None or drag.folder_id is None:
            return False
        window.folder_view.hide_for_drag()
        window.content.remove_css_class("folder-open")
        window.materialize_sort()
        window.layout.remove_from_folder(ident(drag.key), window.capacity)
        window.save_layout()
        drag.folder_id = None
        drag.grid = window.grid
        drag.intent = None
        window.grid.set_dragged(drag.key)
        window.grid.set_pages(window.view_pages())
        drag.base = [list(page) for page in window.grid.pages]
        drag.pages = [list(page) for page in drag.base]
        return False

    def _drop(self, x: float, y: float) -> None:
        window, drag = self.window, self.drag
        if drag is None:
            return
        if drag.folder_id is not None and not window.folder_view.panel_contains(
            x, y, window.root
        ):
            self._leave_folder()
        self._motion(x, y)
        grid = drag.grid
        merge = drag.halo if drag.intent == ("merge", drag.halo) else None
        if merge is None:
            items = grid.current_items()
            if drag.intent is not None and drag.intent[0] == "move":
                self._preview(drag.intent[1])
            elif drag.intent is not None and drag.intent[1] in items:
                # Let go before a folder was offered: take that spot instead.
                self._preview(items.index(drag.intent[1]))
            elif drag.key not in items and grid.metrics is not None:
                gx, gy = window.translate(window.root, grid, x, y)
                intent = drop_intent(grid.metrics, gx, gy, items, drag.key, False)
                if intent[0] == "move":
                    self._preview(intent[1])
        self._finish(commit=True, merge=merge)

    def _finish(self, commit: bool, merge: str | None = None) -> None:
        window, drag = self.window, self.drag
        if drag is None:
            return
        self._stop()
        self._edge = 0
        if drag.halo is not None:
            self._clear_halo()
        self.drag = None

        grid = drag.grid
        # Let the icon glide home from where it was let go.
        home = window.translate(
            window.root,
            grid,
            self._last[0] - drag.offset[0],
            self._last[1] - drag.offset[1],
        )
        grid.place(drag.key, *home)
        window.drag_layer.remove(drag.ghost)
        grid.set_dragged(None)

        page, created = grid.page, None
        if commit:
            page, created = self._commit(drag, merge)
            if drag.others:
                window.grid.set_marked([])
        window.history.record(window.layout)
        window.refresh()
        if drag.folder_id is None and page != window.grid.page:
            window.grid.go_to(page, animate=False)
        if not window.folder_view.is_open:
            window.folder_view.close_folder(animate=False)
        if created is not None:
            window.open_folder(created)

    def _commit(self, drag: Drag, merge: str | None) -> tuple[int, str | None]:
        """Write the outcome of a drag into the layout.

        Returns the page to show and the id of a folder created by the drop.
        """
        window = self.window
        layout = window.layout
        page = drag.grid.page
        created = None
        if drag.folder_id is not None:
            order = [k for p in drag.pages for k in p]
            visible = [ident(k) for k in window.folder_keys(drag.folder_id)]
            layout.reorder_in_folder(
                drag.folder_id, ident(drag.key), order.index(drag.key), visible
            )
        else:
            group = [ident(drag.key), *map(ident, drag.others)]
            pages = drag.pages
            page -= sum(1 for p in pages[:page] if not p)
            if drag.others:
                pages = gathered(pages, drag.key, drag.others, window.capacity)
            layout.pages = [list(p) for p in pages if p] or [[]]
            if merge is not None and is_folder(merge):
                for desktop_id in group:
                    layout.add_to_folder(desktop_id, ident(merge))
            elif merge is not None:
                name = folder_name(window.categories(merge), window.categories(drag.key))
                created = layout.create_folder([ident(merge), *group], name)
            window.sync_layout()
        window.save_layout()
        return (page, created)

    # ---- the right button --------------------------------------------

    def _context(self, gesture: Gtk.GestureClick, _n: int, x: float, y: float) -> None:
        if not self.window.opened or self.drag is not None:
            return
        if self._on_control(gesture, x, y):
            return
        area, _grid, key = self._hit(x, y)
        if area == "outside" or (area == "folder" and key is None):
            return
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        self.window.show_menu(x, y, key)

    def _middle(self, gesture: Gtk.GestureClick, _n: int, x: float, y: float) -> None:
        if not self.window.opened or self.drag is not None or self._on_control(gesture, x, y):
            return
        key = self._hit(x, y)[2]
        if key is not None and not is_folder(key) and not self.window.jiggle:
            self.window.activate(ident(key), new_window=True)

    # ---- swiping and scrolling ---------------------------------------

    def _sample(self, dx: float) -> None:
        now = GLib.get_monotonic_time()
        self._samples.append((now, dx))
        while len(self._samples) > 2 and now - self._samples[0][0] > 100_000:
            self._samples.pop(0)

    def _velocity(self) -> float:
        """Pixels per second over the last moments of a swipe."""
        if len(self._samples) < 2:
            return 0.0
        (t0, x0), (t1, x1) = self._samples[0], self._samples[-1]
        if GLib.get_monotonic_time() - t1 > 80_000 or t1 <= t0:
            return 0.0  # rested before letting go
        return (x1 - x0) / ((t1 - t0) / 1e6)

    def _scroll_reset(self) -> None:
        self._scrolled = 0.0
        self._samples = [(GLib.get_monotonic_time(), 0.0)]

    def _scroll(self, controller: Gtk.EventControllerScroll, dx: float, dy: float) -> bool:
        window = self.window
        if window.popover is not None or not window.opened:
            return False
        if self.drag is not None:
            return True
        grid = window.active_grid
        delta = dx if abs(dx) > abs(dy) else dy
        surface = hasattr(controller, "get_unit") and (
            controller.get_unit() == Gdk.ScrollUnit.SURFACE
        )
        if surface:  # a touchpad: follow the fingers, then settle
            self._scrolled += delta
            self._sample(-self._scrolled * TOUCHPAD_GAIN)
            grid.drag_by(-self._scrolled * TOUCHPAD_GAIN)
            self._stop("scroll")
            self._start("scroll", 180, self._settle)
        else:  # a wheel: one page per notch
            now = GLib.get_monotonic_time()
            if delta and now - self._wheel_at > 220_000:
                self._wheel_at = now
                grid.go_to(grid.page + (1 if delta > 0 else -1))
        return True

    def _settle(self) -> bool:
        if self._scrolled:
            velocity = self._velocity()
            total, self._scrolled = self._scrolled, 0.0
            self.window.active_grid.release_swipe(-total * TOUCHPAD_GAIN, velocity)
        return False
