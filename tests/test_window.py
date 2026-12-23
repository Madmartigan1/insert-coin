"""--windowed: the window is three quarters of the desktop either way (drawn at 1920 x 1080 and scaled)."""
import support  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import os, pathlib, unittest
from unittest import mock
from insertcoin import window


class WindowSize(unittest.TestCase):
    def test_a_desktop_where_pygame_opens_it_right_keeps_it(self):
        self.assertIsNone(window.size_for((1920, 1080), (2560, 1440)))            # exactly three quarters

    def test_big_desktops_get_three_quarters_too(self):
        self.assertEqual(window.size_for((1920, 1080), (3840, 2160)), (2880, 1620))   # 4K: pygame doubled it = full
        self.assertEqual(window.size_for((1920, 1080), (5120, 2880)), (3840, 2160))   # 5K
        self.assertIsNone(window.size_for((1920, 1080), (3440, 1440)))            # ultrawide: the height decides, 1:1

    def test_a_desktop_the_size_of_the_picture_gets_a_smaller_window(self):
        self.assertEqual(window.size_for((1920, 1080), (1920, 1080)), (1440, 810))

    def test_the_shape_follows_the_picture_on_other_desktops(self):
        self.assertEqual(window.size_for((1920, 1080), (1368, 912)), (1026, 577))  # a small laptop at 200 %
        self.assertEqual(window.size_for((1920, 1080), (1280, 1024)), (960, 540))

    def test_never_tiny_and_never_without_a_desktop(self):
        self.assertEqual(window.size_for((1920, 1080), (640, 480)), (640, 360))
        self.assertIsNone(window.size_for((1920, 1080), (0, 0)))



class Resizable(unittest.TestCase):
    """The window can be resized by hand (the menus' and the games'; it used not to be: 1.2.2 on a 4K iMac)."""
    def test_menus_and_games_open_a_resizable_window(self):
        root = pathlib.Path(__file__).resolve().parent.parent
        for f in ("insertcoin/app.py", "engine.py"):
            text = (root / f).read_text(encoding="utf-8")
            self.assertIn("pygame.SCALED | (window.RESIZABLE if", text, f)

    def test_a_window_still_open_is_closed_before_a_resizable_one_is_made(self):
        import pygame
        import insert_coin as ic
        with mock.patch("shutil.which", return_value=None):
            app = ic.App(windowed=True)
        old = app.screen
        with mock.patch("pygame.display.quit", wraps=pygame.display.quit) as closed:
            app.open_display()
        self.assertTrue(closed.called)
        self.assertIsNot(app.screen, old)

    def test_it_is_pygames_resizable(self):
        import pygame
        self.assertEqual(window.RESIZABLE, pygame.RESIZABLE)


class Icon(unittest.TestCase):
    """The window shows Insert Coin's own icon in the taskbar, not pygame's (Windows) or a gear (some Linux desktops)."""
    def test_the_menus_set_it_before_every_window(self):
        import pygame
        import insert_coin as ic
        with mock.patch("shutil.which", return_value=None): app = ic.App(windowed=True)
        order, make = [], pygame.display.set_mode
        with mock.patch("pygame.display.set_icon", side_effect=lambda s: order.append(s.get_size())), \
             mock.patch("pygame.display.set_mode", side_effect=lambda *a, **k: (order.append("window"), make(*a, **k))[1]):
            app.open_display(); app.open_display()
        size = (window.ICON_SIZE,) * 2
        self.assertEqual(order, [size, "window", size, "window"])

    def test_games_set_it_before_their_window(self):
        eng = pathlib.Path(support.ROOT, "engine.py").read_text(encoding="utf-8")
        self.assertLess(eng.index("window.set_icon()"), eng.index("pygame.display.set_mode("))

    def test_a_missing_picture_never_stops_a_start(self):
        with mock.patch.object(window, "ICON", "nowhere.png"), mock.patch("pygame.display.set_icon") as s:
            window.set_icon()
        s.assert_not_called()

    def test_the_plain_coin_for_the_window_the_detailed_one_for_the_menu(self):
        import pygame
        from insertcoin import desktop
        self.assertNotEqual(window.ICON, desktop.OUR_ICON)
        for path in (window.ICON, desktop.OUR_ICON):
            s = pygame.image.load(path)
            self.assertEqual(s.get_size(), (256, 256)); self.assertEqual(s.get_at((0, 0))[3], 0)   # see-through corner
        for script in ("build-appimage.sh", "build-windows.sh"):                 # both go into what players download
            text = pathlib.Path(support.ROOT, "packaging", script).read_text(encoding="utf-8")
            self.assertIn('cp "$REPO"/packaging/{insert-coin.png,insert-coin-small.png} "$SRC/packaging/"', text)

    def test_the_menu_entry_has_the_windows_class(self):
        from insertcoin import desktop
        self.assertIn("StartupWMClass=insert-coin\n", desktop.entry())
        self.assertEqual(os.path.basename(desktop.MENU_ENTRY), window.CLASS + ".desktop")
        build = pathlib.Path(support.ROOT, "packaging", "build-appimage.sh").read_text(encoding="utf-8")
        self.assertIn("StartupWMClass=insert-coin\n", build)


class DrawnOnWindows(unittest.TestCase):
    """Windows draws with Direct3D 9 by default, which shows only black in a resized window: every window (they can
    all be resized by hand) is drawn with Direct3D 11 instead. Full screen and Linux are left as they were."""
    def pick(self, platform, desktop, already=None):
        env = {} if already is None else {"SDL_RENDER_DRIVER": already}
        with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(window.sys, "platform", platform), \
             mock.patch("pygame.display.get_desktop_sizes", return_value=[desktop]):
            if already is None: os.environ.pop("SDL_RENDER_DRIVER", None)
            window.prepare((1920, 1080)); return os.environ.get("SDL_RENDER_DRIVER")

    def test_a_window_made_smaller(self):
        self.assertEqual(self.pick("win32", (1920, 1080)), "direct3d11")

    def test_a_window_made_bigger(self):
        self.assertEqual(self.pick("win32", (3840, 2160)), "direct3d11")

    def test_a_window_that_fits_can_still_be_resized_by_hand(self):
        self.assertEqual(self.pick("win32", (2560, 1440)), "direct3d11")

    def test_left_alone_otherwise(self):
        self.assertIsNone(self.pick("linux", (1920, 1080)))
        self.assertEqual(self.pick("win32", (1920, 1080), already="opengl"), "opengl")   # the player's own choice


class HandingTheFront(unittest.TestCase):
    """Windows only lets a window come to the front when the program in front allows it: Insert Coin allows it just
    before its window goes for a game (and the game before its own goes), and each window then asks for the front,
    joining its input to the window in front for a moment if needed. Without it the game opened behind the taskbar and
    the pad's presses went to Windows (1.2.0-rc.1)."""
    class FakeUser32:
        def __init__(self, front, gives=True):
            self.front, self.gives, self.calls = front, gives, []
            for name in ("SetForegroundWindow", "BringWindowToTop", "SetFocus", "SetActiveWindow", "ShowWindow",
                         "AllowSetForegroundWindow", "AttachThreadInput", "GetWindowThreadProcessId"):
                setattr(self, name, self.recorder(name))
            self.GetForegroundWindow = lambda: self.front
        def recorder(self, name):
            def f(*args):
                self.calls.append((name,) + tuple(getattr(a, "value", a) for a in args))
                if name == "SetForegroundWindow" and self.gives: self.front = args[0]
                return 77 if name == "GetWindowThreadProcessId" else 1
            return f

    def run_with(self, user32, platform="win32", hwnd=1234):
        fake = mock.Mock(); fake.windll.user32 = user32; fake.windll.kernel32.GetCurrentThreadId = lambda: 5
        with mock.patch.object(window, "C", wraps=window.C) as c, mock.patch.object(window.sys, "platform", platform), \
             mock.patch("pygame.display.get_wm_info", return_value={"window": hwnd}):
            c.windll = fake.windll
            return window.to_front()

    def test_the_window_asks_for_the_front(self):
        u = self.FakeUser32(front=999)
        self.assertTrue(self.run_with(u))
        names = [c[0] for c in u.calls]
        self.assertIn(("SetForegroundWindow", 1234), u.calls)
        self.assertEqual(names.count("AttachThreadInput"), 2)                       # joined, then let go again
        self.assertEqual(u.calls[names.index("AttachThreadInput")][3], 1)
        self.assertEqual(u.calls[len(names) - 1 - names[::-1].index("AttachThreadInput")][3], 0)
        # then minimised and restored, after letting go: Windows activates it properly only then (Explorer in front)
        self.assertEqual([c for c in u.calls if c[0] == "ShowWindow"],
                         [("ShowWindow", 1234, window.SW_MINIMIZE), ("ShowWindow", 1234, window.SW_RESTORE)])
        self.assertGreater(names.index("ShowWindow"), len(names) - 1 - names[::-1].index("AttachThreadInput"))

    def test_already_in_front_changes_nothing(self):
        u = self.FakeUser32(front=1234)
        self.assertTrue(self.run_with(u)); self.assertEqual(u.calls, [])

    def test_windows_saying_no_is_reported(self):
        self.assertIs(self.run_with(self.FakeUser32(front=999, gives=False)), False)

    def test_nothing_to_do_elsewhere(self):
        u = self.FakeUser32(front=999)
        self.assertIsNone(self.run_with(u, platform="linux")); self.assertEqual(u.calls, [])

    def test_the_front_is_allowed_to_anyone_next(self):
        u = self.FakeUser32(front=1234)
        with mock.patch.object(window, "C", wraps=window.C) as c, mock.patch.object(window.sys, "platform", "win32"):
            c.windll = mock.Mock(user32=u); c.c_uint32 = window.C.c_uint32
            window.let_next_window_in()
        self.assertEqual(u.calls, [("AllowSetForegroundWindow", window.ASFW_ANY)])
        with mock.patch.object(window.sys, "platform", "linux"): window.let_next_window_in()    # no Windows calls

    def test_the_menu_window_asks_for_it_whenever_it_opens(self):
        """At start-up too: started from the installer's last page, the menu opened behind the taskbar (rc.2)."""
        import insert_coin as ic
        with mock.patch("shutil.which", return_value=None):
            app = ic.App(shot=os.path.join(support.TMP, "shots"))
        app.shot = None
        with mock.patch.object(window, "to_front", return_value=False) as front, \
             self.assertLogs("insert-coin", "WARNING") as said:
            app.open_display()
        front.assert_called_once()
        self.assertIn("Windows kept another window in front", said.output[0])

    def test_launching_allows_it_before_the_menu_window_goes(self):
        src = pathlib.Path(support.ROOT, "insertcoin", "launch.py").read_text(encoding="utf-8")
        self.assertLess(src.index("window.let_next_window_in()"), src.index("pygame.display.quit(); self.release_pads()"))
        eng = pathlib.Path(support.ROOT, "engine.py").read_text(encoding="utf-8")
        self.assertLess(eng.index("window.let_next_window_in()"), eng.index("try: pygame.display.quit()"))


if __name__ == "__main__": unittest.main()
