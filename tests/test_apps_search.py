import unittest

from launchpad_l import apps, search
from launchpad_l.apps import AppEntry

from .helpers import TempHomeCase

DESKTOP = """[Desktop Entry]
Type=Application
Name=Files
Name[de]=Dateien
Comment=Browse; your folders
Exec=nautilus --new-window %U
Icon=files
Categories=System;FileManager;
"""


class ParseTests(TempHomeCase):
    def parse(self, text, **kwargs):
        return apps.parse_desktop_file(self.write("a.desktop", text), "a.desktop", **kwargs)

    def test_localized_name_keeps_original_searchable(self):
        status, entry = self.parse(DESKTOP, locales=["de_DE", "de"])
        self.assertEqual((status, entry.name, entry.untranslated_name), ("ok", "Dateien", "Files"))
        self.assertEqual(entry.categories, ("System", "FileManager"))
        self.assertGreater(search.match_score("files", entry), 0)

    def test_only_show_in(self):
        text = DESKTOP + "OnlyShowIn=GNOME;\n"
        self.assertEqual(self.parse(text, desktops=frozenset({"sway"}))[0], "hidden")
        self.assertEqual(self.parse(text, desktops=frozenset({"gnome"}))[0], "ok")
        self.assertEqual(self.parse(text)[0], "ok")

    def test_no_display_and_missing_try_exec(self):
        self.assertEqual(self.parse(DESKTOP + "NoDisplay=true\n")[0], "hidden")
        self.assertEqual(self.parse(DESKTOP + "TryExec=/nope\n")[0], "skip")

    def test_user_directory_overrides_system(self):
        self.write("data/applications/x.desktop", "[Desktop Entry]\nName=Mine\nExec=a\n")
        self.write("sys/applications/x.desktop", "[Desktop Entry]\nName=Theirs\nExec=b\n")
        found = apps.scan(self.paths, {"XDG_DATA_DIRS": str(self.root / "sys")})
        self.assertIn("Mine", [e.name for e in found])
        self.assertNotIn("Theirs", [e.name for e in found])

    def test_locale_keys(self):
        self.assertEqual(
            apps.locale_keys({"LANG": "de_DE.UTF-8"}),
            ["de_DE", "de"],
        )
        self.assertEqual(apps.locale_keys({"LANG": "C.UTF-8", "LANGUAGE": "de"}), [])


class ExecTests(unittest.TestCase):
    def test_field_codes(self):
        entry = AppEntry("a", "My App", 'run --title "%c" %i %F 100%% %u', icon="ico")
        self.assertEqual(
            apps.build_argv(entry), ["run", "--title", "My App", "--icon", "ico", "100%"]
        )

    def test_terminal_apps(self):
        entry = AppEntry("a", "Top", "top -d 1", terminal=True)
        self.assertEqual(apps.build_argv(entry, ["foot"]), ["foot", "-e", "top", "-d", "1"])
        self.assertEqual(
            apps.build_argv(entry, ["xfce4-terminal"]), ["xfce4-terminal", "-x", "top", "-d", "1"]
        )


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.entries = [
            AppEntry(n, n, "x", generic_name=g)
            for n, g in (
                ("Firefox", "Web Browser"),
                ("Files", "File Manager"),
                ("Visual Studio Code", "Text Editor"),
                ("Pokémon", "Game"),
                ("LibreOffice Writer", "Word Processor"),
            )
        ]

    def names(self, query, usage=None):
        return [e.name for e in search.rank(query, self.entries, usage or {}, now=1000.0)]

    def test_prefix_word_and_initials(self):
        self.assertEqual(self.names("fi")[:2], ["Files", "Firefox"])
        self.assertEqual(self.names("writer"), ["LibreOffice Writer"])
        self.assertEqual(self.names("vsc"), ["Visual Studio Code"])

    def test_accents_and_generic_name(self):
        self.assertEqual(self.names("pokemon"), ["Pokémon"])
        self.assertEqual(self.names("browser"), ["Firefox"])

    def test_unrelated_text_does_not_match(self):
        self.assertEqual(self.names("zzz"), [])
        self.assertEqual(self.names("x"), ["Firefox"])

    def test_usage_breaks_ties(self):
        usage = {"Firefox": {"count": 20, "last": 999.0}}
        self.assertEqual(self.names("fi", usage)[0], "Firefox")


if __name__ == "__main__":
    unittest.main()
