"""Processes on Linux and Windows alike: a background run that ended (or a number Windows gave to another
process since) isn't taken for one still going, the boot is known, a program can be looked for without pgrep,
and the background run is started so that it carries on by itself."""
import support  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import io, os, subprocess, sys, time, unittest
from unittest import mock
import support as S
from insertcoin import backup, idlepads, procs, setup

SLEEPER = [sys.executable, "-c", "import time; time.sleep(30)"]


def stop(p): p.kill(); p.wait()


class StillGoing(unittest.TestCase):
    def setUp(self):
        S.reset()
        if os.path.exists(setup.STATUS): os.remove(setup.STATUS)

    def status(self, pid, **k):
        setup.write_status(**dict(dict(pid=pid, phase="tests", n=1, total=9, boot=setup.boot_id()), **k))

    def test_a_run_that_ended_is_not_busy(self):
        p = subprocess.Popen([sys.executable, "-c", "pass"]); p.wait()
        self.status(p.pid, started=time.time() - 5)
        self.assertIsNone(setup.busy())                         # (Windows: os.kill(pid, 0) said yes, and is a Ctrl+C)

    def test_a_run_that_is_going_is_busy(self):
        p = subprocess.Popen(SLEEPER); self.addCleanup(stop, p)
        self.status(p.pid, started=time.time())
        self.assertEqual(setup.busy(), "Test-starting new games: 1 of 9")

    def test_no_number(self):
        for pid in (None, "x") + ((0, -4) if procs.WINDOWS else ()):     # (Linux: 0 = its own group)
            self.status(pid); self.assertIsNone(setup.busy(), pid)

    @unittest.skipUnless(procs.WINDOWS, "Windows gives process numbers out again quickly")
    def test_a_number_given_to_another_process_since(self):
        self.status(os.getpid(), started=time.time() - 30 * 86400)   # the run began long before this process
        self.assertIsNone(setup.busy())
        self.status(os.getpid())                                      # 1.1 statuses without a start time: alive only
        self.assertIsNotNone(setup.busy())

    def test_the_boot_is_known(self):
        b = procs.boot_id()
        self.assertTrue(b); self.assertEqual(b, procs.boot_id())


class LookingForAProgram(unittest.TestCase):
    def test_a_program_that_isnt_running(self):
        self.assertFalse(procs.program_running("no-such-program-9f3e"))

    @unittest.skipUnless(procs.WINDOWS, "Windows: by the .exe name, without pgrep")
    def test_one_that_is(self):
        p = subprocess.Popen(SLEEPER); self.addCleanup(stop, p)
        name = os.path.splitext(os.path.basename(sys.executable))[0]
        self.assertTrue(procs.program_running(name.upper()))      # Windows names ignore case

    def test_starring_asks_without_pgrep(self):
        """Y on a game asks whether RetroArch is open: on Windows without a pgrep program to run."""
        with mock.patch("subprocess.run", side_effect=FileNotFoundError("pgrep")) if procs.WINDOWS else mock.patch.object(
                procs, "WINDOWS", False):
            self.assertIn(procs.program_running("retroarch"), (True, False))


class OnItsOwn(unittest.TestCase):
    def test_the_background_run_is_started_on_its_own(self):
        seen = {}
        def popen(cmd, **k): seen.update(k); return mock.Mock(pid=4321)
        with mock.patch("subprocess.Popen", popen): setup.start_background([S.TMP])
        if procs.WINDOWS: self.assertEqual(seen["creationflags"] & 0x08000200, 0x08000200)
        else: self.assertTrue(seen["start_new_session"])

    def test_such_a_process_runs(self):
        p = subprocess.Popen([sys.executable, "-c", "print('hello')"], stdout=subprocess.PIPE, text=True,
                             **procs.on_its_own())
        self.assertEqual((p.communicate()[0].strip(), p.returncode), ("hello", 0))


class Crashes(unittest.TestCase):
    """A crash is told apart from an ordinary exit: by a signal on Linux, by an exception code on Windows (it has no
    signals, so before, an N64 game crashing as it started never got its retry with the safe graphics there)."""
    def test_linux(self):
        with mock.patch.object(procs, "WINDOWS", False):
            self.assertEqual([procs.crashed(rc) for rc in (-11, -8, 0, 1, None)], [True, True, False, False, False])
            self.assertEqual(procs.crash_text(-8), "signal 8")

    def test_windows(self):
        with mock.patch.object(procs, "WINDOWS", True):
            self.assertEqual([procs.crashed(rc) for rc in (0xC0000005, 0xC0000094, 0xC0000409, 0x80000003)], [True] * 4)
            self.assertEqual([procs.crashed(rc) for rc in (0, 1, 2, 0xC000013A, None)], [False] * 5)   # 0xC000013A: Ctrl+C
            self.assertEqual(procs.crash_text(0xC0000094), "0xC0000094, divided by zero")
            self.assertEqual(procs.crash_text(0xC0000135), "0xC0000135")                # one without a name

    @unittest.skipUnless(procs.WINDOWS, "a real crash on Windows")
    def test_a_real_one(self):
        r = subprocess.run([sys.executable, "-c", "import faulthandler; faulthandler._read_null()"],   # reads address 0
                           capture_output=True)
        self.assertTrue(procs.crashed(r.returncode), r.returncode)
        self.assertIn("access violation", procs.crash_text(r.returncode))


class InsertCoinOpen(unittest.TestCase):
    """--restore and --controller-timeout ask whether Insert Coin is open (it would write its settings back): by
    the processes' own arguments, on Linux and Windows alike."""
    @classmethod
    def setUpClass(cls):        # written once: on Windows, rewriting a file a test just ran sometimes fails (in use)
        cls.fake = os.path.join(S.TMP, "fake app", "insert_coin.py")             # a space, as in a real path
        os.makedirs(os.path.dirname(cls.fake), exist_ok=True)
        with open(cls.fake, "w") as f: f.write("import time; time.sleep(30)\n")

    def setUp(self):
        if backup.running_elsewhere(): self.skipTest("an Insert Coin is open on this computer")

    def start(self, *opts):
        p = subprocess.Popen([sys.executable, self.fake, *opts]); self.addCleanup(stop, p)
        for _ in range(100):                                                     # until its arguments can be read
            if any(pid == p.pid for pid, _ in procs.command_lines()): break
            time.sleep(0.05)
        return p

    def test_the_arguments_are_read_as_given(self):
        p = subprocess.Popen(SLEEPER + ["two words", "Été", 'a "quoted" one']); self.addCleanup(stop, p)
        for _ in range(100):
            args = dict(procs.command_lines()).get(p.pid)
            if args: break
            time.sleep(0.05)
        self.assertEqual([a for a in args if a][-3:], ["two words", "Été", 'a "quoted" one'])   # (Linux: a last "")

    def test_open(self):
        self.start("--windowed"); self.assertTrue(backup.running_elsewhere())

    def test_a_terminal_command_isnt_insert_coin_open(self):
        self.start("--scan"); self.assertFalse(backup.running_elsewhere())

    def test_the_timeout_waits_for_it_to_close(self):
        self.start()
        said = []
        self.assertEqual(idlepads.command("5", out=said.append), 1)
        self.assertIn("Close Insert Coin first", said[0])

    def test_restore_waits_too(self):
        self.start("--finish-setup", S.TMP)                                      # the setup's background run
        said = io.StringIO()
        self.assertEqual(backup.restore(__file__, out=said), 1)
        self.assertIn("Close Insert Coin first", said.getvalue())


if __name__ == "__main__":
    unittest.main()
