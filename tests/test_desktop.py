"""Start on login, and the AppImage's menu entry and insert-coin command (insertcoin/desktop.py)."""
import os, shutil, subprocess, sys, unittest
from unittest import mock
import support as S
from insertcoin import desktop, setup
from insertcoin.app import check_options


def touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True); open(path, "a").close(); return path


class StartOnLogin(unittest.TestCase):
    """The Linux route (an autostart .desktop file), tried on every system."""
    def setUp(self):
        S.reset()
        p = mock.patch.object(desktop, "WINDOWS", False); p.start(); self.addCleanup(p.stop)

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


@unittest.skipUnless(sys.platform == "win32", "Windows' registry")
class StartOnLoginOnWindows(unittest.TestCase):
    """The Run key's "Insert Coin" value (in the tests' own key: support.py), and the player's switch in Windows'
    Startup apps, which Insert Coin reads but never changes."""
    def setUp(self):
        import winreg
        self.winreg = winreg
        desktop.set_autostart(False); self.approve(None)

    tearDown = setUp

    def approve(self, first_byte):
        """What Windows writes when the player switches it in Startup apps (None: never touched)."""
        w = self.winreg
        if first_byte is None:
            try:
                with w.OpenKey(w.HKEY_CURRENT_USER, desktop.APPROVED_KEY, 0, w.KEY_SET_VALUE) as k: w.DeleteValue(k, "Insert Coin")
            except OSError: pass
            return
        with w.CreateKey(w.HKEY_CURRENT_USER, desktop.APPROVED_KEY) as k:
            w.SetValueEx(k, "Insert Coin", 0, w.REG_BINARY, bytes([first_byte, 0, 0, 0]) + bytes(range(8)))

    def approved(self):
        w = self.winreg
        try:
            with w.OpenKey(w.HKEY_CURRENT_USER, desktop.APPROVED_KEY) as k: return w.QueryValueEx(k, "Insert Coin")[0]
        except OSError: return None

    def test_on_and_off(self):
        self.assertFalse(desktop.autostart_on())
        self.assertEqual(desktop.autostart_command("on")[1], 0)
        self.assertTrue(desktop.autostart_on())
        cmd = desktop.run_value()
        self.assertIn("pythonw.exe", cmd.lower()); self.assertIn("insert_coin.py", cmd)     # no console window
        self.assertFalse(os.path.exists(desktop.AUTOSTART))                                 # no Linux file
        self.assertIn("is on", desktop.autostart_command(None)[0])
        desktop.autostart_command("off")
        self.assertEqual(desktop.run_value(), ""); self.assertIn("is off", desktop.autostart_command(None)[0])

    def test_switched_off_in_windows_is_the_players_choice(self):
        desktop.set_autostart(True); self.approve(2)                    # on in Startup apps
        self.assertTrue(desktop.autostart_on())
        self.approve(3); before = self.approved()                       # switched off there
        self.assertFalse(desktop.autostart_on())
        self.assertIn("Settings > Apps > Startup", desktop.autostart_command(None)[0])
        msg, code = desktop.autostart_command("on")
        self.assertEqual(code, 0); self.assertIn("Settings > Apps > Startup", msg)
        self.assertEqual(self.approved(), before)                       # Windows' record never changed
        desktop.autostart_command("off")
        self.assertEqual(desktop.run_value(), ""); self.assertEqual(self.approved(), before)

    def test_the_setup_doesnt_ask_again(self):
        desktop.set_autostart(True); self.approve(3)
        asked = []
        setup.ask_autostart(lambda q: asked.append(q) or "y")
        self.assertEqual(asked, [])
        from types import SimpleNamespace
        from insertcoin.firstrun import FirstRun
        first = SimpleNamespace(fr={"from_menu": False})                # the pad setup's question: not asked either
        self.assertEqual(FirstRun.after_art(first), "done")
        self.approve(2); desktop.set_autostart(False)
        self.assertEqual(FirstRun.after_art(first), "login")

    def test_the_installed_copy_takes_over_start_on_login(self):
        """Start on login set up from an older place (another install folder, a copy run from source) is moved to
        the installed copy when it starts; never switched on by it, and left alone by a copy that isn't installed."""
        w = self.winreg
        def old_value(cmd):
            with w.CreateKey(w.HKEY_CURRENT_USER, desktop.RUN_KEY) as k: w.SetValueEx(k, "Insert Coin", 0, w.REG_SZ, cmd)
        old_value(r'"C:\Old Place\python\pythonw.exe" "C:\Old Place\insert-coin\insert_coin.py"')
        with mock.patch.object(desktop, "installed_copy", return_value=False):
            self.assertEqual(desktop.integrate(), [])
        self.assertIn("Old Place", desktop.run_value())
        with mock.patch.object(desktop, "installed_copy", return_value=True):
            self.assertEqual(desktop.integrate(), ["start on login (moved)"])
            self.assertEqual(desktop.run_value(), subprocess.list2cmdline(desktop.launcher()))
            self.assertEqual(desktop.integrate(), [])                   # once
            desktop.set_autostart(False)
            self.assertEqual(desktop.integrate(), []); self.assertEqual(desktop.run_value(), "")

    def test_it_starts_in_utf8_without_a_console(self):
        cmd = desktop.launcher()
        self.assertTrue(cmd[0].lower().endswith("pythonw.exe")); self.assertEqual(cmd[1:4], ["-s", "-X", "utf8"])

    def test_installed_means_beside_the_launcher_cmd(self):
        app = f"{S.TMP}/Programs/Insert Coin"
        os.makedirs(f"{app}/insert-coin", exist_ok=True)
        with mock.patch.object(desktop, "HERE", f"{app}/insert-coin"):
            self.assertFalse(desktop.installed_copy())
            touch(f"{app}/insert-coin.cmd")
            self.assertTrue(desktop.installed_copy())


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
