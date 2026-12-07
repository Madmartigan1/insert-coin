"""Start on login, and the AppImage's menu entry and insert-coin command (insertcoin/desktop.py)."""
import os, shutil, sys, unittest
from unittest import mock
import support as S
from insertcoin import desktop, setup
from insertcoin.app import check_options


def touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True); open(path, "a").close(); return path


class StartOnLogin(unittest.TestCase):
    def setUp(self): S.reset()

    def test_on_and_off(self):
        self.assertFalse(desktop.autostart_on())
        self.assertEqual(desktop.autostart_command("on")[1], 0)
        self.assertTrue(desktop.autostart_on())
        self.assertIn("X-GNOME-Autostart-enabled=true", open(desktop.AUTOSTART).read())
        self.assertIn("is on", desktop.autostart_command(None)[0])
        desktop.autostart_command("off")
        self.assertFalse(os.path.exists(desktop.AUTOSTART))
        self.assertIn("is off", desktop.autostart_command(None)[0])

    def test_switched_off_by_the_desktop_counts_as_off(self):
        os.makedirs(os.path.dirname(desktop.AUTOSTART), exist_ok=True)
        open(desktop.AUTOSTART, "w").write("[Desktop Entry]\nExec=insert-coin\nHidden=true\n")
        self.assertFalse(desktop.autostart_on())

    def test_the_option(self):
        self.assertIsNone(check_options(["--autostart", "on"]))
        self.assertIsNone(check_options(["--autostart", "off"]))
        self.assertIsNone(check_options(["--autostart"]))                     # says which it is
        self.assertEqual(check_options(["--autostart", "maybe"])[1], 2)
        self.assertIn("--autostart", check_options(["--help"])[0])

    def test_paths_with_spaces_are_quoted(self):
        self.assertEqual(desktop.quote("/home/me/My Games/Insert Coin.AppImage"), '"/home/me/My Games/Insert Coin.AppImage"')
        self.assertEqual(desktop.quote("/opt/insert-coin"), "/opt/insert-coin")
        self.assertEqual(desktop.quote('/a "b"'), '"/a \\"b\\""')


@unittest.skipUnless(sys.platform.startswith("linux"), "the AppImage and its menu entry are Linux only")
class AppImage(unittest.TestCase):
    def setUp(self):
        S.reset()
        self.image = touch(f"{S.TMP}/Apps/Insert Coin-x86_64.AppImage")
        self.env = mock.patch.dict(os.environ, {"APPIMAGE": self.image}); self.env.start()
        self.addCleanup(self.env.stop)

    def test_not_an_appimage_changes_nothing(self):
        with mock.patch.dict(os.environ, {"APPIMAGE": ""}):
            self.assertEqual(desktop.integrate(), [])
        self.assertFalse(os.path.exists(desktop.MENU_ENTRY) or os.path.lexists(desktop.BIN))

    def test_menu_entry_icon_and_command(self):
        done = desktop.integrate()
        self.assertIn("menu entry", done); self.assertIn("insert-coin command", done)
        text = open(desktop.MENU_ENTRY).read()
        self.assertIn(f'Exec="{self.image}"', text)
        self.assertEqual(os.readlink(desktop.BIN), self.image)
        if os.path.isfile(desktop.OUR_ICON):
            self.assertIn("icon", done); self.assertIn(f"Icon={desktop.ICON}", text)
        self.assertEqual(desktop.integrate(), [])                             # nothing to do the second time

    def test_a_moved_appimage_is_followed(self):
        desktop.integrate(); desktop.set_autostart(True)
        moved = touch(f"{S.TMP}/Elsewhere/Insert Coin-x86_64.AppImage")
        with mock.patch.dict(os.environ, {"APPIMAGE": moved}):
            done = desktop.integrate()
        self.assertIn("start on login (moved)", done)
        self.assertEqual(os.readlink(desktop.BIN), moved)
        self.assertIn(moved, open(desktop.MENU_ENTRY).read())
        self.assertIn(moved, open(desktop.AUTOSTART).read())

    def test_entries_made_another_way_are_left_alone(self):
        os.makedirs(os.path.dirname(desktop.MENU_ENTRY), exist_ok=True)
        open(desktop.MENU_ENTRY, "w").write("[Desktop Entry]\nExec=/home/me/my-own-launcher\n")
        touch(desktop.BIN)                                                  # a real file, not our link
        desktop.integrate()
        self.assertEqual(open(desktop.MENU_ENTRY).read(), "[Desktop Entry]\nExec=/home/me/my-own-launcher\n")
        self.assertFalse(os.path.islink(desktop.BIN))

    def test_the_background_run_starts_the_appimage_again(self):
        started = []
        class P:
            pid = 4321
            def __init__(self, cmd, **kw): started.append(cmd)
        with mock.patch("subprocess.Popen", P):
            setup.start_background([f"{S.TMP}/Games"], art=False)
        self.assertEqual(started, [[self.image, "--finish-setup", f"{S.TMP}/Games"]])


if __name__ == "__main__":
    unittest.main()
