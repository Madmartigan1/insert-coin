"""insert-coin --log: the end of Insert Coin's log and the last game's errors, read without writing anything;
and the log's place in --help."""
import support  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import io, logging, os, shutil, sys, time, unittest
from contextlib import redirect_stdout
from unittest import mock
from paths import LOGDIR
from insertcoin import logs
from insertcoin.app import check_options, main


def put(name, lines, age=0):
    os.makedirs(LOGDIR, exist_ok=True)
    path = f"{LOGDIR}/{name}"
    with open(path, "w") as f: f.write("\n".join(lines) + "\n")
    t = time.time() - age; os.utime(path, (t, t))
    return path


def no_logs():
    """An empty log folder. Log files other tests opened (main() starts the log) are closed first: Windows can't
    delete an open file."""
    for h in list(logs.log.handlers):
        if isinstance(h, logging.FileHandler): logs.log.removeHandler(h); h.close()
    shutil.rmtree(LOGDIR, ignore_errors=True)


class ShowTheLog(unittest.TestCase):
    def setUp(self): no_logs()
    tearDown = setUp

    def test_no_log_yet(self):
        self.assertIn("No log yet", logs.show())

    def test_the_end_of_the_log_and_the_last_games_errors(self):
        put("insert-coin.log", [f"line {i}" for i in range(100)])
        put("engine-last.log", ["[INFO] Core: Mesen", "[ERROR] Star Pilot: the core stopped"], age=0)
        put("retroarch-last.log", ["[ERROR] an older game"], age=600)                # older: not the last game
        text = logs.show(lines=30)
        self.assertIn("line 99", text); self.assertIn("line 70", text); self.assertNotIn("line 69", text)
        self.assertIn("engine-last.log", text); self.assertIn("the core stopped", text)
        self.assertNotIn("an older game", text); self.assertNotIn("[INFO] Core", text)
        self.assertIn(logs.tilde(LOGDIR + "/insert-coin.log"), text)
        self.assertTrue(logs.tilde(LOGDIR).startswith("%LOCALAPPDATA%\\" if sys.platform == "win32" else "~/"))
        self.assertIn("rather not share", text); self.assertIn("help fix it", text)

    def test_paths_as_people_type_them(self):
        import paths
        if sys.platform == "win32":
            self.assertEqual(logs.tilde(f"{paths.LOCAL}/Insert Coin/logs"), "%LOCALAPPDATA%\\Insert Coin\\logs")
            self.assertEqual(logs.tilde(f"{paths.ROAMING}/Insert Coin"), "%APPDATA%\\Insert Coin")
            self.assertEqual(logs.tilde(f"{paths.HOME}/b.zip"), "%USERPROFILE%\\b.zip")
            self.assertEqual(logs.tilde("D:/Games/b.zip"), "D:\\Games\\b.zip")
            with mock.patch.dict(os.environ, {"BACKUPS": "D:\\Saved"}):
                self.assertEqual(logs.typed_path("%BACKUPS%\\b.zip"), "D:\\Saved\\b.zip")   # PowerShell passes it as is
        else:
            self.assertEqual(logs.tilde(f"{paths.HOME}/.local/state/insert-coin"), "~/.local/state/insert-coin")
            self.assertEqual(logs.tilde("/mnt/b.zip"), "/mnt/b.zip")
            self.assertEqual(logs.typed_path("$HOME/b.zip"), "$HOME/b.zip")                  # the shell's job there

    def test_a_clean_last_game(self):
        put("insert-coin.log", ["started"]); put("engine-last.log", ["[INFO] fine"])
        self.assertIn("No errors or warnings in it.", logs.show())

    def test_the_option_only_reads(self):
        before = put("insert-coin.log", ["started"])
        size = os.path.getsize(before); out = io.StringIO()
        self.assertIsNone(check_options(["--log"]))
        with mock.patch.object(sys, "argv", ["insert-coin", "--log"]), redirect_stdout(out), \
             self.assertRaises(SystemExit) as end:
            main()
        self.assertEqual(end.exception.code, 0)
        self.assertIn("started", out.getvalue())
        self.assertEqual(os.path.getsize(before), size)                                # nothing added to the log

    def test_help_says_where_the_log_is(self):
        text, _ = check_options(["--help"])
        self.assertIn("--log", text)
        self.assertIn(f"Logs: {logs.tilde(LOGDIR + '/insert-coin.log')}", text)


class TheCrashNote(unittest.TestCase):
    """The crash message is two lines on screen, stays 10 s, and never covers the B menu or the search screen."""
    def test_two_lines_shown_on_the_home_screen_not_over_the_menu(self):
        import pygame
        import insert_coin as ic
        from insertcoin.launch import CRASHED
        with mock.patch("shutil.which", return_value=None):
            app = ic.App(windowed=True)
        def frame(): app.draw(); return pygame.image.tobytes(app.screen, "RGB")
        app.screen_mode = "quit"; app.toast = None; menu = frame()
        app.err(CRASHED, 10.0)
        self.assertGreater(app.toast[1] - time.time(), 9)
        self.assertEqual(frame(), menu)                                               # hidden over the menu
        app.say("Sound: Off"); self.assertNotEqual(frame(), menu)                      # short notes still show
        app.screen_mode = "systems"; app.toast = None; home = frame()
        app.err(CRASHED, 10.0); self.assertNotEqual(frame(), home)                     # shown on the home screen


if __name__ == "__main__":
    unittest.main()
