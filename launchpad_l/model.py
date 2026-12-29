"""The arrangement of apps and folders on pages. Pure data, no GTK.

An item key is ``app:<desktop id>`` or ``folder:<folder id>``. As on macOS
each page is independent: removing an icon leaves a gap on that page only,
and a full page pushes its last icon onto the next one.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

LAYOUT_VERSION = 2
APP = "app:"
FOLDER = "folder:"

Pages = list[list[str]]


def app_key(desktop_id: str) -> str:
    return APP + desktop_id


def folder_key(folder_id: str) -> str:
    return FOLDER + folder_id


def is_folder(key: str) -> bool:
    return key.startswith(FOLDER)


def ident(key: str) -> str:
    return key.split(":", 1)[1]


def chunk(items: Sequence[str], size: int) -> Pages:
    return [list(items[i : i + size]) for i in range(0, len(items), size)]


def overflow(pages: Pages, capacity: int) -> Pages:
    """Push items past ``capacity`` to the start of the following page."""
    result = [list(page) for page in pages]
    index = 0
    while index < len(result):
        if len(result[index]) > capacity:
            spill = result[index][capacity:]
            del result[index][capacity:]
            if index + 1 == len(result):
                result.append([])
            result[index + 1][:0] = spill
        index += 1
    return result


def moved(pages: Pages, key: str, page: int, index: int, capacity: int) -> Pages:
    """A copy of ``pages`` with ``key`` at ``index`` of ``page``.

    Empty pages are kept so that page numbers stay stable during a drag.
    """
    result = [[item for item in p if item != key] for p in pages]
    page = max(0, page)
    while len(result) <= page:
        result.append([])
    result[page].insert(max(0, min(index, len(result[page]))), key)
    return overflow(result, capacity)


_CATEGORY_NAMES = (
    ("Game", "Games"),
    ("Development", "Developer"),
    ("Graphics", "Graphics"),
    ("AudioVideo", "Music & Video"),
    ("Audio", "Music & Video"),
    ("Video", "Music & Video"),
    ("Office", "Productivity"),
    ("Education", "Education"),
    ("Science", "Education"),
    ("Network", "Internet"),
    ("Settings", "Settings"),
    ("System", "System"),
    ("Utility", "Utilities"),
)


def folder_name(target: Iterable[str], dragged: Iterable[str]) -> str:
    """Suggest a folder name from the Categories of the two apps in it."""
    first, second = set(target), set(dragged)
    for pool in (first & second, first, second):
        for category, name in _CATEGORY_NAMES:
            if category in pool:
                return name
    return "Untitled"


@dataclass
class Folder:
    id: str
    name: str
    apps: list[str] = field(default_factory=list)


@dataclass
class Layout:
    pages: Pages = field(default_factory=lambda: [[]])
    folders: dict[str, Folder] = field(default_factory=dict)
    hidden: list[str] = field(default_factory=list)
    # Items with nothing to show right now (uninstalled or hidden), mapped to
    # the (page, index) they return to.
    absent: dict[str, tuple[int, int]] = field(default_factory=dict)

    # ---- persistence -------------------------------------------------

    @staticmethod
    def is_legacy(data: dict[str, Any]) -> bool:
        return "pages" not in data and any(k in data for k in ("order", "pinned", "folders", "hidden"))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Layout":
        layout = cls()
        layout.hidden = _strings(data.get("hidden"))
        for raw in data.get("folders") or []:
            if isinstance(raw, dict) and str(raw.get("id", "")).strip():
                fid = str(raw["id"]).strip()
                name = str(raw.get("name", "")).strip() or "Untitled"
                layout.folders[fid] = Folder(fid, name, _strings(raw.get("apps")))
        pages = data.get("pages")
        if isinstance(pages, list):
            layout.pages = [_strings(p) for p in pages] or [[]]
        absent = data.get("absent")
        if isinstance(absent, dict):
            for key, pos in absent.items():
                if isinstance(pos, list) and len(pos) == 2 and all(isinstance(n, int) for n in pos):
                    layout.absent[key] = (pos[0], pos[1])
        return layout

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": LAYOUT_VERSION,
            "pages": [list(p) for p in self.pages],
            "folders": [
                {"id": f.id, "name": f.name, "apps": list(f.apps)} for f in self.folders.values()
            ],
            "hidden": list(self.hidden),
            "absent": {k: list(v) for k, v in self.absent.items()},
        }

    @classmethod
    def from_legacy(cls, data: dict[str, Any], installed: Sequence[str], capacity: int) -> "Layout":
        """Convert a 1.x layout (pinned, folders, order) into pages."""
        layout = cls.from_dict({"hidden": data.get("hidden"), "folders": data.get("folders")})
        pinned = _strings(data.get("pinned"))
        by_name = {desktop_id: i for i, desktop_id in enumerate(installed)}

        def rank(desktop_id: str) -> tuple[int, int]:
            pin = pinned.index(desktop_id) if desktop_id in pinned else len(pinned)
            return (pin, by_name.get(desktop_id, len(by_name)))

        for folder in layout.folders.values():
            folder.apps.sort(key=rank)
        used = {a for f in layout.folders.values() for a in f.apps}
        loose = [a for a in installed if a not in used and a not in layout.hidden]
        items = [app_key(a) for a in sorted((a for a in loose if a in pinned), key=rank)]
        items += [folder_key(f) for f in layout.folders]
        items += [app_key(a) for a in loose if a not in pinned]

        order = {key: i for i, key in enumerate(_strings(data.get("order")))}
        items.sort(key=lambda key: order.get(key, len(order)))
        layout.pages = chunk(items, capacity) or [[]]
        return layout

    # ---- queries -----------------------------------------------------

    def find(self, key: str) -> tuple[int, int] | None:
        for number, page in enumerate(self.pages):
            if key in page:
                return number, page.index(key)
        return None

    def folder_of(self, desktop_id: str) -> Folder | None:
        return next((f for f in self.folders.values() if desktop_id in f.apps), None)

    def folder_apps(self, folder_id: str, installed: set[str]) -> list[str]:
        folder = self.folders.get(folder_id)
        if folder is None:
            return []
        return [a for a in folder.apps if a in installed and a not in self.hidden]

    # ---- keeping in step with the installed apps ---------------------

    def sync(self, installed: Sequence[str], capacity: int) -> bool:
        """Reconcile with the installed apps (given in name order).

        Returns True if anything changed.
        """
        before = self.to_dict()
        available = set(installed) - set(self.hidden)

        claimed: set[str] = set()
        for folder in self.folders.values():
            folder.apps = [a for a in dict.fromkeys(folder.apps) if a not in claimed]
            claimed.update(folder.apps)
        for fid in [f.id for f in self.folders.values() if not f.apps]:
            del self.folders[fid]

        def known(key: str) -> bool:
            if is_folder(key):
                return ident(key) in self.folders
            return key.startswith(APP) and ident(key) not in claimed

        def present(key: str) -> bool:
            if is_folder(key):
                return bool(self.folder_apps(ident(key), available))
            return ident(key) in available

        seen: set[str] = set()
        pages: Pages = []
        for number, page in enumerate(self.pages):
            kept = []
            for index, key in enumerate(page):
                if key in seen or not known(key):
                    continue
                seen.add(key)
                if present(key):
                    kept.append(key)
                else:
                    self.absent[key] = (number, index)
            pages.append(kept)
        pages = pages or [[]]

        for key, (number, index) in sorted(self.absent.items(), key=lambda kv: kv[1]):
            if not known(key) or any(key in p for p in pages):
                del self.absent[key]
            elif present(key):
                number = max(0, min(number, len(pages)))
                if number == len(pages):
                    pages.append([])
                pages[number].insert(max(0, min(index, len(pages[number]))), key)
                del self.absent[key]

        placed = {key for p in pages for key in p}
        new = [folder_key(f) for f in self.folders if folder_key(f) not in placed]
        new += [
            app_key(a)
            for a in installed
            if a in available and a not in claimed and app_key(a) not in placed
        ]
        for key in new:
            if not present(key) or key in self.absent:
                continue
            if len(pages[-1]) >= capacity:
                pages.append([])
            pages[-1].append(key)

        self.pages = [p for p in overflow(pages, capacity) if p] or [[]]
        return self.to_dict() != before

    # ---- editing -----------------------------------------------------

    def _detach(self, key: str) -> None:
        for page in self.pages:
            if key in page:
                page.remove(key)
        if not is_folder(key):
            for folder in self.folders.values():
                if ident(key) in folder.apps:
                    folder.apps.remove(ident(key))
        self.absent.pop(key, None)

    def _tidy(self) -> None:
        for fid in [f.id for f in self.folders.values() if not f.apps]:
            del self.folders[fid]
            self._detach(folder_key(fid))
        self.pages = [p for p in self.pages if p] or [[]]

    def move(self, key: str, page: int, index: int, capacity: int) -> None:
        self._detach(key)
        self.pages = moved(self.pages, key, page, index, capacity)
        self._tidy()

    def move_to_first_page(self, key: str, capacity: int) -> None:
        self.move(key, 0, 0, capacity)

    def new_folder_id(self) -> str:
        stamp = int(time.time() * 1000)
        while f"folder-{stamp}" in self.folders:
            stamp += 1
        return f"folder-{stamp}"

    def create_folder(self, desktop_ids: Sequence[str], name: str) -> str:
        """Group apps into a new folder where the first of them sits."""
        target = app_key(desktop_ids[0])
        parent = self.folder_of(desktop_ids[0])
        anchor = folder_key(parent.id) if parent else target
        fid = self.new_folder_id()
        # Take the others out first: that may shift where the anchor sits.
        for desktop_id in desktop_ids[1:]:
            self._detach(app_key(desktop_id))
        number, index = self.find(anchor) or (len(self.pages) - 1, len(self.pages[-1]))
        if parent:
            index += 1
        self._detach(target)
        self.folders[fid] = Folder(fid, name, list(dict.fromkeys(desktop_ids)))
        self.pages[number].insert(min(index, len(self.pages[number])), folder_key(fid))
        self._tidy()
        return fid

    def add_to_folder(self, desktop_id: str, folder_id: str) -> None:
        if folder_id not in self.folders:
            return
        self._detach(app_key(desktop_id))
        self.folders[folder_id].apps.append(desktop_id)
        self._tidy()

    def remove_from_folder(self, desktop_id: str, capacity: int) -> None:
        """Take an app out of its folder and place it right after the folder."""
        folder = self.folder_of(desktop_id)
        if folder is None:
            return
        position = self.find(folder_key(folder.id))
        number, index = position or (len(self.pages) - 1, len(self.pages[-1]) - 1)
        self.move(app_key(desktop_id), number, index + 1, capacity)

    def reorder_in_folder(
        self, folder_id: str, desktop_id: str, index: int, visible: Sequence[str]
    ) -> None:
        """Move an app to ``index`` among the folder's visible apps."""
        folder = self.folders.get(folder_id)
        if folder is None or desktop_id not in visible:
            return
        order = [a for a in visible if a != desktop_id]
        order.insert(max(0, min(index, len(order))), desktop_id)
        replacement = iter(order)
        shown = set(visible)
        folder.apps = [next(replacement) if a in shown else a for a in folder.apps]

    def dissolve_folder(self, folder_id: str, capacity: int) -> None:
        folder = self.folders.pop(folder_id, None)
        if folder is None:
            return
        key = folder_key(folder_id)
        number, index = self.find(key) or (len(self.pages) - 1, len(self.pages[-1]))
        self._detach(key)
        self.pages[number][index:index] = [app_key(a) for a in folder.apps]
        self.pages = overflow(self.pages, capacity)
        self._tidy()

    def rename_folder(self, folder_id: str, name: str) -> None:
        if folder_id in self.folders and name.strip():
            self.folders[folder_id].name = name.strip()

    def hide(self, desktop_id: str) -> None:
        if desktop_id not in self.hidden:
            self.hidden.append(desktop_id)
        key = app_key(desktop_id)
        position = self.find(key)
        if position:
            self.pages[position[0]].remove(key)
            self.absent[key] = position

    def unhide_all(self) -> None:
        self.hidden.clear()

    def reset(self, sort_key: Callable[[str], str], capacity: int) -> None:
        """Arrange every top-level item alphabetically, keeping folders."""
        items = sorted((k for p in self.pages for k in p), key=sort_key)
        self.pages = chunk(items, capacity) or [[]]
        self.absent.clear()


def _strings(value: Any) -> list[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def usage_order(pages: Pages, score: Callable[[str], tuple], capacity: int) -> Pages:
    """The "most used" view: folders first, then apps ordered by ``score``."""
    items = [k for p in pages for k in p]
    folders = [k for k in items if is_folder(k)]
    apps = sorted((k for k in items if not is_folder(k)), key=score)
    return chunk(folders + apps, capacity) or [[]]
