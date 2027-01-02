"""Pages of tiles side by side, with animated reordering and paging."""

from __future__ import annotations

from collections.abc import Callable

from gi.repository import Graphene, Gsk, Gtk

from ..geometry import GridMetrics, grid_metrics
from .tile import Look, Tile

Describe = Callable[[str], Look]


def ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


def animations_enabled() -> bool:
    settings = Gtk.Settings.get_default()
    return settings is None or settings.get_property("gtk-enable-animations")


class PagedGrid(Gtk.Widget):
    __gtype_name__ = "LaunchpadPagedGrid"

    def __init__(
        self,
        describe: Describe,
        on_delete: Callable[[str], None] | None = None,
        on_page_changed: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.describe = describe
        self.on_delete = on_delete
        self.on_page_changed = on_page_changed
        self.cols = 7
        self.rows = 5
        self.icon_size = 0
        # (top, bottom, side) space around the grid; None scales with the window
        self.insets: tuple[int, int, int] | None = None
        self.duration_ms = 260
        self.pages: list[list[str]] = [[]]
        self.page = 0
        self.tiles: dict[str, Tile] = {}
        self.metrics: GridMetrics | None = None
        self.selected: str | None = None
        self.jiggling = False
        self.marked: list[str] = []  # chosen in edit mode, in that order
        self.dragged: str | None = None
        self._label_height = 18
        self._allocated = (0, 0)
        self._offset = 0.0
        self._offset_anim: list | None = None
        self._positions: dict[str, tuple[float, float]] = {}
        self._anims: dict[str, list] = {}
        self._tick_id = 0

    # ---- content -----------------------------------------------------

    def configure(self, cols: int, rows: int, icon_size: int, duration_ms: int) -> None:
        self.cols, self.rows = cols, rows
        self.icon_size = icon_size
        self.duration_ms = duration_ms
        self.metrics = None
        self.queue_allocate()

    def set_pages(self, pages: list[list[str]], animate: bool = True) -> None:
        wanted = [key for page in pages for key in page]
        for key in set(self.tiles) - set(wanted):
            self._remove(key)
        size = self.metrics.icon if self.metrics else (self.icon_size or 96)
        for index, key in enumerate(wanted):
            tile = self.tiles.get(key)
            if tile is None:
                tile = Tile(key, size, self.on_delete)
                self.tiles[key] = tile
                tile.update(self.describe(key), size)
                tile.set_parent(self)
            else:
                tile.update(self.describe(key), size)
            tile.set_marked(key in self.marked)
            tile.set_jiggle(self.jiggling, index % 2 == 1)
            tile.set_flag("selected", key == self.selected)
            tile.set_opacity(0.0 if key == self.dragged else 1.0)
        self.pages = [list(page) for page in pages] or [[]]
        self._retarget(animate)
        if self.page >= len(self.pages):
            self.go_to(len(self.pages) - 1, animate)
        elif self.on_page_changed:
            self.on_page_changed()
        self.queue_allocate()

    def clear(self) -> None:
        """Forget all tiles, e.g. after the icon theme changed."""
        for key in list(self.tiles):
            self._remove(key)

    def _remove(self, key: str) -> None:
        self.tiles.pop(key).unparent()
        self._positions.pop(key, None)
        self._anims.pop(key, None)

    def set_selected(self, key: str | None) -> None:
        for candidate in (self.selected, key):
            if candidate in self.tiles:
                self.tiles[candidate].set_flag("selected", candidate == key)
        self.selected = key

    def set_jiggling(self, on: bool) -> None:
        self.jiggling = on
        keys = [key for page in self.pages for key in page]
        for index, key in enumerate(keys):
            if key in self.tiles:
                self.tiles[key].set_jiggle(on, index % 2 == 1)

    def set_marked(self, keys: list[str]) -> None:
        for key in {*self.marked, *keys}:
            if key in self.tiles:
                self.tiles[key].set_marked(key in keys)
        self.marked = list(keys)

    def set_dragged(self, key: str | None) -> None:
        for candidate in (self.dragged, key):
            if candidate in self.tiles:
                self.tiles[candidate].set_opacity(0.0 if candidate == key else 1.0)
        self.dragged = key

    # ---- queries (widget coordinates) --------------------------------

    def current_items(self) -> list[str]:
        return self.pages[self.page] if 0 <= self.page < len(self.pages) else []

    def key_at(self, x: float, y: float) -> str | None:
        if self.metrics is None:
            return None
        slot = self.metrics.tile_at(x, y)
        items = self.current_items()
        return items[slot] if slot is not None and slot < len(items) else None

    def tile_position(self, key: str) -> tuple[float, float]:
        x, y = self._positions.get(key, (0.0, 0.0))
        return x - self._offset * self.get_width(), y

    def place(self, key: str, x: float, y: float) -> None:
        """Put a tile somewhere; the next ``set_pages`` slides it home."""
        self._positions[key] = (x + self._offset * self.get_width(), y)

    # ---- paging ------------------------------------------------------

    def go_to(self, page: int, animate: bool = True) -> None:
        page = max(0, min(page, len(self.pages) - 1))
        self.page = page
        if animate and self._can_animate() and abs(self._offset - page) > 0.001:
            self._offset_anim = [self._offset, float(page), None]
            self._ensure_tick()
        else:
            self._offset_anim = None
            self._offset = float(page)
            self.queue_allocate()
        if self.on_page_changed:
            self.on_page_changed()

    def drag_by(self, dx: float) -> None:
        """Follow a finger or pointer, resisting beyond the first and last page."""
        width = max(1, self.get_width())
        offset = self.page - dx / width
        last = len(self.pages) - 1
        if offset < 0:
            offset *= 0.3
        elif offset > last:
            offset = last + (offset - last) * 0.3
        self._offset_anim = None
        self._offset = offset
        self.queue_allocate()

    def release_swipe(self, dx: float, velocity: float) -> None:
        step = 0
        if abs(velocity) > 450 and velocity * dx >= 0:
            step = -1 if velocity > 0 else 1
        elif abs(dx) > self.get_width() * 0.18:
            step = -1 if dx > 0 else 1
        self.go_to(self.page + step)

    # ---- animation ---------------------------------------------------

    def _can_animate(self) -> bool:
        return self.duration_ms > 0 and self.get_mapped() and animations_enabled()

    def _targets(self) -> dict[str, tuple[float, float]]:
        if self.metrics is None:
            return {}
        width = self._allocated[0]
        targets = {}
        for number, page in enumerate(self.pages):
            for slot, key in enumerate(page):
                x, y = self.metrics.tile_origin(slot)
                targets[key] = (number * width + x, y)
        return targets

    def _retarget(self, animate: bool) -> None:
        animate = animate and self._can_animate()
        width = self._allocated[0]
        for key, target in self._targets().items():
            current = self._positions.get(key)
            # Icons that change page are not flown across the screen.
            if animate and current is not None and abs(current[0] - target[0]) < width * 0.9:
                if current != target:
                    self._anims[key] = [current, target, None]
                    continue
            else:
                self._positions[key] = target
            self._anims.pop(key, None)
        if self._anims:
            self._ensure_tick()

    def _ensure_tick(self) -> None:
        if not self._tick_id:
            self._tick_id = self.add_tick_callback(self._tick)

    def _tick(self, _widget: Gtk.Widget, clock) -> bool:
        now = clock.get_frame_time()
        duration = max(1, self.duration_ms) * 1000

        def progress(anim: list) -> float:
            if anim[2] is None:
                anim[2] = now
            return min(1.0, (now - anim[2]) / duration)

        for key, anim in list(self._anims.items()):
            t = progress(anim)
            (x0, y0), (x1, y1) = anim[0], anim[1]
            e = ease_out(t)
            self._positions[key] = (x0 + (x1 - x0) * e, y0 + (y1 - y0) * e)
            if t >= 1.0:
                del self._anims[key]
        if self._offset_anim:
            t = progress(self._offset_anim)
            start, end = self._offset_anim[0], self._offset_anim[1]
            self._offset = start + (end - start) * ease_out(t)
            if t >= 1.0:
                self._offset_anim = None
        self.queue_allocate()
        if self._anims or self._offset_anim:
            return True
        self._tick_id = 0
        return False

    # ---- GtkWidget ---------------------------------------------------

    def do_measure(self, _orientation, _for_size):
        return (0, 0, -1, -1)

    def do_size_allocate(self, width: int, height: int, _baseline: int) -> None:
        sample = next(iter(self.tiles.values()), None)
        if sample is not None:
            self._label_height = sample.label.measure(Gtk.Orientation.VERTICAL, -1)[1]
        top, bottom, side = self.insets or (
            max(98, min(140, round(height * 0.11))),
            max(56, min(110, round(height * 0.085))),
            max(16, round(width * 0.06)),
        )
        metrics = grid_metrics(
            width,
            height,
            self.cols,
            self.rows,
            self.icon_size,
            top,
            bottom,
            side,
            self._label_height,
        )
        if metrics != self.metrics or (width, height) != self._allocated:
            self.metrics = metrics
            self._allocated = (width, height)
            for key, tile in self.tiles.items():
                tile.update(self.describe(key), metrics.icon)
            self._anims.clear()
            self._positions = self._targets()
        shift = self._offset * width
        for key, tile in self.tiles.items():
            x, y = self._positions.get(key, (0.0, 0.0))
            min_width = tile.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
            tile_width = max(metrics.tile_w, min_width)
            min_height = tile.measure(Gtk.Orientation.VERTICAL, tile_width)[0]
            point = Graphene.Point().init(x - shift, y)
            tile.allocate(
                tile_width,
                max(metrics.tile_h, min_height),
                -1,
                Gsk.Transform().translate(point),
            )

    def do_snapshot(self, snapshot) -> None:
        width = self.get_width()
        margin = self.metrics.cell_w if self.metrics else 0
        shift = self._offset * width
        for key, tile in self.tiles.items():
            x = self._positions.get(key, (0.0, 0.0))[0] - shift
            if -margin - 40 < x < width + 40:
                self.snapshot_child(tile, snapshot)


class PageDots(Gtk.Box):
    def __init__(self, grid: PagedGrid) -> None:
        super().__init__(halign=Gtk.Align.CENTER)
        self.add_css_class("lp-dots")
        self.grid = grid

    def refresh(self) -> None:
        count = len(self.grid.pages)
        buttons = []
        child = self.get_first_child()
        while child is not None:
            buttons.append(child)
            child = child.get_next_sibling()
        for extra in buttons[count:]:
            self.remove(extra)
        del buttons[count:]
        for index in range(len(buttons), count):
            button = Gtk.Button(valign=Gtk.Align.CENTER)
            button.add_css_class("lp-dot")
            button.set_focus_on_click(False)
            button.set_focusable(False)
            button.update_property([Gtk.AccessibleProperty.LABEL], [f"Page {index + 1}"])
            button.connect("clicked", lambda _b, n=index: self.grid.go_to(n))
            self.append(button)
            buttons.append(button)
        for index, button in enumerate(buttons):
            if index == self.grid.page:
                button.add_css_class("active")
            else:
                button.remove_css_class("active")
        self.set_opacity(1.0 if count > 1 else 0.0)
        self.set_can_target(count > 1)
