"""An open folder: editable title over a paged panel, zooming from its icon."""

from __future__ import annotations

from collections.abc import Callable

from gi.repository import GLib, Graphene, Gsk, Gtk

from ..geometry import GridMetrics, folder_columns
from ..model import chunk
from .grid import Describe, PagedGrid, PageDots, animations_enabled, ease_out


class ZoomBin(Gtk.Widget):
    """Centres its child and can scale it up from a point."""

    __gtype_name__ = "LaunchpadZoomBin"

    def __init__(self, child: Gtk.Widget) -> None:
        super().__init__()
        self.child = child
        child.set_parent(self)
        self.progress = 1.0
        self.origin = (0.0, 0.0)

    def set_progress(self, progress: float) -> None:
        self.progress = progress
        self.child.set_opacity(min(1.0, progress * 1.6))
        self.queue_allocate()

    def do_measure(self, _orientation, _for_size):
        return (0, 0, -1, -1)

    def do_size_allocate(self, width: int, height: int, _baseline: int) -> None:
        child_w = self.child.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        child_h = self.child.measure(Gtk.Orientation.VERTICAL, child_w)[1]
        start = 0.18
        scale = start + (1 - start) * self.progress
        cx = self.origin[0] + (width / 2 - self.origin[0]) * self.progress
        cy = self.origin[1] + (height / 2 - self.origin[1]) * self.progress
        point = Graphene.Point().init(
            round(cx - child_w * scale / 2), round(cy - child_h * scale / 2)
        )
        transform = Gsk.Transform().translate(point)
        if scale < 0.999:
            transform = transform.scale(scale, scale)
        self.child.allocate(child_w, child_h, -1, transform)


class FolderView(Gtk.Box):
    def __init__(
        self,
        describe: Describe,
        on_delete: Callable[[str], None],
        on_rename: Callable[[str, str], None],
    ) -> None:
        super().__init__()
        self.add_css_class("lp-folder-view")
        self.folder_id: str | None = None
        self.duration_ms = 260
        self._on_rename = on_rename
        self._title_before = ""
        self._tick_id = 0

        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        self.title = Gtk.Entry(halign=Gtk.Align.CENTER, width_chars=18, max_length=60)
        self.title.add_css_class("lp-folder-title")
        self.title.set_alignment(0.5)
        self.title.connect("activate", lambda _e: self.commit_title())
        focus = Gtk.EventControllerFocus()
        focus.connect("leave", lambda _c: self.commit_title())
        self.title.add_controller(focus)
        column.append(self.title)

        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.panel.add_css_class("lp-folder-panel")
        self.grid = PagedGrid(describe, on_delete, lambda: self.dots.refresh())
        self.grid.insets = (0, 0, 0)
        self.dots = PageDots(self.grid)
        self.panel.append(self.grid)
        self.panel.append(self.dots)
        column.append(self.panel)

        self.zoom = ZoomBin(column)
        self.zoom.set_hexpand(True)
        self.zoom.set_vexpand(True)
        self.append(self.zoom)
        self.set_visible(False)

    @property
    def is_open(self) -> bool:
        return self.folder_id is not None

    def show_folder(
        self,
        folder_id: str,
        name: str,
        keys: list[str],
        main: GridMetrics,
        origin: tuple[float, float],
    ) -> None:
        self.folder_id = folder_id
        self.grid.page = 0
        self._title_before = name
        self.title.set_text(name)
        self.update_keys(keys, main, animate=False)
        self.grid.go_to(0, animate=False)
        self.zoom.origin = origin
        self.set_opacity(1.0)
        self.set_can_target(True)
        self.set_visible(True)
        self._run(0.0, 1.0, None)

    def update_keys(self, keys: list[str], main: GridMetrics, animate: bool = True) -> None:
        columns = folder_columns(len(keys), main.cols)
        max_rows = max(1, min(3, main.rows))
        rows = max(1, min(max_rows, -(-len(keys) // columns)))
        if (columns, rows) != (self.grid.cols, self.grid.rows) or (
            self.grid.icon_size != main.icon
        ):
            self.grid.configure(columns, rows, main.icon, self.duration_ms)
            animate = False
        self.grid.set_size_request(int(columns * main.cell_w), int(rows * main.cell_h))
        self.grid.set_pages(chunk(keys, columns * max_rows) or [[]], animate)

    def commit_title(self) -> None:
        if self.folder_id is None:
            return
        name = self.title.get_text().strip()
        if not name:
            self.title.set_text(self._title_before)
        elif name != self._title_before:
            self._title_before = name
            self._on_rename(self.folder_id, name)

    def set_title(self, name: str) -> None:
        self._title_before = name
        self.title.set_text(name)

    def revert_title(self) -> None:
        self.title.set_text(self._title_before)

    def close_folder(self, animate: bool = True) -> None:
        if self.folder_id is None and not self.get_visible():
            return
        self.commit_title()
        self.folder_id = None
        self.grid.set_selected(None)
        self.set_can_target(False)
        if animate:
            self._run(1.0, 0.0, lambda: self.set_visible(False))
        else:
            self._stop()
            self.set_visible(False)

    def hide_for_drag(self) -> None:
        """Get out of the way but stay mapped, so the drag is not cancelled."""
        self.commit_title()
        self.folder_id = None
        self.set_opacity(0.0)
        self.set_can_target(False)

    def panel_contains(self, x: float, y: float, relative_to: Gtk.Widget) -> bool:
        ok, bounds = self.panel.compute_bounds(relative_to)
        return ok and bounds.contains_point(Graphene.Point().init(x, y))

    def _stop(self) -> None:
        if self._tick_id:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0

    def _run(self, start: float, end: float, done: Callable[[], None] | None) -> None:
        self._stop()
        if self.duration_ms <= 0 or not animations_enabled():
            self.zoom.set_progress(end)
            if done:
                done()
            return
        began: list[int] = []

        def tick(_widget, clock) -> bool:
            now = clock.get_frame_time()
            if not began:
                began.append(now)
            t = min(1.0, (now - began[0]) / (self.duration_ms * 1000))
            self.zoom.set_progress(start + (end - start) * ease_out(t))
            if t < 1.0:
                return True
            self._tick_id = 0
            if done:
                GLib.idle_add(lambda: done() and False)
            return False

        self.zoom.set_progress(start)
        self._tick_id = self.add_tick_callback(tick)
