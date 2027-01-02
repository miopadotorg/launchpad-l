"""The launcher window: widgets, application data and actions on them.

Input lives in ``pointer`` and ``keyboard``; the arrangement itself is the
GTK-free ``model.Layout``.
"""

from __future__ import annotations

import os
import shlex
import shutil
import time
from pathlib import Path

from gi.repository import Gdk, Gio, GLib, Graphene, Gtk

from .. import apps, search, windows
from ..answers import answer
from ..config import Config
from ..geometry import TILE_PADDING
from ..model import (
    History,
    Layout,
    app_key,
    category_name,
    chunk,
    folder_key,
    folder_name,
    ident,
    is_folder,
    usage_order,
)
from ..paths import Paths
from ..storage import log, read_json, write_json
from . import menu, shortcuts
from .background import Background
from .folder import FolderView
from .grid import PagedGrid, PageDots
from .keyboard import Keyboard
from .pointer import Pointer
from .quick import Quick, QuickRow
from .style import StyleManager
from .tile import Look

_IMAGE_SUFFIXES = ("png", "jpg", "jpeg", "webp", "bmp")


class LaunchpadWindow(Gtk.ApplicationWindow):
    def __init__(
        self,
        application: Gtk.Application,
        paths: Paths,
        config: Config,
        layer_shell,
        quit_app,
    ) -> None:
        super().__init__(application=application, title="Launchpad")
        self.paths = paths
        self.config = config
        self.layer_shell = layer_shell
        self.quit_app = quit_app

        self.apps: dict[str, apps.AppEntry] = {}
        self.app_order: list[str] = []
        self.layout = Layout()
        self.history = History(self.layout)
        self.compositor = windows.detect()
        self.running: dict[str, list[windows.OpenWindow]] = {}
        self.usage: dict = read_json(paths.usage_file) or {}
        self.query = ""
        self.opened = False
        self.jiggle = False
        self.popover: Gtk.Popover | None = None
        self.dialog_open = False

        self._snapshot: tuple = ()
        self._page_before_search = 0
        self._was_active = False
        self._hide_id = 0
        self._toast_id = 0
        self._reload_ids: dict = {}
        self._config_text: str | None = None

        self.add_css_class("lp-window")
        self.set_decorated(False)
        self._build()
        self.style = StyleManager(paths, self.background.css)
        self.pointer = Pointer(self)
        self.keyboard = Keyboard(self)
        self._setup_layer_shell()

        self.load_apps()
        self.load_layout()
        self.apply_config()
        self.refresh(animate=False)
        self._watch_files()
        self._app_monitor = Gio.AppInfoMonitor.get()
        self._app_monitor.connect("changed", self._on_apps_changed)
        self._expect_app_changes()

        self.connect("close-request", self._on_close_request)
        self.connect("notify::is-active", self._on_active)

    # ---- widgets -----------------------------------------------------

    def _build(self) -> None:
        self.root = Gtk.Overlay()
        self.root.add_css_class("lp-root")
        self.root.set_overflow(Gtk.Overflow.HIDDEN)
        self.set_child(self.root)

        self.background = Background(self.paths)
        self.background.add_css_class("lp-background")
        self.root.set_child(self.background)

        self.content = Gtk.Overlay()
        self.content.add_css_class("lp-content")
        self.root.add_overlay(self.content)

        self.grid = PagedGrid(self.describe, self.hide_app, lambda: self.dots.refresh())
        self.content.set_child(self.grid)

        self.search = Gtk.Entry(
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.START,
            width_chars=22,
            placeholder_text="Search",
        )
        self.search.add_css_class("lp-search")
        self.search.set_icon_from_icon_name(
            Gtk.EntryIconPosition.PRIMARY, "system-search-symbolic"
        )
        self.search.connect("changed", self._on_search)
        self.search.connect("icon-press", self._on_search_icon)

        self.quick = QuickRow()
        top = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.START,
        )
        top.append(self.search)
        top.append(self.quick)
        self.content.add_overlay(top)

        self.dots = PageDots(self.grid)
        self.dots.set_valign(Gtk.Align.END)
        self.content.add_overlay(self.dots)

        self.menu_button = Gtk.Button(
            icon_name="view-more-symbolic",
            halign=Gtk.Align.END,
            valign=Gtk.Align.START,
            tooltip_text="Options",
        )
        self.menu_button.add_css_class("lp-menu-button")
        self.menu_button.set_focus_on_click(False)
        self.menu_button.set_focusable(False)
        self.menu_button.connect("clicked", self._on_menu_button)
        self.content.add_overlay(self.menu_button)

        self.empty = Gtk.Label(label="No Results", visible=False, can_target=False)
        self.empty.add_css_class("lp-empty")
        self.content.add_overlay(self.empty)

        self.folder_view = FolderView(self.describe, self.hide_app, self._rename_folder)
        self.root.add_overlay(self.folder_view)

        self.drag_layer = Gtk.Fixed(can_target=False)
        self.root.add_overlay(self.drag_layer)

        self.toast_label = Gtk.Label(
            halign=Gtk.Align.CENTER, valign=Gtk.Align.END, can_target=False
        )
        self.toast_label.add_css_class("lp-toast")
        self.root.add_overlay(self.toast_label)

    @staticmethod
    def translate(source: Gtk.Widget, target: Gtk.Widget, x: float, y: float):
        ok, point = source.compute_point(target, Graphene.Point().init(x, y))
        return (point.x, point.y) if ok else (x, y)

    @property
    def active_grid(self) -> PagedGrid:
        return self.folder_view.grid if self.folder_view.is_open else self.grid

    @property
    def capacity(self) -> int:
        return self.config["grid_columns"] * self.config["grid_rows"]

    @property
    def duration(self) -> int:
        return self.config["animation_duration_ms"]

    def focus_search(self) -> None:
        self.search.grab_focus_without_selecting()
        self.search.set_position(-1)

    def toast(self, text: str) -> None:
        if self._toast_id:
            GLib.source_remove(self._toast_id)
        self.toast_label.set_label(text)
        self.toast_label.add_css_class("show")

        def clear() -> bool:
            self._toast_id = 0
            self.toast_label.remove_css_class("show")
            return False

        self._toast_id = GLib.timeout_add(1600, clear)

    # ---- data --------------------------------------------------------

    def _apps_snapshot(self) -> tuple:
        """Cheap fingerprint of the .desktop files, to notice installs."""
        found = []
        pending = [str(d) for d in apps.application_dirs(self.paths)]
        while pending:
            try:
                with os.scandir(pending.pop()) as entries:
                    for entry in entries:
                        if entry.name.endswith(".desktop"):
                            found.append((entry.path, entry.stat().st_mtime_ns))
                        elif entry.is_dir(follow_symlinks=False):
                            pending.append(entry.path)
            except OSError:
                continue
        return tuple(sorted(found))

    def load_apps(self) -> None:
        self._snapshot = self._apps_snapshot()
        entries = apps.scan(self.paths)
        self.apps = {e.desktop_id: e for e in entries}
        self.app_order = [e.desktop_id for e in entries]

    def load_layout(self) -> None:
        path = self.paths.layout_file
        data = read_json(path) or {}
        if Layout.is_legacy(data):
            backup = path.with_name("layout.json.v1.bak")
            try:
                if not backup.exists():
                    shutil.copy2(path, backup)
            except OSError as exc:
                log(f"Could not back up layout.json: {exc}")
            self.layout = Layout.from_legacy(data, self.app_order, self.capacity)
            self.save_layout()
        else:
            self.layout = Layout.from_dict(data)
        self.sync_layout(mark_new=True)
        self.history.reset(self.layout)

    def sync_layout(self, mark_new: bool = False) -> None:
        if self.layout.sync(self.app_order, self.capacity, mark_new=mark_new):
            self.save_layout()

    def update_apps(self) -> bool:
        """Take in installed, removed or changed apps. True if there were any."""
        if self._apps_snapshot() == self._snapshot:
            return False
        self.load_apps()
        self.sync_layout(mark_new=True)
        self.history.follow(self.layout)
        return True

    @staticmethod
    def _expect_app_changes() -> None:
        """Arm the monitor: GLib reports one change, then none until its own
        list of apps has been used again."""
        Gio.AppInfo.get_default_for_type("text/plain", False)

    def _on_apps_changed(self, _monitor) -> None:
        def run() -> bool:
            if self.pointer.busy:
                return True  # try again once the icon is dropped
            self._reload_ids.pop("apps", None)
            self._expect_app_changes()
            if self.update_apps() and self.opened:
                if self.query:
                    self._show_quick()
                self.refresh()
            return False

        if "apps" in self._reload_ids:
            GLib.source_remove(self._reload_ids["apps"])
        self._reload_ids["apps"] = GLib.timeout_add(400, run)

    def save_layout(self) -> None:
        write_json(self.paths.layout_file, self.layout.to_dict())

    def describe(self, key: str) -> Look:
        if is_folder(key):
            folder = self.layout.folders.get(ident(key))
            if folder is None:
                return Look()
            visible = self.layout.folder_apps(folder.id, set(self.apps))
            return Look(
                folder.name,
                preview=tuple(self.apps[a].icon for a in visible[:9]),
                running=any(a in self.running for a in visible),
                new=any(a in self.layout.new for a in visible),
            )
        desktop_id = ident(key)
        entry = self.apps.get(desktop_id)
        if entry is None:
            return Look()
        return Look(
            entry.name,
            entry.icon,
            running=desktop_id in self.running,
            new=desktop_id in self.layout.new,
        )

    def folder_keys(self, folder_id: str) -> list[str]:
        return [app_key(a) for a in self.layout.folder_apps(folder_id, set(self.apps))]

    def categories(self, key: str) -> tuple[str, ...]:
        entry = self.apps.get(ident(key))
        return entry.categories if entry else ()

    def _usage_sort_key(self, key: str) -> tuple:
        desktop_id = ident(key)
        entry = self.apps.get(desktop_id)
        bonus = search.frecency_bonus(self.usage, desktop_id)
        return (-bonus, entry.name_fold if entry else "")

    def view_pages(self) -> list[list[str]]:
        """What the main grid shows: results, most used, or the user's layout."""
        if self.query:
            visible = [e for i, e in self.apps.items() if i not in self.layout.hidden]
            found = search.rank(self.query, visible, self.usage)
            return chunk([app_key(e.desktop_id) for e in found], self.capacity) or [[]]
        if self.config["sort_mode"] == "frecency":
            return usage_order(self.layout.pages, self._usage_sort_key, self.capacity)
        return [list(page) for page in self.layout.pages]

    def materialize_sort(self) -> None:
        """Before rearranging the "most used" view, make it the manual layout."""
        if self.config["sort_mode"] != "frecency":
            return
        self.layout.pages = self.view_pages()
        self.save_layout()
        self.set_config("sort_mode", "manual")
        self.toast("Switched to manual order")

    def refresh(self, animate: bool = True) -> None:
        self.grid.set_pages(self.view_pages(), animate)
        self.empty.set_visible(
            bool(self.query) and not self.grid.pages[0] and not self.quick.items
        )
        if self.folder_view.is_open:
            keys = self.folder_keys(self.folder_view.folder_id)
            if not keys:
                self.close_folder()
            elif self.grid.metrics:
                self.folder_view.update_keys(keys, self.grid.metrics, animate)

    # ---- configuration -----------------------------------------------

    def _read_text(self, path: Path) -> str | None:
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def set_config(self, key: str, value) -> None:
        self.config.set(key, value)
        self._config_text = self._read_text(self.paths.config_file)

    def apply_config(self) -> None:
        cfg = self.config
        self.grid.configure(
            cfg["grid_columns"], cfg["grid_rows"], cfg["icon_size"], self.duration
        )
        self.folder_view.duration_ms = self.duration
        self.menu_button.set_visible(cfg["show_menu_button"])
        self.style.apply_config(cfg)
        self.background.apply(cfg["background"])
        self._apply_window_mode()
        self._config_text = self._read_text(self.paths.config_file)

    def _monitor_size(self) -> tuple[int, int]:
        display = Gdk.Display.get_default()
        monitors = display.get_monitors()
        surface = self.get_surface()
        monitor = display.get_monitor_at_surface(surface) if surface else None
        if monitor is None and monitors.get_n_items():
            monitor = monitors.get_item(0)
        if monitor is None:
            return (1280, 800)
        area = monitor.get_geometry()
        return (area.width, area.height)

    def _setup_layer_shell(self) -> None:
        shell = self.layer_shell
        if shell is None:
            return
        shell.init_for_window(self)
        shell.set_namespace(self, "launchpad")
        shell.set_layer(self, shell.Layer.OVERLAY)
        shell.set_exclusive_zone(self, -1)
        if hasattr(shell, "set_respect_close"):
            shell.set_respect_close(self, True)

    def _set_keyboard(self, grab: bool) -> None:
        shell = self.layer_shell
        if shell is None:
            return
        if not grab:
            mode = shell.KeyboardMode.NONE
        elif self.config["fullscreen"]:
            mode = shell.KeyboardMode.EXCLUSIVE
        else:  # let a click outside the card move focus away
            mode = shell.KeyboardMode.ON_DEMAND
        shell.set_keyboard_mode(self, mode)

    def _apply_window_mode(self) -> None:
        full = self.config["fullscreen"]
        width, height = self._monitor_size()
        card = (min(1100, int(width * 0.72)), min(760, int(height * 0.8)))
        if full:
            self.remove_css_class("card")
        else:
            self.add_css_class("card")
        shell = self.layer_shell
        if shell is not None:
            for edge in (shell.Edge.TOP, shell.Edge.BOTTOM, shell.Edge.LEFT, shell.Edge.RIGHT):
                shell.set_anchor(self, edge, full)
            self.set_default_size(*((width, height) if full else card))
            self._set_keyboard(self.opened)
        elif full:
            self.set_default_size(width, height)
            self.fullscreen()
        else:
            self.unfullscreen()
            self.set_default_size(*card)

    # ---- showing and hiding ------------------------------------------

    def show_launcher(self) -> None:
        if self._hide_id:
            GLib.source_remove(self._hide_id)
            self._finish_hide()
        if self.opened:
            self.present()
            return
        self.opened = True
        self._was_active = False
        self.update_apps()
        self.running = windows.by_app(self.apps.values(), self.compositor.windows())
        self.search.set_text("")
        self.folder_view.close_folder(animate=False)
        self.content.remove_css_class("folder-open")
        self.set_jiggle(False)
        self.keyboard.navigating = False
        self.grid.set_selected(None)
        self.refresh(animate=False)
        self._set_keyboard(True)
        self.set_visible(True)
        self.present()
        self.focus_search()

        frames = [0]

        def reveal(_widget, _clock) -> bool:
            # The closed state has to be drawn once for the transition to run.
            frames[0] += 1
            if frames[0] < 2:
                return True
            if self.opened:
                self.background.add_css_class("open")
                self.content.add_css_class("open")
            return False

        self.add_tick_callback(reveal)

    def dismiss(self, launching: bool = False) -> None:
        if not self.opened:
            return
        self.opened = False
        self.pointer.cancel()
        self.keyboard.reset()
        if self.popover is not None:
            self.popover.popdown()
        self.folder_view.commit_title()
        self._set_keyboard(False)
        self.background.remove_css_class("open")
        self.content.remove_css_class("open")
        if launching:
            self.content.add_css_class("launching")
        self.folder_view.close_folder()
        self._hide_id = GLib.timeout_add(self.duration, self._finish_hide)

    def _finish_hide(self) -> bool:
        self._hide_id = 0
        self.set_visible(False)
        for name in ("launching", "folder-open"):
            self.content.remove_css_class(name)
        for tile in (*self.grid.tiles.values(), *self.folder_view.grid.tiles.values()):
            tile.remove_css_class("launching")
        return False

    def toggle(self) -> None:
        if self.opened:
            self.dismiss()
        else:
            self.show_launcher()

    def _on_close_request(self, _window) -> bool:
        self.dismiss()
        return True

    def _on_active(self, *_args) -> None:
        if self.is_active():
            self._was_active = True
            return
        if self.opened and self._was_active and self.config["close_on_focus_loss"]:
            GLib.timeout_add(200, self._close_if_inactive)

    def _close_if_inactive(self) -> bool:
        busy = self.popover is not None or self.dialog_open or self.pointer.busy
        if self.opened and not busy and not self.is_active():
            self.dismiss()
        return False

    # ---- search ------------------------------------------------------

    def _on_search(self, entry: Gtk.Entry) -> None:
        text = entry.get_text().strip()
        entry.set_icon_from_icon_name(
            Gtk.EntryIconPosition.SECONDARY,
            "edit-clear-symbolic" if entry.get_text() else None,
        )
        if text == self.query:
            return
        if text and not self.query:
            self._page_before_search = self.grid.page
        self.pointer.cancel()
        self.close_folder()
        if text:
            self.set_jiggle(False)
        self.query = text
        self.grid.set_selected(None)
        self._show_quick()
        self.refresh(animate=False)
        self.grid.go_to(0 if text else self._page_before_search, animate=False)
        if text and self.grid.pages[0]:
            self.grid.set_selected(self.grid.pages[0][0])
        elif self.quick.items:
            self.quick.select(0)

    def _show_quick(self) -> None:
        """An answer to the query, and what matching apps can do."""
        items: list[Quick] = []
        result = answer(self.query) if self.query else None
        if result is not None:
            items.append(
                Quick(f"= {result}", lambda: self.copy_answer(result), hint="Copy", answer=True)
            )
        if self.query:
            visible = [e for i, e in self.apps.items() if i not in self.layout.hidden]
            for entry, action in search.match_actions(self.query, visible):
                items.append(
                    Quick(
                        action.name,
                        lambda e=entry, a=action: self.launch(e.desktop_id, a),
                        icon=entry.icon or "application-x-executable",
                        hint=entry.name,
                    )
                )
        self.quick.set_items(items)

    def copy_answer(self, text: str) -> None:
        self._copy(text)
        self.dismiss()

    def _on_search_icon(self, entry: Gtk.Entry, position: Gtk.EntryIconPosition) -> None:
        if position == Gtk.EntryIconPosition.SECONDARY:
            entry.set_text("")

    # ---- actions -----------------------------------------------------

    def _activation_env(self, entry: apps.AppEntry) -> dict[str, str]:
        """Let the compositor give the new window focus."""
        try:
            info = Gio.DesktopAppInfo.new_from_filename(entry.filename)
            context = self.get_display().get_app_launch_context()
            token = context.get_startup_notify_id(info, [])
        except (AttributeError, TypeError, GLib.Error):
            return {}
        return {"XDG_ACTIVATION_TOKEN": token, "DESKTOP_STARTUP_ID": token} if token else {}

    def activate(self, desktop_id: str, new_window: bool = False) -> None:
        """Open an app: go to its window if it has one, else start it."""
        found = self.running.get(desktop_id)
        if found and self.config["switch_to_running"] and not new_window:
            self.switch_to(desktop_id, found[0])
        else:
            self.launch(desktop_id)

    def switch_to(self, desktop_id: str, target: windows.OpenWindow) -> None:
        if not self.compositor.focus(target.id):
            self.launch(desktop_id)  # it was closed in the meantime
            return
        self._opened(desktop_id)

    def launch(self, desktop_id: str, action: apps.AppAction | None = None) -> None:
        entry = self.apps.get(desktop_id)
        if entry is None:
            return
        if action is not None:
            entry = apps.with_action(entry, action)
        if not apps.launch(entry, self._activation_env(entry)):
            self.toast(f"Could not open {entry.name}")
            return
        self._opened(desktop_id)

    def _opened(self, desktop_id: str) -> None:
        if self.layout.new.pop(desktop_id, None) is not None:
            self.save_layout()
        record = self.usage.get(desktop_id)
        count = record.get("count", 0) if isinstance(record, dict) else 0
        self.usage[desktop_id] = {"count": count + 1, "last": time.time()}
        write_json(self.paths.usage_file, self.usage)
        tile = self.active_grid.tiles.get(app_key(desktop_id))
        if tile is not None:
            tile.add_css_class("launching")
        self.dismiss(launching=True)

    def set_jiggle(self, on: bool) -> None:
        if (on and self.query) or on == self.jiggle:
            return
        self.jiggle = on
        self.grid.set_jiggling(on)
        self.folder_view.grid.set_jiggling(on)
        if not on:
            self.grid.set_marked([])

    def toggle_mark(self, key: str) -> None:
        """Add an app to the selection in edit mode, or take it out."""
        self.set_jiggle(True)
        marked = list(self.grid.marked)
        if key in marked:
            marked.remove(key)
        else:
            marked.append(key)
        self.grid.set_marked(marked)

    def open_folder(self, folder_id: str, edit_name: bool = False) -> None:
        folder = self.layout.folders.get(folder_id)
        keys = self.folder_keys(folder_id)
        metrics = self.grid.metrics
        if folder is None or not keys or metrics is None:
            return
        x, y = self.grid.tile_position(folder_key(folder_id))
        origin = self.translate(
            self.grid,
            self.root,
            x + metrics.tile_w / 2,
            y + TILE_PADDING + metrics.icon / 2,
        )
        self.grid.set_selected(None)
        self.content.add_css_class("folder-open")
        self.folder_view.grid.set_jiggling(self.jiggle)
        self.folder_view.show_folder(folder_id, folder.name, keys, metrics, origin)
        if edit_name:
            self.folder_view.title.grab_focus()
        else:
            self.focus_search()

    def close_folder(self) -> None:
        if not self.folder_view.is_open:
            return
        folder_id = self.folder_view.folder_id
        self.folder_view.close_folder()
        self.content.remove_css_class("folder-open")
        self.focus_search()
        if self.keyboard.navigating:
            self.grid.set_selected(folder_key(folder_id))

    def _rename_folder(self, folder_id: str, name: str) -> None:
        self.layout.rename_folder(folder_id, name)
        self.save_layout()
        self.history.record(self.layout)
        self.refresh()

    def _commit_layout(self) -> None:
        self.grid.set_marked([])
        self.sync_layout()
        self.save_layout()
        self.history.record(self.layout)
        self.refresh()

    def undo(self, redo: bool = False) -> None:
        self.pointer.cancel()
        step = self.history.redo if redo else self.history.undo
        if not step(self.layout):
            self.toast("Nothing to redo" if redo else "Nothing to undo")
            return
        self.sync_layout()
        self.save_layout()
        self.history.follow(self.layout)
        if self.config["sort_mode"] != "manual":
            self.set_config("sort_mode", "manual")
        self.grid.set_marked([])
        self.refresh()
        if self.folder_view.is_open:
            self.folder_view.set_title(self.layout.folders[self.folder_view.folder_id].name)
        self.toast("Redone" if redo else "Undone")

    def move_item(self, key: str, dx: int, dy: int) -> None:
        """Move an icon one place with the keyboard."""
        grid = self.active_grid
        self.materialize_sort()
        if self.folder_view.is_open:
            keys = [k for page in grid.pages for k in page]
            target = keys.index(key) + dx + dy * grid.cols
            if not 0 <= target < len(keys):
                return
            self.layout.reorder_in_folder(
                self.folder_view.folder_id, ident(key), target, [ident(k) for k in keys]
            )
        else:
            page, index = self.layout.find(key) or (0, 0)
            pages = self.layout.pages
            target = index + dx + dy * grid.cols
            if dx and target < 0 and page > 0:
                page, target = page - 1, self.capacity - 1
            elif dx and target >= len(pages[page]):
                if page + 1 == len(pages) and len(pages[page]) == 1:
                    return
                page, target = page + 1, 0
            elif not 0 <= target < len(pages[page]):
                return
            self.layout.move(key, page, target, self.capacity)
        self._commit_layout()
        number = next((n for n, page in enumerate(grid.pages) if key in page), grid.page)
        if number != grid.page:
            grid.go_to(number)
        grid.set_selected(key)

    def hide_app(self, key: str) -> None:
        self.hide_apps([key])

    def hide_apps(self, keys: list[str]) -> None:
        name = self.describe(keys[0]).name if len(keys) == 1 else f"{len(keys)} apps"
        for key in list(keys):
            self.layout.hide(ident(key))
        self._commit_layout()
        self.toast(f"Hid {name}. Ctrl+Z brings it back." if len(keys) == 1 else f"Hid {name}")

    def restore_app(self, desktop_id: str) -> None:
        self.layout.unhide(desktop_id)
        self._commit_layout()
        self.toast(f"Restored {self.apps[desktop_id].name}")

    def restore_hidden(self) -> None:
        self.layout.unhide_all()
        self._commit_layout()

    def move_to_first_page(self, key: str) -> None:
        self.layout.move_to_first_page(key, self.capacity)
        self._commit_layout()
        self.grid.go_to(0)

    def new_folder(self, keys: list[str]) -> None:
        name = folder_name(self.categories(keys[0]), self.categories(keys[-1]))
        folder_id = self.layout.create_folder([ident(k) for k in keys], name)
        self._commit_layout()
        self.open_folder(folder_id, edit_name=True)

    def move_into_folder(self, keys: list[str], folder_id: str) -> None:
        for key in keys:
            self.layout.add_to_folder(ident(key), folder_id)
        self._commit_layout()

    def remove_from_folder(self, key: str) -> None:
        self.layout.remove_from_folder(ident(key), self.capacity)
        self._commit_layout()

    def ungroup(self, folder_id: str) -> None:
        self.close_folder()
        self.layout.dissolve_folder(folder_id, self.capacity)
        self._commit_layout()

    def arrange_alphabetically(self) -> None:
        self.layout.reset(lambda key: search.fold(self.describe(key)[0]), self.capacity)
        self.set_config("sort_mode", "manual")
        self._commit_layout()
        self.grid.go_to(0)

    def organize(self) -> None:
        """File apps into folders by category, except the ones used most."""
        self.close_folder()
        self.materialize_sort()
        loose = [ident(k) for p in self.layout.pages for k in p if not is_folder(k)]
        used = [a for a in loose if search.frecency_bonus(self.usage, a) > 0]
        used.sort(key=lambda a: self._usage_sort_key(app_key(a)))
        filed = self.layout.organize(
            lambda a: category_name(self.apps[a].categories),
            used[: self.config["grid_columns"]],
            self.capacity,
        )
        self._commit_layout()
        self.grid.go_to(0)
        self.toast(
            f"Filed {filed} apps into folders. Ctrl+Z undoes it."
            if filed
            else "Nothing to organize"
        )

    def _copy(self, text: str) -> None:
        self.get_display().get_clipboard().set_content(Gdk.ContentProvider.new_for_value(text))

    def copy_command(self, key: str) -> None:
        entry = self.apps.get(ident(key))
        if entry is None:
            return
        self._copy(shlex.join(apps.build_argv(entry)))
        self.toast("Command copied")

    def toggle_sort(self) -> None:
        frecency = self.config["sort_mode"] != "frecency"
        self.set_config("sort_mode", "frecency" if frecency else "manual")
        self.refresh()
        self.toast("Sorted by most used" if frecency else "Manual order")

    def toggle_fullscreen(self) -> None:
        self.set_config("fullscreen", not self.config["fullscreen"])
        self._apply_window_mode()

    def apply_preset(self, preset: dict) -> None:
        self.config.apply_preset(preset)
        self._config_text = self._read_text(self.paths.config_file)
        self.background.apply(self.config["background"])
        self.toast(preset["name"])

    def next_background(self) -> None:
        preset = self.config.next_preset()
        self._config_text = self._read_text(self.paths.config_file)
        self.background.apply(self.config["background"])
        self.toast(preset["name"])

    def choose_image(self) -> None:
        if not hasattr(Gtk, "FileDialog"):
            self.toast("Choosing an image needs GTK 4.10 or newer")
            return
        images = Gtk.FileFilter(name="Images")
        for suffix in _IMAGE_SUFFIXES:
            images.add_pattern(f"*.{suffix}")
            images.add_pattern(f"*.{suffix.upper()}")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(images)
        dialog = Gtk.FileDialog(title="Choose Background Image")
        dialog.set_filters(filters)
        try:
            self.paths.backgrounds_dir.mkdir(parents=True, exist_ok=True)
            dialog.set_initial_folder(Gio.File.new_for_path(str(self.paths.backgrounds_dir)))
        except OSError:
            pass

        def chosen(source, result) -> None:
            self.dialog_open = False
            try:
                picked = source.open_finish(result)
            except GLib.Error:
                picked = None
            if picked is not None and picked.get_path():
                self._use_image(picked.get_path())
            self.show_launcher()

        self.dialog_open = True
        # The launcher covers every window, so it has to step aside.
        self.dismiss()
        dialog.open(None, None, chosen)

    def _use_image(self, path: str) -> None:
        home = str(Path.home())
        if path.startswith(home + os.sep):
            path = "~" + path[len(home) :]
        self.set_config(
            "background",
            {"mode": "image", "value": path, "blur_radius": 18, "overlay_opacity": 0.42},
        )
        self.background.apply(self.config["background"])

    def reload(self) -> None:
        self.pointer.cancel()
        self.close_folder()
        self.config.load()
        self.style.load_user()
        self.load_apps()
        self.load_layout()
        self.apply_config()
        self.refresh(animate=False)
        self.toast("Reloaded")

    # ---- context menu ------------------------------------------------

    def show_menu(self, x: float, y: float, key: str | None) -> None:
        if self.popover is not None:
            self.popover.popdown()
        if key is None:
            items = self._options_menu()
        elif key in self.grid.marked and len(self.grid.marked) > 1:
            items = self._selection_menu(list(self.grid.marked))
        elif is_folder(key):
            items = self._folder_menu(key)
        else:
            items = self._app_menu(key)
        self.popover = menu.popup(self.root, x, y, items, self._menu_closed)

    def show_hidden(self) -> None:
        hidden = [self.apps[a] for a in self.layout.hidden if a in self.apps]
        hidden.sort(key=lambda e: e.name_fold)
        items: list = [menu.Header("Click to restore")]
        items += [
            menu.Item(e.name, lambda i=e.desktop_id: self.restore_app(i)) for e in hidden
        ]
        items += [menu.SEPARATOR, menu.Item("Restore All", self.restore_hidden)]
        x, y = self.root.get_width() / 2, 100
        self.popover = menu.popup(self.root, x, y, items, self._menu_closed)

    def show_shortcuts(self) -> None:
        self.popover = shortcuts.popup(self.root, self._menu_closed)

    def _menu_closed(self, popover: Gtk.Popover) -> None:
        if self.popover is popover:
            self.popover = None
        if self.opened:
            self.focus_search()

    def _on_menu_button(self, button: Gtk.Button) -> None:
        x, y = self.translate(button, self.root, button.get_width() / 2, button.get_height())
        self.show_menu(x, y, None)

    def _app_menu(self, key: str) -> list:
        desktop_id = ident(key)
        parent = self.layout.folder_of(desktop_id)
        found = self.running.get(desktop_id, [])
        items: list = []
        for target in found[:6]:
            title = target.title or self.describe(key).name
            title = title if len(title) <= 40 else title[:39] + "…"
            items.append(
                menu.Item(
                    f"Switch to “{title}”" if len(found) > 1 else "Switch to Window",
                    lambda t=target: self.switch_to(desktop_id, t),
                )
            )
        items.append(
            menu.Item("Open Again" if found else "Open", lambda: self.launch(desktop_id))
        )
        entry = self.apps.get(desktop_id)
        for action in entry.actions if entry else ():
            items.append(menu.Item(action.name, lambda a=action: self.launch(desktop_id, a)))
        items.append(menu.SEPARATOR)
        if not self.query:
            if parent is None:
                if self.config["sort_mode"] == "manual":
                    items.append(
                        menu.Item("Move to First Page", lambda: self.move_to_first_page(key))
                    )
                items.append(menu.Item("New Folder with App", lambda: self.new_folder([key])))
            else:
                items.append(
                    menu.Item("Remove from Folder", lambda: self.remove_from_folder(key))
                )
            for folder in self.layout.folders.values():
                if parent is None or folder.id != parent.id:
                    items.append(
                        menu.Item(
                            f"Move to “{folder.name}”",
                            lambda f=folder.id: self.move_into_folder([key], f),
                        )
                    )
        items += [
            menu.Item("Copy Command", lambda: self.copy_command(key)),
            menu.SEPARATOR,
            menu.Item("Hide App", lambda: self.hide_app(key), danger=True),
        ]
        return items

    def _selection_menu(self, keys: list[str]) -> list:
        items: list = [
            menu.Header(f"{len(keys)} apps selected"),
            menu.Item("New Folder with Selection", lambda: self.new_folder(keys)),
        ]
        for folder in self.layout.folders.values():
            items.append(
                menu.Item(
                    f"Move to “{folder.name}”",
                    lambda f=folder.id: self.move_into_folder(keys, f),
                )
            )
        items += [
            menu.SEPARATOR,
            menu.Item(f"Hide {len(keys)} Apps", lambda: self.hide_apps(keys), danger=True),
        ]
        return items

    def _folder_menu(self, key: str) -> list:
        folder_id = ident(key)
        return [
            menu.Item("Open", lambda: self.open_folder(folder_id)),
            menu.Item("Rename", lambda: self.open_folder(folder_id, edit_name=True)),
            menu.Item("Move to First Page", lambda: self.move_to_first_page(key)),
            menu.SEPARATOR,
            menu.Item("Ungroup", lambda: self.ungroup(folder_id), danger=True),
        ]

    def _options_menu(self) -> list:
        items = [
            menu.Item(
                "Done Editing" if self.jiggle else "Edit Layout",
                lambda: self.set_jiggle(not self.jiggle),
            ),
            menu.Item(
                "Sort by Most Used",
                self.toggle_sort,
                checked=self.config["sort_mode"] == "frecency",
            ),
            menu.Item("Full Screen", self.toggle_fullscreen, checked=self.config["fullscreen"]),
            menu.Header("Background"),
        ]
        current = self.config.preset_index()
        for index, preset in enumerate(self.config["presets"]):
            items.append(
                menu.Item(
                    preset["name"],
                    lambda p=preset: self.apply_preset(p),
                    checked=index == current,
                )
            )
        items.append(menu.Item("Choose Image…", self.choose_image))
        items.append(menu.SEPARATOR)
        if self.history.can_undo:
            items.append(menu.Item("Undo Layout Change", self.undo))
        items.append(menu.Item("Organize into Folders", self.organize))
        items.append(menu.Item("Arrange Alphabetically", self.arrange_alphabetically))
        hidden = sum(1 for a in self.layout.hidden if a in self.apps)
        if hidden:
            items.append(menu.Item(f"Hidden Apps ({hidden})…", self.show_hidden))
        items.append(menu.Item("Keyboard Shortcuts", self.show_shortcuts))
        items.append(menu.Item("Reload", self.reload))
        items.append(menu.Item("Quit Launchpad", self.quit_app))
        return items

    # ---- live reload -------------------------------------------------

    def _watch_files(self) -> None:
        self._monitors = []
        for path, callback in (
            (self.paths.config_file, self._config_changed),
            (self.paths.style_file, self._style_changed),
        ):
            try:
                monitor = Gio.File.new_for_path(str(path)).monitor_file(
                    Gio.FileMonitorFlags.WATCH_MOVES, None
                )
            except GLib.Error as exc:
                log(f"Cannot watch {path}: {exc}")
                continue
            monitor.connect("changed", self._on_file_event, callback)
            self._monitors.append(monitor)

    def _on_file_event(self, _monitor, _file, _other, event, callback) -> None:
        wanted = (
            Gio.FileMonitorEvent.CHANGES_DONE_HINT,
            Gio.FileMonitorEvent.CREATED,
            Gio.FileMonitorEvent.RENAMED,
            Gio.FileMonitorEvent.MOVED_IN,
        )
        # Removing style.css must drop its overrides. A removed config.json is
        # ignored, so that the settings in use are not replaced by the defaults.
        removed_style = (
            event == Gio.FileMonitorEvent.DELETED and callback == self._style_changed
        )
        if event not in wanted and not removed_style:
            return
        if callback in self._reload_ids:
            GLib.source_remove(self._reload_ids[callback])

        def run() -> bool:
            del self._reload_ids[callback]
            callback()
            return False

        self._reload_ids[callback] = GLib.timeout_add(140, run)

    def _config_changed(self) -> None:
        text = self._read_text(self.paths.config_file)
        if text is None or text == self._config_text:
            return  # our own write
        self.pointer.cancel()
        self.close_folder()
        self.config.load()
        self.apply_config()
        self.sync_layout()
        self.refresh(animate=False)
        self.toast("Config reloaded")

    def _style_changed(self) -> None:
        self.style.load_user()
        self.toast("Style reloaded")
