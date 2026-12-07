"""The setup's background run over time: games saved as it goes, only one run at a time, a run cut short carried
on at the next start, and games that failed before not counted as still to test."""
import os, shutil, unittest
from unittest import mock
import support as S
import paths
from insertcoin import adding, setup
from test_adding import FakeStarts, NES, MAME, report

OTHER_BOOT = "00000000-0000-0000-0000-000000000000"


def library_labels():
    return {g["label"] for s in S.read(paths.LIBRARY)["systems"] for g in s["games"]}


class SavedAsItGoes(unittest.TestCase):
    def setUp(self):
        S.sample_library(); S.core("mupen64plus_next_libretro.so")              # N64 games are test-started too

    def test_games_that_passed_are_in_the_library_while_the_run_goes_on(self):
        new = {"Comet Run (USA)", "Comet Run (Hack)", "Galaxy Run", "Byte Rally (USA)", "Dark Run (USA)"}
        before = (library_labels() & new) if os.path.exists(paths.LIBRARY) else set()
        snaps = []                                                              # (games added so far, the library then)
        with mock.patch.object(adding, "CHECKPOINT", 0), self.assertLogs("insert-coin", "INFO") as logged:
            r = adding.add_found(report(), starter=FakeStarts(fails=["Dark Run"]), workers=1,
                                 saved=lambda n: snaps.append((n, library_labels() & new)))
        batches = [ln for ln in logged.output if "so far" in ln]                # each batch is in the log as it comes
        self.assertEqual(len(batches), 4); self.assertIn("Scan: tested 1 of 5 so far", batches[0])
        self.assertEqual(before, set())
        self.assertEqual(len(snaps), 4)                                         # after each of the first 4 of 5 starts
        for n, there in snaps: self.assertEqual(len(there), n)                  # what it says is in the library is there
        self.assertEqual([n for n, _ in snaps], sorted(n for n, _ in snaps)); self.assertGreater(snaps[-1][0], 0)
        self.assertEqual(library_labels() & new, new - {"Dark Run (USA)"})
        self.assertEqual(sum(r["added"].values()), 4)
        backups = [f for f in os.listdir(os.path.dirname(paths.LIBRARY)) if ".pre-scan-" in f]
        self.assertEqual(len(backups), 1)                                       # one backup, of the library before

    def test_a_run_cut_short_carries_on_where_it_was(self):
        calls = []
        def stops(core, rom, env):
            calls.append(rom)
            if len(calls) == 3: raise KeyboardInterrupt                         # the computer restarts
            return True, "started"
        with mock.patch.object(adding, "CHECKPOINT", 0), self.assertRaises(KeyboardInterrupt):
            adding.add_found(report(), starter=stops, workers=1)
        new = {"Comet Run (USA)", "Comet Run (Hack)", "Dark Run (USA)", "Galaxy Run", "Byte Rally (USA)"}
        self.assertEqual(len(library_labels() & new), 2)                        # the two that passed before it stopped
        again = FakeStarts()
        r = adding.add_found(report(), starter=again, workers=1)
        self.assertEqual(len(again.calls), 3)                                   # only the ones not done yet
        self.assertEqual(library_labels() & new, new)
        self.assertEqual(sum(r["added"].values()), 3)

    def test_games_that_failed_before_arent_counted_as_still_to_test(self):
        self.assertEqual(setup.to_test(report()), 5)
        adding.add_found(report(), starter=FakeStarts(fails=["Dark Run"]), workers=1)
        self.assertEqual(setup.to_test(report()), 0)                            # Dark Run failed: not counted again
        with open(S.rom("new/Dark Run (USA).nes"), "wb") as f: f.write(b"a new dump")
        self.assertEqual(setup.to_test(report()), 1)                            # a changed file counts again


class OneAtATime(unittest.TestCase):
    def setUp(self):
        S.reset()
        if os.path.exists(setup.STATUS): os.remove(setup.STATUS)

    @S.LINUX_PROCESSES
    def test_busy_only_while_one_runs_in_this_boot(self):
        self.assertIsNone(setup.busy())
        setup.write_status(pid=os.getpid(), phase="tests", n=12, total=2124, boot=setup.boot_id())
        self.assertEqual(setup.busy(), "Test-starting new games: 12 of 2,124")
        setup.write_status(pid=os.getpid(), phase="art", boot=OTHER_BOOT)       # from before a restart
        self.assertIsNone(setup.busy())
        setup.write_status(pid=os.getpid(), phase="art")                        # rc.1/rc.2 wrote no boot
        self.assertEqual(setup.busy(), "Downloading box art")

    def test_the_terminal_waits(self):
        from insertcoin.app import main
        for args in (["--setup", S.TMP], ["--art"], ["--scan", "--add", S.TMP]):
            with mock.patch.object(setup, "busy", return_value="Downloading box art"), \
                 mock.patch.object(setup, "terminal", side_effect=AssertionError("must not run")), \
                 mock.patch.object(setup, "terminal_art", side_effect=AssertionError("must not run")), \
                 mock.patch("insertcoin.scanner.scan", return_value={"systems": {}}), \
                 mock.patch.object(adding, "add_found", side_effect=AssertionError("must not run")), \
                 mock.patch("sys.argv", ["insert-coin", *args]), mock.patch("sys.stderr"), mock.patch("sys.stdout"):
                with self.assertRaises(SystemExit) as e: main()
            self.assertEqual(e.exception.code, 1, args)


class CarriedOn(unittest.TestCase):
    def setUp(self):
        S.reset()
        if os.path.exists(setup.STATUS): os.remove(setup.STATUS)
        self.started = []
        self.p = mock.patch.object(setup, "start_background",
                                   lambda f, art=False, resumes=0: self.started.append((f, art, resumes)))
        self.p.start(); self.addCleanup(self.p.stop)

    def cut_short(self, **st):
        setup.write_status(**dict(dict(pid=os.getpid(), boot=OTHER_BOOT, art=True), **st))

    @S.LINUX_PROCESSES
    def test_test_starts_cut_short(self):
        self.cut_short(phase="tests", folders=[S.TMP], n=40, total=2000)
        self.assertIn("getting your games ready", setup.resume())
        self.assertEqual(self.started, [([S.TMP], True, 1)])

    @S.LINUX_PROCESSES
    def test_box_art_cut_short(self):
        self.cut_short(phase="art", folders=[S.TMP])
        self.assertIn("box art", setup.resume())
        self.assertEqual(self.started, [([], True, 1)])                         # the test starts were done

    @S.LINUX_PROCESSES
    def test_a_status_from_rc2(self):
        self.cut_short(phase="art")                                             # no folders kept: the art only
        setup.resume(); self.assertEqual(self.started, [([], True, 1)])
        self.cut_short(phase="tests", art=False)
        self.assertIsNone(setup.resume()); self.assertEqual(len(self.started), 1)

    def test_not_carried_on(self):
        for st in (dict(phase="done", folders=[S.TMP]),                         # it finished
                   dict(phase="tests", folders=[S.TMP], boot=setup.boot_id()),  # it's still going
                   dict(phase="tests", folders=[S.TMP], resumes=setup.RESUME_TIMES),   # it keeps stopping
                   dict(phase="tests", folders=[f"{S.TMP}/unplugged"], art=False)):    # its drive is gone
            self.cut_short(**st)
            self.assertIsNone(setup.resume(), st)
        self.assertEqual(self.started, [])
        os.remove(setup.STATUS); self.assertIsNone(setup.resume())

    def test_the_run_records_what_it_needs_to_carry_on(self):
        with mock.patch("insertcoin.scanner.scan", return_value={"systems": {}}), \
             mock.patch.object(adding, "add_found", lambda r, progress=None, saved=None, **k: (
                 saved(7), self.assertEqual(setup.read_status()["added"], 7), {"added": {NES: 7}, "not_added": []})[2]), \
             mock.patch.dict(os.environ, {"INSERT_COIN_SETUP_RESUMES": "2"}):
            setup.finish([S.TMP], art=False)
        st = setup.read_status()
        self.assertEqual((st["folders"], st["boot"], st["resumes"], st["added"]), ([S.TMP], setup.boot_id(), 2, 7))


class OnThePad(unittest.TestCase):
    def setUp(self):
        S.reset(); shutil.rmtree(paths.RA, ignore_errors=True)
        if os.path.exists(setup.STATUS): os.remove(setup.STATUS)
        import insert_coin as ic
        with mock.patch("shutil.which", return_value=None):
            self.app = ic.App(shot=f"{S.TMP}/shots")
        self.app._thread = lambda target: target()
        S.write(paths.LIBRARY, {"version": 1, "systems": [{"name": NES, "default_core": S.core("mesen_libretro.so"),
                "games": [{"label": "Star Pilot (USA)", "path": S.rom("nes/Star Pilot (USA).nes"), "core": None, "db": f"{NES}.lpl"}]}]})
        self.app.reload_library(); self.app.screen_mode = "systems"

    def poll(self):
        self.app._bg_next = 0; self.app.poll_background()

    def add_arcade(self):
        lib = S.read(paths.LIBRARY)
        lib["systems"].append({"name": MAME, "default_core": S.core("mame2003_plus_libretro.so"),
                               "games": [{"label": "Galaxy Run", "path": S.rom("arcade/galaxy.zip"), "core": None, "db": f"{MAME}.lpl"}]})
        S.write(paths.LIBRARY, lib)

    def test_games_appear_while_the_run_goes_on(self):
        app = self.app
        setup.write_status(pid=os.getpid(), phase="starting", started=1.0)
        self.poll()
        self.add_arcade(); setup.write_status(pid=os.getpid(), phase="tests", n=10, total=900, added=1, started=1.0)
        app.screen_mode = "games"; self.poll()
        self.assertNotIn(MAME, [s["id"] for s in app.lib.systems])              # not while the player is in a list
        app.screen_mode = "systems"
        with self.assertLogs("insert-coin", "INFO") as logged: self.poll()
        self.assertIn(MAME, [s["id"] for s in app.lib.systems])
        self.assertIn("1 more game added", app.toast[0]); self.assertIn("more to come", app.toast[0])
        self.assertTrue(any("Background run: 1 more game added to the library" in ln for ln in logged.output))
        self.assertFalse(any(ln.endswith("Library: Insert Coin") for ln in logged.output))   # not the bare reload line
        app.toast = None; self.poll(); self.assertIsNone(app.toast)             # said once
        setup.write_status(pid=os.getpid(), phase="art", added=1, started=1.0)  # tests done, box art next
        self.poll(); self.assertIsNone(app.toast)

    def test_the_library_from_the_tests_shows_before_the_box_art_is_done(self):
        app = self.app
        setup.write_status(pid=os.getpid(), phase="starting", started=2.0); self.poll()
        self.add_arcade(); setup.write_status(pid=os.getpid(), phase="art", added=1, started=2.0)
        self.poll()
        self.assertIn(MAME, [s["id"] for s in app.lib.systems])
        self.assertNotIn("more to come", app.toast[0])

    def test_a_finished_run_is_told_about_once(self):
        app = self.app
        self.add_arcade()
        setup.write_status(pid=999999, phase="done", added=1, not_added=3, started=7.0)   # finished while closed
        self.poll()
        self.assertIn("1 more game added", app.toast[0])                       # told at the next start...
        self.assertTrue(setup.read_status()["seen"])
        app.toast = None; app._bg_run = None                                   # ...Insert Coin started again later
        with self.assertNoLogs("insert-coin", "INFO"): self.poll()
        self.assertIsNone(app.toast)                                           # not told again at every start

    def test_games_added_from_a_terminal_show_on_the_home_screen(self):
        app = self.app
        self.poll(); self.assertIsNone(app.toast)                               # nothing changed: nothing said
        self.add_arcade()                                                       # insert-coin --scan --add, elsewhere
        app.screen_mode = "games"; self.poll()
        self.assertNotIn(MAME, [s["id"] for s in app.lib.systems])              # not while the player is in a list
        app.screen_mode = "systems"
        with self.assertLogs("insert-coin", "INFO") as logged: self.poll()
        self.assertIn(MAME, [s["id"] for s in app.lib.systems])
        self.assertEqual(app.toast[0], "1 more game added")
        self.assertTrue(any("changed outside Insert Coin" in ln for ln in logged.output))
        app.toast = None; self.poll(); self.assertIsNone(app.toast)             # said once

    def test_games_taken_out_from_a_terminal(self):
        app = self.app
        lib = S.read(paths.LIBRARY); lib["systems"][0]["games"] = []; S.write(paths.LIBRARY, lib)
        self.poll()
        self.assertEqual(app.toast[0], "1 game taken out of the library")

    def test_a_library_file_that_cant_be_read_is_left_alone(self):
        app = self.app
        with open(paths.LIBRARY, "w") as f: f.write("{half a file")
        with self.assertLogs("insert-coin", "WARNING"): self.poll()
        self.assertEqual(app.lib_kind, "insertcoin")                            # no switch to RetroArch's playlists
        self.assertIn(NES, [s["id"] for s in app.lib.systems])                  # the games shown stay
        with self.assertNoLogs("insert-coin", "WARNING"): self.poll()           # warned once
        S.write(paths.LIBRARY, {"version": 1, "systems": [{"name": NES, "default_core": None, "games": []}]})
        self.poll(); self.assertIn("taken out", app.toast[0])                   # readable again: read

    def test_the_background_runs_own_reload_isnt_told_twice(self):
        app = self.app
        setup.write_status(pid=os.getpid(), phase="starting", started=3.0); self.poll()
        self.add_arcade(); setup.write_status(pid=os.getpid(), phase="tests", n=1, total=9, added=1, started=3.0)
        self.poll(); self.assertIn("more to come", app.toast[0])
        app.toast = None; self.poll(); self.assertIsNone(app.toast)

    def test_pictures_show_as_they_arrive(self):
        from insertcoin import firstrun
        app = self.app
        setup.write_status(pid=os.getpid(), phase="tests", n=5, total=50, art=True, started=5.0, boot=setup.boot_id())
        app.img.cache["(not there yet)"] = None                                  # a picture looked for before it came
        self.poll(); self.assertNotIn("(not there yet)", app.img.cache)          # looked for again
        app.img.cache["(not there yet)"] = None; self.poll()
        self.assertIn("(not there yet)", app.img.cache)                         # not every 2 s: once a minute
        app._art_next = 0; self.poll(); self.assertNotIn("(not there yet)", app.img.cache)
        self.assertEqual(firstrun.ART_REFRESH, 60)
        setup.write_status(pid=os.getpid(), phase="tests", n=5, total=50, art=False, started=6.0, boot=setup.boot_id())
        app.img.cache["(not there yet)"] = None; app._art_next = 0; self.poll()
        self.assertIn("(not there yet)", app.img.cache)                         # no box art in this run: nothing to look for

    def test_a_box_art_download_is_logged_as_one(self):
        with mock.patch.object(setup.subprocess, "Popen", return_value=mock.Mock(pid=4242)), \
             self.assertLogs("insert-coin", "INFO") as logged:
            setup.start_background([], art=True)
        self.assertIn("Setup: box art download started (pid 4242)", logged.output[-1])
        with mock.patch.object(setup, "get_art", return_value=0), self.assertLogs("insert-coin", "INFO") as logged:
            setup.finish([], art=True)
        self.assertTrue(any(ln.endswith("Setup: box art download done") for ln in logged.output))
        self.assertFalse(any("0 added" in ln for ln in logged.output))

    def test_box_art_that_couldnt_be_had_is_named(self):
        app = self.app
        os.makedirs(paths.THUMB_SYNC_CACHE, exist_ok=True)
        S.write(f"{paths.THUMB_SYNC_CACHE}/lists-missing.json", ["FBNeo - Arcade Games"])
        self.assertEqual(setup.art_lists_missing(), ["Arcade"])                # as players know it
        setup.write_status(pid=os.getpid(), phase="done", art=True, added=0, started=3.0, art_missing=["Arcade"])
        app.screen_mode = "systems"; self.poll()
        self.assertIn("except for Arcade", app.toast[0]); self.assertIn("Download box art", app.toast[0])
        self.assertIn("\n", app.toast[0])                                      # two lines, read in 10 s
        S.write(f"{paths.THUMB_SYNC_CACHE}/lists-missing.json", [])
        self.assertEqual(setup.art_lists_missing(), [])
        setup.write_status(pid=os.getpid(), phase="done", art=True, added=0, started=4.0)
        self.poll(); self.assertEqual(app.toast[0], "Box art downloaded")

    def test_find_games_waits_for_the_run(self):
        app = self.app
        setup.write_status(pid=os.getpid(), phase="tests", n=3, total=50, boot=setup.boot_id())
        app.screen_mode = "quit"; app.quit_sel = app.POWER_MENU.index("Find games"); app.press("a")
        self.assertEqual(app.screen_mode, "systems")
        self.assertIn("Test-starting new games: 3 of 50", app.toast[0])

    def test_no_second_run_from_the_ready_page(self):
        app = self.app; started = []
        app.start_firstrun(from_menu=True); app.fr.update(tests=5, folders=[S.TMP])
        setup.write_status(pid=os.getpid(), phase="art", boot=setup.boot_id())
        with mock.patch.object(setup, "start_background", lambda *a, **k: started.append(a)):
            app.finish_firstrun()
        self.assertEqual(started, [])

    @S.LINUX_PROCESSES
    def test_carried_on_when_insert_coin_starts(self):
        setup.write_status(pid=os.getpid(), phase="art", art=True, boot=OTHER_BOOT)
        started = []
        with mock.patch.object(setup, "start_background", lambda f, art=False, resumes=0: started.append((f, art))):
            self.app.resume_background()
        self.assertEqual(started, [([], True)])
        self.assertIn("box art", self.app.toast[0])

    def test_insert_coin_carries_it_on_when_it_starts(self):
        import insert_coin as ic
        called = []
        with mock.patch.object(setup, "resume", lambda: called.append(1) or "Carrying on with the box art download"), \
             mock.patch("shutil.which", return_value=None):
            app = ic.App(windowed=True)
        self.assertEqual(called, [1]); self.assertIn("box art", app.toast[0])
        with mock.patch.object(setup, "resume", side_effect=AssertionError("not for screenshots")), \
             mock.patch("shutil.which", return_value=None):
            ic.App(shot=f"{S.TMP}/shots")


if __name__ == "__main__":
    unittest.main()
