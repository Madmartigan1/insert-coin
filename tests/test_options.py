"""Command-line options: --help prints the usage, and a mistyped option never opens the full-screen app."""
import support  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import sys, unittest
from insertcoin import __version__
from insertcoin.app import check_options, main
from unittest import mock


class Options(unittest.TestCase):
    def test_no_options_open_the_app(self):
        with mock.patch("insertcoin.procs.WINDOWS", False): self.assertIsNone(check_options(["--allow-ps3-controllers"]))
        for a in ([], ["--windowed"], ["--scan"], ["--scan", "--add"], ["--scan", "--add", "--retry"],
                  ["--cores"], ["--databases"], ["--bios"], ["--shot", "out"], ["--shot", "out", "--windowed"]):
            self.assertIsNone(check_options(a), a)

    def test_help(self):
        for a in (["--help"], ["-h"], ["--scan", "--help"]):
            text, code = check_options(a)
            self.assertEqual(code, 0)
            self.assertIn(__version__, text)
            for o in ("--scan --add --retry", "--cores", "--databases", "--bios", "--windowed"): self.assertIn(o, text)

    def test_version(self):
        for a in (["--version"], ["-V"], ["--scan", "--version"]):
            self.assertEqual(check_options(a), (f"Insert Coin {__version__}", 0), a)
        self.assertIn("--version", check_options(["--help"])[0])

    def test_mistakes_are_refused(self):
        for a in (["--hlep"], ["help"], ["--scan", "--ad"], ["--add"], ["--retry"], ["--scan", "--retry"],
                  ["--shot"], ["--windowed", "-x"], ["--database"]):
            got = check_options(a)
            self.assertIsNotNone(got, a)
            self.assertEqual(got[1], 2, a)
            self.assertIn("insert-coin --help", got[0])

    def test_main_does_not_open_the_app_for_a_mistake(self):
        with mock.patch("sys.argv", ["insert-coin", "--hlep"]), mock.patch("insertcoin.app.App") as app, \
             mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as e: main()
        self.assertEqual(e.exception.code, 2)
        app.assert_not_called()

    def test_main_help_does_not_open_the_app(self):
        with mock.patch("sys.argv", ["insert-coin", "--help"]), mock.patch("insertcoin.app.App") as app, \
             mock.patch("sys.stdout"):
            with self.assertRaises(SystemExit) as e: main()
        self.assertEqual(e.exception.code, 0)
        app.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class LinuxOnly(unittest.TestCase):
    """On Windows the Linux-only options say so and change nothing; --help names the system and leaves them out."""
    LINUX = ("--allow-ps3-controllers", "--controller-timeout", "--copy-art")

    def test_on_windows_they_say_so(self):
        with mock.patch("insertcoin.procs.WINDOWS", True):
            for o in self.LINUX:
                msg, code = check_options([o] + (["5"] if o == "--controller-timeout" else []))
                self.assertEqual(code, 2, o); self.assertIn(o, msg); self.assertIn("Linux", msg)
            self.assertIsNone(check_options(["--autostart", "on"]))                  # works on Windows
            text = check_options(["--help"])[0]
        self.assertIn("game player for Windows", text)
        for o in self.LINUX: self.assertNotIn(o, text)
        self.assertNotIn("without a value: say what it is", text)                      # a continuation line went too
        self.assertIn("--autostart", text); self.assertIn("--options", text); self.assertIn("--version", text)

    def test_on_linux_nothing_changes(self):
        with mock.patch("insertcoin.procs.WINDOWS", False):
            for o in self.LINUX: self.assertIsNone(check_options([o]), o)
            text = check_options(["--help"])[0]
        self.assertIn("game player for Linux", text)
        for o in self.LINUX: self.assertIn(o, text)

    def test_main_stops_before_running_them(self):
        import io
        from contextlib import redirect_stderr
        with mock.patch("insertcoin.procs.WINDOWS", True), mock.patch("insertcoin.pairing.allow_ps3") as allow, \
             mock.patch("sys.argv", ["insert-coin", "--allow-ps3-controllers"]), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e: main()
        self.assertEqual(e.exception.code, 2); allow.assert_not_called()


class ProgressLine(unittest.TestCase):
    """The progress line of --cores, --scan, --scan --add and --copy-art leaves nothing behind."""
    @staticmethod
    def screen(text):
        """What a terminal shows for this output: carriage return goes back to the start of the line."""
        lines = []
        for raw in text.split("\n"):
            row = []
            for part in raw.split("\r"):
                row[:len(part)] = part
            lines.append("".join(row).rstrip())
        return lines

    def test_a_shorter_line_after_a_longer_one(self):
        import io
        from insertcoin.app import Progress
        out = io.StringIO(); p = Progress(out)
        p.show("  15 of 15: mupen64plus_next_libretro.so"); p.show("  1 of 2: x.so")
        self.assertEqual(self.screen(out.getvalue()), ["  1 of 2: x.so"])
        p.clear(); print("Copied from RetroArch: 1", end="", file=out)
        self.assertEqual(self.screen(out.getvalue()), ["Copied from RetroArch: 1"])

    def test_keep_leaves_the_last_count_as_a_record(self):
        import io
        from insertcoin.app import Progress
        out = io.StringIO(); p = Progress(out)
        p.show("  copied 9 of 10..."); p.show("  copied 10 of 10..."); p.keep(); print("Checking", file=out, end="")
        self.assertEqual(self.screen(out.getvalue()), ["  copied 10 of 10...", "Checking"])


class InUtf8(unittest.TestCase):
    """On Windows Insert Coin runs in Python's UTF-8 mode (files and names read as on Linux): started without it,
    it runs again with it, once, and passes the exit code on. On Linux nothing changes."""
    def test_run_again_in_utf8_on_windows_only(self):
        import os, subprocess, sys
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import paths; paths.utf8_mode(); "
                "print('utf8', sys.flags.utf8_mode); sys.exit(3)")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
        out = subprocess.run([sys.executable, "-c", code, support.ROOT], capture_output=True,
                             text=True, env=env, timeout=60)
        self.assertEqual(out.stdout.split(), ["utf8", "1" if sys.platform == "win32" else "0"])
        self.assertEqual(out.returncode, 3)

    @unittest.skipUnless(sys.platform == "win32", "Windows: the shortcut starts pythonw.exe -s -X utf8")
    def test_the_mode_carries_over_to_the_programs_it_starts(self):
        """Started with -X utf8 (no relaunch), the games and test starts it runs get the mode too, and user
        site-packages stay left out; without a console (pythonw) printing goes nowhere instead of failing."""
        import os, subprocess
        child = "import sys; print(sys.flags.utf8_mode, sys.flags.no_user_site)"
        code = ("import sys, subprocess; sys.path.insert(0, sys.argv[1]); sys.stdout = sys.stderr = None; "
                "import paths; paths.utf8_mode(); print('no console'); sys.stdout.flush(); "
                "r = subprocess.run([sys.executable, '-c', sys.argv[2]], capture_output=True, text=True); "
                "open(sys.argv[3], 'w').write(r.stdout)")
        result = os.path.join(support.TMP, "carried.txt")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONNOUSERSITE")}
        out = subprocess.run([sys.executable, "-s", "-X", "utf8", "-c", code, support.ROOT, child, result],
                             capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout, "")
        with open(result) as f: self.assertEqual(f.read().split(), ["1", "1"])
