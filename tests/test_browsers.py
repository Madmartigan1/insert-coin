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


    def test_windows_asks_first_and_forces_only_what_stays(self):
        for asked, leaves, forced in ((1, True, False), (1, False, True), (0, False, True)):
            alive = [not leaves]
            def kill(*a, **k): alive[0] = False
            with mock.patch.object(web.procs, "ask_to_close", lambda pid: asked, create=True), \
                 mock.patch.object(web.procs, "alive", lambda pid: alive[0]), \
                 mock.patch.object(web.subprocess, "run", side_effect=kill) as run:
                self.assertTrue(web.close_browser(4321, 0.1))
            self.assertEqual(run.called, forced)
            if forced: self.assertEqual(run.call_args[0][0], ["taskkill", "/PID", "4321", "/T", "/F"])


class Launching(unittest.TestCase):
    """The whole way: the page's Esc closes the browser, and a browser left open never stops the next game."""
    def play(self, replace=os.replace):
        import tempfile, threading, urllib.request
        from insertcoin import launch
        d = tempfile.mkdtemp(dir=S.TMP); open(f"{d}/g.swf", "w").close()
        g = web.WebGame({"folder": d, "start": "g.swf", "title": "Comet Dash"}, "Web")
        order = []; m = mock.MagicMock(windowed=True, screen_hidden=True, pads={})
        m.watch_quit_combo = lambda *a: launch.Launcher.watch_quit_combo(m, *a)
        def command(exe, url, windowed):                                      # a stand-in browser that presses Esc
            code = (f"import time, urllib.request as u; u.urlopen(u.Request('http://' + {url!r}.split('/')[2] + "
                    f"{web.QUIT!r}, data=b'')); time.sleep(60)")
            return [sys.executable, "-c", code]
        def moved(a, b): order.append("log"); return replace(a, b)
        with mock.patch.object(launch, "find_browser", lambda: "chrome"), mock.patch.object(launch, "browser_command", command), \
             mock.patch.object(launch, "RUFFLE", d), mock.patch.object(launch.os, "replace", moved), \
             mock.patch.object(launch, "close_stale_browsers", lambda: order.append("close")), \
             mock.patch.object(launch.pygame.event, "clear"), mock.patch.object(launch.sdlc, "get_count", lambda: 0), self.assertLogs("insert-coin", "INFO") as said:
            open(f"{d}/ruffle.js", "w").close()
            t = time.time(); launch.Launcher.launch_browser(m, g); took = time.time() - t
        return order, took, "\n".join(said.output)

    def test_esc_closes_it_and_the_left_over_goes_first(self):
        order, took, said = self.play()
        self.assertEqual(order[:2], ["close", "log"])
        self.assertLess(took, 20); self.assertIn("Esc: closing the browser", said)

    def test_a_log_still_in_use_is_no_crash(self):
        def held(a, b): raise PermissionError(13, "in use")
        self.assertIn("Esc: closing the browser", self.play(held)[2])


class EndsWithInsertCoin(unittest.TestCase):
    """Insert Coin ended in Task Manager (or killed) left the game's browser on the screen (1.2.3). The browser it
    started ends with it now, and nothing else does."""
    NAP = "import time; time.sleep(60)"
    @staticmethod
    def running(pid):
        if procs.WINDOWS: return procs.alive(pid)
        try:
            with open(f"/proc/{pid}/stat") as f: return f.read().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError: return False

    def test_killed(self):
        code = (f"import subprocess, sys, time; sys.path.insert(0, {S.ROOT!r}); from insertcoin import procs\n"
                f"nap = [sys.executable, '-c', {self.NAP!r}]\n"
                "tied = subprocess.Popen(nap, **procs.on_its_own(), **procs.ends_with_me()); job = procs.tie_to_me(tied)\n"
                "other = subprocess.Popen(nap, **procs.on_its_own())\n"
                "print(tied.pid, other.pid, flush=True); time.sleep(60)")
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        tied, other = map(int, p.stdout.readline().split())
        self.addCleanup(lambda: os.kill(other, 9))
        self.assertTrue(self.running(tied))
        time.sleep(0.3); p.kill(); p.wait(5)
        t = time.time()
        while self.running(tied) and time.time() - t < 5: time.sleep(0.1)
        self.assertFalse(self.running(tied), "the browser outlived Insert Coin")
        self.assertTrue(self.running(other), "a program that isn't the game's browser was ended too")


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
