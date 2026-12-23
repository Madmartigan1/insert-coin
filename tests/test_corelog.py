"""Emulator log lines: a core's printf-style message with its arguments filled in (newer FinalBurn Neo builds send
every line as "%s" + the text, which used to show as "…"), and a broken one never stopping the game."""
import support  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import ctypes as C, os, runpy, sys, unittest
import support as S

E = runpy.run_path(os.path.join(S.ROOT, "engine.py"), run_name="engine_for_tests")
fmt = E["format_core_log"]


def text(s):
    b = C.create_string_buffer(s.encode()); KEEP.append(b); return C.addressof(b)
KEEP = []


class FillIn(unittest.TestCase):
    def test_text_numbers_and_the_file_finalburn_neo_misses(self):
        self.assertEqual(fmt(b"[FBNeo] %s", [text("Frontend doesn't support X\n")]), b"[FBNeo] Frontend doesn't support X\n")
        self.assertEqual(fmt(b"ROM at index %d with name %s and CRC 0x%08x is required",
                             [14, text("star-pilot.key"), 0x350d7f93]),
                         b"ROM at index 14 with name star-pilot.key and CRC 0x350d7f93 is required")

    def test_int_sizes_signs_and_widths(self):
        self.assertEqual(fmt(b"%d %i %u", [0xFFFFFFFF, 0x1FFFFFFFE, 0xFFFFFFFF]), b"-1 -2 4294967295")  # ints are 32 bits
        self.assertEqual(fmt(b"%ld %llu %zu", [2**64 - 1, 2**40, 7]), b"-1 1099511627776 7")
        self.assertEqual(fmt(b"[%5d] [%-4s] [%.3s] [%*d]", [42, text("ab"), text("abcdef"), 4, 7]), b"[   42] [ab  ] [abc] [   7]")
        self.assertEqual(fmt(b"%c%c %X %o %p", [ord("o"), ord("k"), 255, 8, 0x1000]), b"ok FF 10 0x1000")

    def test_what_it_cant_read(self):
        self.assertEqual(fmt(b"%.1f fps, %d frames", [60]), "… fps, 60 frames".encode())   # floats travel elsewhere
        self.assertEqual(fmt(b"%s and 100%%", [None]), b"(null) and 100%")
        self.assertEqual(fmt(b"no arguments", []), b"no arguments")
        self.assertEqual(fmt(b"%d %d", [5]), b"5 0")                                     # fewer than it names

    def test_a_long_text_is_cut(self):
        self.assertEqual(len(fmt(b"%s", [text("x" * 5000)])), 1000)

    def test_a_broken_line_doesnt_stop_the_game(self):
        lines = []
        p = E["Player"].__new__(E["Player"])
        with unittest.mock.patch.dict(E["core_log"].__globals__ if "core_log" in E else E["Player"].core_log.__globals__,
                                      {"log": lambda lvl, t: lines.append((lvl, t)),
                                       "format_core_log": lambda f, a: 1 / 0}):
            p.core_log(3, b"[Core] %s broke")
        self.assertEqual(lines, [("ERROR", "[Core] %s broke")])


class TestStartsStepAside(unittest.TestCase):
    """A test start (engine.py --probe) lowers its own priority, so a game being played comes first."""
    @unittest.skipIf(sys.platform == "win32", "Linux: nice")
    def test_a_probe_runs_at_a_lower_priority(self):
        import subprocess
        code = ("import os,runpy,sys; E=runpy.run_path(sys.argv[1], run_name='x'); before=os.nice(0); "
                "E['background_priority'](); print(before, os.nice(0))")
        out = subprocess.run([sys.executable, "-c", code, os.path.join(S.ROOT, "engine.py")],
                             capture_output=True, text=True, env=dict(os.environ, SDL_VIDEODRIVER="dummy")).stdout.split()
        before, after = map(int, out[-2:])
        self.assertEqual(after, min(19, before + E["PROBE_NICE"]))

    @unittest.skipUnless(sys.platform == "win32", "Windows: priority class")
    def test_a_probe_runs_below_normal_on_windows(self):
        import subprocess
        code = ("import os,runpy,sys; sys.path.insert(0, os.path.dirname(sys.argv[1])); "
                "E=runpy.run_path(sys.argv[1], run_name='x'); from insertcoin import procs; k=procs._k32(); "
                "k.SetPriorityClass(k.GetCurrentProcess(), 0x20); before=procs.priority_class(); "   # (CI runs below normal)
                "E['background_priority'](); print(before, procs.priority_class())")
        out = subprocess.run([sys.executable, "-c", code, os.path.join(S.ROOT, "engine.py")],
                             capture_output=True, text=True, env=dict(os.environ, SDL_VIDEODRIVER="dummy")).stdout.split()
        before, after = map(int, out[-2:])
        self.assertEqual((before, after), (0x20, 0x4000))            # NORMAL_PRIORITY_CLASS -> BELOW_NORMAL

    def test_the_probe_option_asks_for_it(self):
        src = open(os.path.join(S.ROOT, "engine.py")).read()
        self.assertIn('if "--probe" in a: background_priority()', src)


class NamedForTheDesktop(unittest.TestCase):
    """The desktop lists Insert Coin by name while it keeps the screen on, not as SDL's "My SDL application"."""
    def test_the_menus(self):
        import insert_coin as ic
        with unittest.mock.patch("shutil.which", return_value=None): ic.App(windowed=True)
        self.assertEqual(os.environ["SDL_APP_NAME"], "Insert Coin")
        self.assertEqual(os.environ["SDL_VIDEO_X11_WMCLASS"], "insert-coin")
        self.assertEqual(os.environ["SDL_VIDEO_WAYLAND_WMCLASS"], "insert-coin")
        self.assertEqual(os.environ["SDL_SCREENSAVER_INHIBIT_ACTIVITY_NAME"], "Browsing games")

    def test_a_game_says_which_one_before_sdl_starts(self):
        import subprocess, sys
        code = ("import os,runpy,sys; E=runpy.run_path(sys.argv[1], run_name='x'); import pygame; "
                "sys.argv=['engine.py','core.so','rom.nes','--title','Star Pilot']; "
                "pygame.display.init=lambda: (print(os.environ['SDL_APP_NAME'], '|', "
                "os.environ['SDL_SCREENSAVER_INHIBIT_ACTIVITY_NAME'], '|', os.environ['SDL_VIDEO_X11_WMCLASS'], flush=True), os._exit(0)); E['main']()")
        out = subprocess.run([sys.executable, "-c", code, os.path.join(S.ROOT, "engine.py")], capture_output=True,
                             text=True, env=dict({k: v for k, v in os.environ.items() if "WMCLASS" not in k},
                                                 SDL_VIDEODRIVER="dummy")).stdout.strip().splitlines()
        self.assertEqual(out[-1], "Insert Coin | Playing Star Pilot | insert-coin")


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
