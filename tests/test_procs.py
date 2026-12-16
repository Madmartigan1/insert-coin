"""Processes on Linux and Windows alike: a background run that ended (or a number Windows gave to another
process since) isn't taken for one still going, the boot is known, a program can be looked for without pgrep,
and the background run is started so that it carries on by itself."""
import support  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import os, subprocess, sys, time, unittest
from unittest import mock
import support as S
from insertcoin import procs, setup

SLEEPER = [sys.executable, "-c", "import time; time.sleep(30)"]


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
        p = subprocess.Popen(SLEEPER); self.addCleanup(p.kill)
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
        p = subprocess.Popen(SLEEPER); self.addCleanup(p.kill)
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


if __name__ == "__main__":
    unittest.main()
