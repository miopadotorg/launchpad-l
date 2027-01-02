"""Grid measurements, hit testing and drag-and-drop zones. Pure math, no GTK."""

from __future__ import annotations

from dataclasses import dataclass

MERGE_ZONE = 0.42  # of the icon size, either side of an icon's centre


@dataclass(frozen=True)
class GridMetrics:
    cols: int
    rows: int
    cell_w: float
    cell_h: float
    origin_x: float
    origin_y: float
    icon: int
    tile_w: int
    tile_h: int

    @property
    def capacity(self) -> int:
        return self.cols * self.rows

    def cell_origin(self, slot: int) -> tuple[float, float]:
        row, col = divmod(slot, self.cols)
        return self.origin_x + col * self.cell_w, self.origin_y + row * self.cell_h

    def tile_origin(self, slot: int) -> tuple[float, float]:
        x, y = self.cell_origin(slot)
        return x + (self.cell_w - self.tile_w) / 2, y + (self.cell_h - self.tile_h) / 2

    def icon_center(self, slot: int) -> tuple[float, float]:
        x, y = self.tile_origin(slot)
        return x + self.tile_w / 2, y + TILE_PADDING + self.icon / 2

    def slot_at(self, x: float, y: float) -> int:
        """The cell under a point, clamped to the grid."""
        col = int((x - self.origin_x) // self.cell_w)
        row = int((y - self.origin_y) // self.cell_h)
        col = max(0, min(self.cols - 1, col))
        row = max(0, min(self.rows - 1, row))
        return row * self.cols + col

    def tile_at(self, x: float, y: float) -> int | None:
        """The slot whose icon or label is under a point, if any."""
        slot = self.slot_at(x, y)
        tx, ty = self.tile_origin(slot)
        if tx <= x < tx + self.tile_w and ty <= y < ty + self.tile_h:
            return slot
        return None


TILE_PADDING = 8
LABEL_GAP = 6


def grid_metrics(
    width: int,
    height: int,
    cols: int,
    rows: int,
    icon_size: int = 0,
    top: int = 0,
    bottom: int = 0,
    side: int = 0,
    label_height: int = 20,
) -> GridMetrics:
    """Fit a ``cols`` x ``rows`` grid into a window.

    ``icon_size`` 0 means "scale with the screen". The grid never changes shape;
    icons shrink when the space is too small for them.
    """
    width, height = max(1, width), max(1, height)
    area_w = max(1, width - 2 * side)
    area_h = max(1, height - top - bottom)
    wanted = icon_size or max(48, min(128, round(min(height * 0.095, width * 0.056))))
    chrome = label_height + LABEL_GAP + 2 * TILE_PADDING
    cell_w = min(area_w / cols, wanted * 2.3)
    cell_h = min(area_h / rows, wanted * 2.1)
    icon = int(max(24, min(wanted, cell_w * 0.68, cell_h - chrome)))
    tile_w = int(max(icon + 2 * TILE_PADDING, min(cell_w - 4, icon * 1.55)))
    return GridMetrics(
        cols=cols,
        rows=rows,
        cell_w=cell_w,
        cell_h=cell_h,
        origin_x=(width - cell_w * cols) / 2,
        origin_y=top + (area_h - cell_h * rows) / 2,
        icon=icon,
        tile_w=tile_w,
        tile_h=int(icon + chrome),
    )


def drop_intent(
    metrics: GridMetrics,
    x: float,
    y: float,
    items: list[str],
    dragged: str,
    can_merge: bool,
) -> tuple[str, int | str | None]:
    """What releasing the dragged icon at (x, y) of a page should do.

    ``items`` is the page as currently shown, including the dragged icon's gap
    if it is on this page. Returns ("move", index), ("merge", key) or
    ("none", None). Reaching an icon's centre offers a folder; anywhere else
    the others make room for the icon between the two it is hovering between.
    """
    slot = metrics.slot_at(x, y)
    current = items.index(dragged) if dragged in items else None
    if slot >= len(items):
        end = len(items) - 1 if current is not None else len(items)
        return ("none", None) if current == end else ("move", end)
    other = items[slot]
    if other == dragged:
        return ("none", None)
    cx, cy = metrics.icon_center(slot)
    dx, dy = x - cx, y - cy
    zone = metrics.icon * MERGE_ZONE
    if can_merge and abs(dx) <= zone:
        # Above or below the icon: hold still so it can still be reached.
        return ("merge", other) if abs(dy) <= zone else ("none", None)
    index = slot if dx < 0 else slot + 1
    if current is not None and current < index:
        index -= 1  # its own gap closes up first
    row = slot - slot % metrics.cols
    index = min(max(index, row), row + metrics.cols - 1)  # stay in the hovered row
    return ("none", None) if index == current else ("move", index)


def folder_columns(count: int, max_columns: int) -> int:
    """Columns for an open folder: roughly twice as wide as tall."""
    columns = 1
    while columns * columns < 2 * count:
        columns += 1
    return max(min(3, max_columns), min(max_columns, columns))
