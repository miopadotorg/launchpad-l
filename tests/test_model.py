import unittest

from launchpad_l.model import (
    NEW_FOR_SECONDS,
    History,
    Layout,
    app_key,
    folder_key,
    folder_name,
    gathered,
    moved,
    overflow,
    usage_order,
)


def apps(*names):
    return [app_key(n) for n in names]


def make(installed, capacity=4):
    layout = Layout()
    layout.sync(installed, capacity)
    return layout


class PagingTests(unittest.TestCase):
    def test_overflow_cascades_to_following_pages(self):
        self.assertEqual(overflow([[1, 2, 3], [4, 5]], 2), [[1, 2], [3, 4], [5]])

    def test_move_to_full_page_pushes_last_item_on(self):
        pages = [apps("a", "b"), apps("c", "d")]
        self.assertEqual(
            moved(pages, app_key("a"), 1, 0, 2),
            [apps("b"), apps("a", "c"), apps("d")],
        )

    def test_move_within_page_uses_final_index(self):
        pages = [apps("a", "b", "c", "d")]
        self.assertEqual(moved(pages, app_key("a"), 0, 2, 4), [apps("b", "c", "a", "d")])
        self.assertEqual(moved(pages, app_key("d"), 0, 0, 4), [apps("d", "a", "b", "c")])


class SyncTests(unittest.TestCase):
    def test_first_run_pages_apps_in_order(self):
        layout = make(list("abcdef"))
        self.assertEqual(layout.pages, [apps("a", "b", "c", "d"), apps("e", "f")])

    def test_new_apps_go_to_the_end(self):
        layout = make(list("bcd"))
        self.assertTrue(layout.sync(list("abcd"), 4))
        self.assertEqual(layout.pages, [apps("b", "c", "d", "a")])

    def test_unchanged_reports_false(self):
        layout = make(list("abc"))
        self.assertFalse(layout.sync(list("abc"), 4))

    def test_removal_leaves_gap_on_that_page_only(self):
        layout = make(list("abcdef"))
        layout.sync(list("acdef"), 4)
        self.assertEqual(layout.pages, [apps("a", "c", "d"), apps("e", "f")])

    def test_reinstalled_app_returns_to_its_place(self):
        layout = make(list("abcdef"))
        layout.sync(list("acdef"), 4)
        layout.sync(list("abcdef"), 4)
        self.assertEqual(layout.pages[0], apps("a", "b", "c", "d"))

    def test_hidden_app_returns_to_its_place(self):
        layout = make(list("abcd"))
        layout.hide("b")
        layout.sync(list("abcd"), 4)
        self.assertEqual(layout.pages, [apps("a", "c", "d")])
        layout.unhide_all()
        layout.sync(list("abcd"), 4)
        self.assertEqual(layout.pages, [apps("a", "b", "c", "d")])

    def test_position_survives_a_round_trip_through_json(self):
        layout = make(list("abcd"))
        layout.sync(list("acd"), 4)
        restored = Layout.from_dict(layout.to_dict())
        restored.sync(list("abcd"), 4)
        self.assertEqual(restored.pages, [apps("a", "b", "c", "d")])

    def test_smaller_grid_reflows(self):
        layout = make(list("abcd"))
        layout.sync(list("abcd"), 2)
        self.assertEqual(layout.pages, [apps("a", "b"), apps("c", "d")])


class FolderTests(unittest.TestCase):
    def test_create_folder_takes_the_target_position(self):
        layout = make(list("abcd"))
        fid = layout.create_folder(["c", "a"], "Games")
        self.assertEqual(layout.pages, [["app:b", folder_key(fid), "app:d"]])
        self.assertEqual(layout.folders[fid].apps, ["c", "a"])

    def test_add_and_remove(self):
        layout = make(list("abcd"))
        fid = layout.create_folder(["a", "b"], "F")
        layout.add_to_folder("d", fid)
        self.assertEqual(layout.folders[fid].apps, ["a", "b", "d"])
        layout.remove_from_folder("b", 4)
        self.assertEqual(layout.pages, [[folder_key(fid), "app:b", "app:c"]])

    def test_removing_the_last_app_deletes_the_folder(self):
        layout = make(list("abc"))
        fid = layout.create_folder(["a", "b"], "F")
        layout.remove_from_folder("a", 4)
        layout.remove_from_folder("b", 4)
        self.assertEqual(layout.folders, {})
        self.assertEqual(sorted(layout.pages[0]), apps("a", "b", "c"))

    def test_dissolve_overflows(self):
        layout = make(list("abcde"))
        fid = layout.create_folder(["a", "b"], "F")
        layout.sync(list("abcde"), 4)
        layout.dissolve_folder(fid, 4)
        self.assertEqual(layout.pages, [apps("a", "b", "c", "d"), apps("e")])

    def test_folder_of_uninstalled_apps_is_hidden_then_restored(self):
        layout = make(list("abc"))
        fid = layout.create_folder(["a", "b"], "F")
        layout.sync(["c"], 4)
        self.assertEqual(layout.pages, [apps("c")])
        layout.sync(list("abc"), 4)
        self.assertEqual(layout.pages, [[folder_key(fid), "app:c"]])

    def test_reorder_keeps_invisible_apps_in_place(self):
        layout = make(list("abc"))
        fid = layout.create_folder(["a", "b", "c"], "F")
        layout.reorder_in_folder(fid, "c", 0, ["a", "c"])
        self.assertEqual(layout.folders[fid].apps, ["c", "b", "a"])

    def test_app_is_never_listed_twice(self):
        layout = Layout.from_dict(
            {
                "pages": [["app:a", "app:a", "folder:f"], ["app:b"]],
                "folders": [{"id": "f", "name": "F", "apps": ["b", "b"]}],
            }
        )
        layout.sync(["a", "b"], 4)
        self.assertEqual(layout.pages, [["app:a", "folder:f"]])
        self.assertEqual(layout.folders["f"].apps, ["b"])

    def test_folder_names_follow_categories(self):
        self.assertEqual(folder_name(["Game"], ["Game", "Network"]), "Games")
        self.assertEqual(folder_name([], ["Development"]), "Developer")
        self.assertEqual(folder_name([], []), "Untitled")


class LegacyTests(unittest.TestCase):
    def test_pins_folders_and_custom_order_are_kept(self):
        data = {
            "pinned": ["d"],
            "hidden": ["e"],
            "folders": [{"id": "f1", "name": "Tools", "apps": ["c", "b"]}],
            "order": [],
        }
        self.assertTrue(Layout.is_legacy(data))
        layout = Layout.from_legacy(data, list("abcde"), 10)
        self.assertEqual(layout.pages, [["app:d", "folder:f1", "app:a"]])
        self.assertEqual(layout.folders["f1"].apps, ["b", "c"])
        self.assertEqual(layout.hidden, ["e"])

        data["order"] = ["app:a", "folder:f1", "app:d"]
        layout = Layout.from_legacy(data, list("abcde"), 10)
        self.assertEqual(layout.pages, [["app:a", "folder:f1", "app:d"]])

    def test_current_format_is_not_legacy(self):
        self.assertFalse(Layout.is_legacy(Layout().to_dict()))


class OrderTests(unittest.TestCase):
    def test_usage_order_puts_folders_first(self):
        pages = [["app:a", "folder:f", "app:b"]]
        score = {"app:a": 1, "app:b": 0}
        self.assertEqual(usage_order(pages, score.get, 2), [["folder:f", "app:b"], ["app:a"]])


class GatherTests(unittest.TestCase):
    def test_selected_icons_follow_the_dragged_one(self):
        pages = [apps("a", "b", "c"), apps("d", "e")]
        self.assertEqual(
            gathered(pages, app_key("b"), apps("e", "a"), 3),
            [apps("b", "e", "a"), apps("c", "d")],
        )


class NewAppTests(unittest.TestCase):
    def test_only_apps_installed_later_are_new(self):
        layout = Layout()
        layout.sync(["a", "b"], 4, now=100, mark_new=True)
        self.assertEqual(layout.new, {})
        layout.sync(["a", "b", "c"], 4, now=200, mark_new=True)
        self.assertEqual(layout.new, {"c": 200})
        self.assertEqual(Layout.from_dict(layout.to_dict()).new, {"c": 200})

    def test_new_wears_off_and_goes_with_the_app(self):
        layout = make(["a"])
        layout.sync(["a", "b", "c"], 4, now=0, mark_new=True)
        layout.sync(["a", "b"], 4, now=1)
        self.assertEqual(layout.new, {"b": 0})
        layout.sync(["a", "b"], 4, now=NEW_FOR_SECONDS + 1)
        self.assertEqual(layout.new, {})


class OrganizeTests(unittest.TestCase):
    def test_files_apps_by_category(self):
        names = ["g1", "g2", "g3", "o1", "w1", "x"]
        layout = make([*names, "w0"], 9)
        web = layout.create_folder(["w0"], "internet")
        kinds = {"g": "Games", "o": "Productivity", "w": "Internet"}
        filed = layout.organize(lambda a: kinds.get(a[0]), ["g2"], 9)
        # Two games are left without g2: too few for a folder.
        self.assertEqual(filed, 1)
        self.assertEqual(layout.folders[web].apps, ["w0", "w1"])
        self.assertEqual(layout.pages[0][:2], [app_key("g2"), folder_key(web)])
        filed = layout.organize(lambda a: kinds.get(a[0]), [], 9)
        self.assertEqual(filed, 3)
        games = next(f for f in layout.folders.values() if f.name == "Games")
        self.assertCountEqual(games.apps, ["g1", "g2", "g3"])
        everything = [k for p in layout.pages for k in p]
        self.assertEqual(len(everything), len(set(everything)))
        self.assertFalse(layout.sync([*names, "w0"], 9))


class HistoryTests(unittest.TestCase):
    def test_undo_and_redo(self):
        layout = make(["a", "b", "c"])
        history = History(layout)
        self.assertFalse(history.undo(layout))
        layout.hide("a")
        history.record(layout)
        layout.create_folder(["b", "c"], "F")
        history.record(layout)
        history.record(layout)  # nothing changed: no extra step
        final = layout.arrangement()

        self.assertTrue(history.undo(layout))
        self.assertEqual(layout.pages, [apps("b", "c")])
        self.assertTrue(history.undo(layout))
        self.assertEqual(layout.pages, [apps("a", "b", "c")])
        self.assertEqual(layout.hidden, [])
        self.assertFalse(history.can_undo)
        history.redo(layout)
        history.redo(layout)
        self.assertEqual(layout.arrangement(), final)
        self.assertFalse(history.can_redo)

    def test_undo_keeps_an_app_installed_in_between(self):
        layout = make(["a", "b"])
        history = History(layout)
        layout.move(app_key("b"), 0, 0, 4)
        history.record(layout)
        layout.sync(["a", "b", "c"], 4, mark_new=True)
        history.follow(layout)
        history.undo(layout)
        layout.sync(["a", "b", "c"], 4)
        self.assertEqual(layout.pages, [apps("a", "b", "c")])
        self.assertIn("c", layout.new)


if __name__ == "__main__":
    unittest.main()
