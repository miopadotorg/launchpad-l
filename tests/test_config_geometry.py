import json
import unittest
from pathlib import Path

from launchpad_l import config, geometry, wallpaper
from launchpad_l.config import Config

from .helpers import TempHomeCase

V1 = {
    "grid_columns": 6,
    "grid_rows": 4,
    "icon_size": 56,
    "corner_radius": 30,
    "animation_duration_ms": 240,
    "background": {
        "mode": "solid",
        "value": "rgba(22, 24, 34, 0.72)",
        "blur_radius": 0,
        "overlay_opacity": 0.0,
    },
    "sort_mode": "alpha",
    "fullscreen": False,
    "close_on_focus_loss": False,
}


class ConfigTests(TempHomeCase):
    def test_shipped_config_matches_the_defaults(self):
        shipped = Path(__file__).resolve().parent.parent / "config" / "config.json"
        self.assertEqual(json.loads(shipped.read_text(encoding="utf-8")), config.DEFAULTS)

    def test_v1_defaults_move_forward_and_choices_stay(self):
        path = self.write("config/launchpad/config.json", json.dumps(V1))
        cfg = Config(self.paths)
        cfg.load()
        self.assertEqual((cfg["grid_columns"], cfg["grid_rows"]), (7, 5))
        self.assertEqual(cfg["background"]["mode"], "wallpaper")
        self.assertTrue(cfg["fullscreen"])
        self.assertEqual(cfg["corner_radius"], 30)
        self.assertFalse(cfg["close_on_focus_loss"])
        self.assertEqual(json.loads(path.with_name("config.json.v1.bak").read_text()), V1)

    def test_current_config_keeps_values_that_were_old_defaults(self):
        self.write(
            "config/launchpad/config.json",
            json.dumps({"config_version": 2, "grid_columns": 6, "fullscreen": False}),
        )
        cfg = Config(self.paths)
        cfg.load()
        self.assertEqual((cfg["grid_columns"], cfg["fullscreen"]), (6, False))

    def test_bad_values_fall_back(self):
        cfg = config.sanitize(
            {"grid_columns": "lots", "grid_rows": 99, "icon_size": True, "sort_mode": "?",
             "background": {"mode": "nope"}, "font_family": 'x"; }'}
        )
        self.assertEqual((cfg["grid_columns"], cfg["grid_rows"], cfg["icon_size"]), (7, 10, 0))
        self.assertEqual(cfg["sort_mode"], "manual")
        self.assertEqual(cfg["background"]["mode"], "wallpaper")
        self.assertEqual(cfg["font_family"], "x")

    def test_malformed_file_is_preserved(self):
        path = self.write("config/launchpad/config.json", "{ oops")
        cfg = Config(self.paths)
        cfg.load()
        cfg.set("fullscreen", False)
        self.assertEqual(path.with_name("config.json.broken").read_text(), "{ oops")

    def test_symlinked_config_stays_a_symlink(self):
        real = self.write("dotfiles/config.json", json.dumps({"config_version": 2}))
        link = self.paths.config_file
        link.parent.mkdir(parents=True)
        link.symlink_to(real)
        cfg = Config(self.paths)
        cfg.load()
        cfg.set("grid_columns", 5)
        self.assertTrue(link.is_symlink())
        self.assertEqual(json.loads(real.read_text())["grid_columns"], 5)

    def test_preset_cycle(self):
        cfg = Config(self.paths)
        cfg.load()
        self.assertEqual(cfg.next_preset()["name"], "Obsidian Glass")
        self.assertEqual(cfg["background"]["mode"], "solid")


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.m = geometry.grid_metrics(1920, 1080, 7, 5, top=120, bottom=80, side=150)
        self.items = list("abcdefgh")

    def at(self, slot, dx=0.0):
        x, y = self.m.icon_center(slot)
        return x + dx, y

    def intent(self, slot, dx, dragged, can_merge=True):
        x, y = self.at(slot, dx)
        return geometry.drop_intent(self.m, x, y, self.items, dragged, can_merge)

    def test_grid_fits_the_window(self):
        for size in ((1920, 1080), (1366, 768), (800, 600), (3840, 2160), (1080, 1920)):
            m = geometry.grid_metrics(*size, 7, 5, top=90, bottom=60, side=40)
            last_x, last_y = m.tile_origin(m.capacity - 1)
            self.assertLessEqual(last_x + m.tile_w, size[0] + 1, size)
            self.assertLessEqual(last_y + m.tile_h, size[1] - 60 + 1, size)

    def test_tile_hit_and_gap(self):
        self.assertEqual(self.m.tile_at(*self.at(9)), 9)
        x, y = self.m.cell_origin(9)
        self.assertIsNone(self.m.tile_at(x + 1, y + 1))

    def test_centre_offers_a_folder(self):
        self.assertEqual(self.intent(2, 0, "a"), ("merge", "c"))
        self.assertEqual(self.intent(2, 0, "a", can_merge=False), ("move", 2))

    def test_passing_the_centre_moves_the_icon_aside(self):
        far = self.m.icon
        self.assertEqual(self.intent(2, far, "a"), ("move", 2))
        self.assertEqual(self.intent(2, -far, "f"), ("move", 2))

    def test_resting_in_a_gap_opens_it(self):
        far = self.m.icon
        # Coming from the left, stop before icon 2: it stays, icon 1 steps back.
        self.assertEqual(self.intent(2, -far, "a"), ("move", 1))
        self.assertEqual(self.intent(2, far, "f"), ("move", 3))
        # Next to its own gap there is nothing to do.
        self.assertEqual(self.intent(1, -far, "a"), ("none", None))

    def test_the_gap_stays_in_the_hovered_row(self):
        items = [f"app{i}" for i in range(14)]
        x, y = self.m.icon_center(7)
        intent = geometry.drop_intent(self.m, x - self.m.icon, y, items, "app1", True)
        self.assertEqual(intent, ("move", 7))

    def test_approaching_an_icon_from_above_holds_still(self):
        x, y = self.at(2)
        intent = geometry.drop_intent(self.m, x, y - self.m.icon * 0.6, self.items, "a", True)
        self.assertEqual(intent, ("none", None))

    def test_from_another_page_and_empty_slots(self):
        self.assertEqual(self.intent(2, -self.m.icon, "z"), ("move", 2))
        self.assertEqual(self.intent(2, self.m.icon, "z"), ("move", 3))
        self.assertEqual(self.intent(20, 0, "z"), ("move", 8))
        self.assertEqual(self.intent(20, 0, "a"), ("move", 7))
        self.assertEqual(self.intent(20, 0, "h"), ("none", None))

    def test_folder_columns(self):
        self.assertEqual([geometry.folder_columns(n, 7) for n in (1, 2, 5, 9, 40)], [3, 3, 4, 5, 7])


class WallpaperParserTests(unittest.TestCase):
    def test_parsers(self):
        self.assertEqual(wallpaper.from_swaybg(["swaybg", "-o", "*", "-i", "/a.png"]), "/a.png")
        self.assertEqual(wallpaper.from_swww("DP-1: ..., currently displaying: image: /b.jpg"), "/b.jpg")
        self.assertEqual(wallpaper.from_hyprpaper("preload = /c.png\nwallpaper = ,/d.png\n"), "/d.png")
        self.assertEqual(wallpaper.from_sway_config('output * bg "/e f.png" fill\n'), "/e f.png")
        self.assertEqual(wallpaper.from_waypaper("[Settings]\nwallpaper = ~/g.png\n"), "~/g.png")
        self.assertEqual(wallpaper.from_cosmic('source: Path("/h.png"),'), "/h.png")
        self.assertEqual(wallpaper.from_plasma("[x]\nImage=file:///i.png\n"), "file:///i.png")


if __name__ == "__main__":
    unittest.main()
