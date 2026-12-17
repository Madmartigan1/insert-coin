"""Browser games: finding the browser, spotting one left open with Insert Coin's profile, and closing it, on Linux
and on Windows (where browsers are found in the registry, and Edge always counts)."""
import support as S  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import os, subprocess, sys, time, unittest
from unittest import mock
from insertcoin import procs, web


class FindingTheBrowser(unittest.TestCase):
    def test_windows_looks_in_the_registry_in_order(self):
        found = {"msedge.exe": r"C:\Edge\msedge.exe", "firefox.exe": r"C:\Fox\firefox.exe"}
        with mock.patch.object(web.procs, "WINDOWS", True), mock.patch.object(web, "registered_program", found.get):
            self.assertEqual(web.find_browser(), r"C:\Edge\msedge.exe")              # Chrome missing: Edge before Firefox
        with mock.patch.object(web.procs, "WINDOWS", True), mock.patch.object(web, "registered_program", lambda e: None):
            self.assertIsNone(web.find_browser())

    def test_linux_looks_on_the_path(self):
        with mock.patch.object(web.procs, "WINDOWS", False), \
             mock.patch.object(web.shutil, "which", lambda b: "/usr/bin/firefox" if b == "firefox" else None):
            self.assertEqual(web.find_browser(), "/usr/bin/firefox")

    @unittest.skipUnless(procs.WINDOWS, "the Windows registry")
    def test_a_real_registry_key(self):
        self.assertIsNone(web.registered_program("no-such-program-insert-coin.exe"))
        p = web.registered_program("msedge.exe")                                       # Windows comes with Edge
        if p: self.assertTrue(os.path.isfile(p))

    def test_firefox_is_told_apart(self):
        self.assertTrue(web.is_firefox(r"C:\Program Files\Mozilla Firefox\FIREFOX.EXE"))
        self.assertFalse(web.is_firefox(r"C:\Edge\msedge.exe"))


class LeftOpen(unittest.TestCase):
    """A browser still running with Insert Coin's own profile is found by its arguments (its helpers are not)."""
    def test_found_by_its_profile(self):
        prof = f"{web.APPDIR}/browser/chrome"
        lines = [(11, ["chrome", f"--user-data-dir={prof}", "--app=http://127.0.0.1:5/"]),
                 (12, ["chrome", f"--user-data-dir={prof}", "--type=renderer"]),            # a helper
                 (13, ["chrome", "--user-data-dir=/somewhere/else"]),                        # the player's own browser
                 (14, ["firefox", "--no-remote", "--profile", f"{web.APPDIR}/browser/firefox", "http://x"])]
        with mock.patch.object(web.procs, "command_lines", lambda skip=(): lines):
            self.assertEqual(web.stale_browsers(), [11, 14])

    @unittest.skipUnless(procs.WINDOWS, "taskkill")
    def test_windows_closes_it_and_what_it_started(self):
        code = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); time.sleep(60)"
        p = subprocess.Popen([sys.executable, "-c", code]); self.addCleanup(p.kill)
        kids, t = [], time.time()
        while not kids and time.time() - t < 10:                                   # until what it started shows up
            time.sleep(0.2)
            kids = [pid for pid, args in procs.command_lines()
                    if " ".join(args).endswith("time.sleep(60)") and pid != p.pid]
        self.assertTrue(kids, "the stand-in browser didn't start its helper")
        self.assertTrue(web.close_browser(p.pid))
        p.wait(5)
        alive = {pid for pid, _ in procs._processes()}
        self.assertFalse(alive & set(kids), "a process the browser started was left running")



class TheScreen(unittest.TestCase):
    """While the browser runs: Linux closes Insert Coin's window; Windows hides it and keeps its messages flowing,
    or Select + Start is never seen there (and each press would cost a window object never given back)."""
    def menu(self):
        import pygame
        from insertcoin import launch
        pygame.display.init(); pygame.display.set_mode((320, 180))
        m = launch.Launcher(); self.addCleanup(pygame.display.quit); return m, pygame, launch

    def test_windows_hides_it(self):
        m, pygame, launch = self.menu()
        with mock.patch.object(launch.procs, "WINDOWS", True), mock.patch.object(launch, "background_pads") as bg:
            m.leave_screen_to_browser()
            self.assertTrue(pygame.display.get_init()); self.assertTrue(m.screen_hidden)
            bg.assert_called_once_with(True)

    def test_linux_closes_it(self):
        m, pygame, launch = self.menu()
        with mock.patch.object(launch.procs, "WINDOWS", False): m.leave_screen_to_browser()
        self.assertFalse(pygame.display.get_init()); self.assertFalse(m.screen_hidden)


if __name__ == "__main__": unittest.main()
