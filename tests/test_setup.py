"""First-run setup (1.0 step 3): finding the folders with games, the steps, the background run and its status,
the pad screens and `insert-coin --setup` in a terminal."""
import io, os, shutil, time, unittest
from contextlib import redirect_stdout
from unittest import mock
import support as S
import paths
from insertcoin import adding, bios, desktop, setup
from insertcoin.app import check_options

NES, MAME = S.NES, "MAME 2003-Plus"
HOME = f"{S.TMP}/sethome"


def files(folder, names):
    os.makedirs(folder, exist_ok=True)
    for n in names: open(f"{folder}/{n}", "wb").close()


def a_home(test, links=True):
    shutil.rmtree(HOME, ignore_errors=True); shutil.rmtree(f"{S.TMP}/otherdrive", ignore_errors=True)
    files(f"{HOME}/Documents/Retro/nes", [f"Star Pilot {k}.nes" for k in range(10)])
    files(f"{HOME}/Documents/Retro/arcade", [f"set{k}.zip" for k in range(60)])
    files(f"{HOME}/Documents/Retro", ["notes.txt"])
    files(f"{HOME}/Documents/letters", ["a.txt", "b.odt"])
    files(f"{HOME}/Downloads", ["x.zip", "y.zip"])                               # too few to suggest
    files(f"{HOME}/Music/old", [f"pack{k}.zip" for k in range(7)])               # a few archives: shown, not ticked
    files(f"{HOME}/.hidden/roms", [f"Comet {k}.nes" for k in range(20)])         # hidden folders aren't looked in
    files(f"{HOME}/Games/gb", [f"Pixel {k}.gb" for k in range(6)])
    files(f"{HOME}/Games/web", ["index.html"])
    files(f"{S.TMP}/otherdrive/Arcade", [f"set{k}.zip" for k in range(55)])
    if not links: files(f"{HOME}/Arcade", [f"set{k}.zip" for k in range(55)]); return      # the same, without links
    S.symlink(f"{S.TMP}/otherdrive/Arcade", f"{HOME}/Arcade", test)                    # a linked folder on another drive
    S.symlink(HOME, f"{HOME}/Games/loop", test)                                        # a link loop


class FindingFolders(unittest.TestCase):
    def test_folders_with_games_are_suggested(self):
        a_home(self)
        got = setup.find_game_folders(roots=[HOME])
        self.assertEqual(got, [(f"{HOME}/Documents/Retro", 70, True), (f"{HOME}/Arcade", 55, True),
                               (f"{HOME}/Music/old", 7, False), (f"{HOME}/Games/gb", 6, True)])

    def test_an_everyday_folder_is_split_into_its_game_folders(self):
        """Documents holding a games folder beside an emulator's folder: both suggested, not Documents itself (rc.1
        suggested Documents, and choosing it took in everything in there). Papers with a few game-type files stay out."""
        shutil.rmtree(HOME, ignore_errors=True)
        files(f"{HOME}/Documents/Old Games/nes", [f"Star Pilot {k}.nes" for k in range(30)])
        files(f"{HOME}/Documents/Old Games/gb", [f"Pixel {k}.gb" for k in range(30)])
        files(f"{HOME}/Documents/Arcade Emu/roms", [f"set{k}.zip" for k in range(55)])
        files(f"{HOME}/Documents/Papers", [f"scan{k}.zip" for k in range(6)])
        files(f"{HOME}/Games/nes", [f"Comet {k}.nes" for k in range(20)])        # not an everyday folder: one games
        files(f"{HOME}/Games/gb", [f"Byte {k}.gb" for k in range(20)])          # folder with its systems inside
        self.assertEqual(setup.find_game_folders(roots=[HOME]), [
            (f"{HOME}/Documents/Old Games", 60, True), (f"{HOME}/Documents/Arcade Emu/roms", 55, True), (f"{HOME}/Games", 40, True)])

    def test_inside(self):
        self.assertTrue(setup.inside("/h/Documents/Retro", "/h/Documents"))
        self.assertTrue(setup.inside("/h/Documents", "/h/Documents/"))
        self.assertFalse(setup.inside("/h/Documents", "/h/Documents/Retro"))
        self.assertFalse(setup.inside("/h/Documents2", "/h/Documents"))
        with mock.patch.object(setup.procs, "WINDOWS", True):
            self.assertTrue(setup.inside("C:/Users/p/Documents/RETRO", "c:/users/p/documents"))

    def test_choosing_in_the_terminal(self):
        found = [("/g/a", 70, True), ("/g/b", 7, False), ("/g/c", 6, True)]
        self.assertEqual(setup.choose_folders(found, ""), (["/g/a", "/g/c"], None))          # Enter: the marked ones
        self.assertEqual(setup.choose_folders(found, "2 1 2"), (["/g/b", "/g/a"], None))
        self.assertEqual(setup.choose_folders(found, S.TMP), ([S.TMP], None))               # a folder typed
        self.assertIn("not a number", setup.choose_folders(found, "9")[1])


class ByHand(unittest.TestCase):
    def test_disks_under_mnt_are_looked_through(self):
        S.reset()
        disk = f"{S.TMP}/mnt-here"; os.makedirs(f"{disk}/games-disk", exist_ok=True)
        real = os.scandir
        with mock.patch("os.scandir", lambda p: real(disk if p == "/mnt" else p)), \
             mock.patch.object(setup.procs, "WINDOWS", False):
            self.assertIn(f"{disk}/games-disk", setup.drives())

    def test_counting_a_folder(self):
        S.reset()
        c = f"{S.TMP}/count"
        files(c, ["a.nes", "b.zip", "notes.txt"]); files(f"{c}/sub", ["c.sfc"]); files(f"{c}/.hidden", ["d.nes"])
        self.assertEqual(setup.count_game_files(f"{S.TMP}/count"), 3)


class OnWindows(unittest.TestCase):
    """Windows marks hidden folders (AppData) instead of naming them with a dot; OneDrive is left out (files there may
    be in the cloud only, and reading one downloads it); other drive letters are looked through."""
    def test_onedrive_is_left_out(self):
        a_home(self, links=False)
        files(f"{HOME}/OneDrive/Retro", [f"Moon Raiders {k}.nes" for k in range(30)])
        with mock.patch.object(setup.procs, "WINDOWS", True), mock.patch.object(setup, "HOME", HOME), \
             mock.patch.dict(os.environ, {"OneDrive": f"{HOME}/OneDrive"}):
            got = setup.find_game_folders(roots=[HOME])
            self.assertNotIn("OneDrive", setup.subfolders(HOME))
        self.assertEqual([f for f, _, _ in got], [f"{HOME}/Documents/Retro", f"{HOME}/Arcade", f"{HOME}/Music/old",
                                                  f"{HOME}/Games/gb"])
        with mock.patch.object(setup.procs, "WINDOWS", False):                      # Linux: an ordinary folder
            self.assertIn(f"{HOME}/OneDrive/Retro", [f for f, _, _ in setup.find_game_folders(roots=[HOME])])

    @unittest.skipUnless(setup.procs.WINDOWS, "Windows file marks")
    def test_hidden_folders_are_left_out(self):
        import ctypes
        a_home(self, links=False)
        files(f"{HOME}/AppData/Local/stuff", [f"part{k}.zip" for k in range(40)])
        self.assertTrue(ctypes.windll.kernel32.SetFileAttributesW(f"{HOME}/AppData", 0x2))
        self.assertNotIn(f"{HOME}/AppData/Local/stuff", [f for f, _, _ in setup.find_game_folders(roots=[HOME])])
        self.assertNotIn("AppData", setup.subfolders(HOME))
        self.assertEqual(setup.count_game_files(HOME), 70 + 55 + 7 + 6 + 2)      # its 40 not counted

    def test_a_onedrive_folder_typed_is_refused(self):
        od = f"{S.TMP}/od"; files(f"{od}/Retro", ["a.nes"])
        key = os.path.normcase(os.path.abspath(od))
        with mock.patch.object(setup, "onedrive_folders", lambda: {key}):
            folders, problem = setup.choose_folders([("/g/a", 70, True)], f"{od}/Retro")
            self.assertEqual((folders, problem), ([], setup.ONEDRIVE_NOTE))
            self.assertEqual(setup.choose_folders([("/g/a", 70, True)], "1")[0], ["/g/a"])
            msg, code = check_options(["--scan", f"{od}/Retro"])
            self.assertEqual(code, 2); self.assertIn("OneDrive", msg)
            self.assertIsNone(check_options(["--scan", S.TMP]))
        self.assertFalse(setup.in_onedrive(f"{od}x"))

    def test_other_drives(self):
        kinds = {"C:\\": 3, "D:\\": 3, "E:\\": 2, "F:\\": 4, "G:\\": 5}                # 4 network, 5 CD/DVD
        with mock.patch.object(setup.os, "listdrives", lambda: list(kinds), create=True), \
             mock.patch.object(setup.os.path, "isdir", lambda d: True), \
             mock.patch.dict(os.environ, {"SystemRoot": "C:\\Windows"}):
            self.assertEqual(setup.windows_drives(kinds.get), ["D:/", "E:/"])


class Steps(unittest.TestCase):
    def setUp(self):
        S.reset(); shutil.rmtree(bios.OWN_SYSTEM, ignore_errors=True)

    def test_bios_files_found_with_the_games(self):
        files(f"{S.TMP}/g/snes/bios", ["BS-X.bin"])                                     # no checksum known: by name
        with open(f"{S.TMP}/g/gba_bios.bin", "wb") as f: f.write(b"not the real one")   # wrong checksum: left
        self.assertEqual(setup.find_bios([f"{S.TMP}/g"]), ["BS-X.bin"])
        self.assertTrue(os.path.exists(f"{bios.OWN_SYSTEM}/BS-X.bin"))
        self.assertFalse(os.path.exists(f"{bios.OWN_SYSTEM}/gba_bios.bin"))
        self.assertEqual(setup.find_bios([f"{S.TMP}/g"]), [])                            # never replaced

    def test_the_bios_step_counts_whats_there(self):
        with mock.patch.object(bios, "RA_SYSTEM", f"{S.TMP}/no-retroarch"):
            files(f"{S.TMP}/g2/snes/bios", ["BS-X.bin"])
            ok, note = setup.get_bios([f"{S.TMP}/g2"])
            self.assertTrue(note.startswith("1 file in the BIOS folder (1 new, 1 found with your games)"), note)
            ok, note = setup.get_bios([f"{S.TMP}/g2"])                                   # again: nothing new
            self.assertTrue(note.startswith("1 file in the BIOS folder;") or note == "1 file in the BIOS folder", note)

    def report(self):
        return {"systems": {NES: {"listed": 0, "new": [{"path": S.rom("nes/Star Pilot (USA).nes"), "name": "Star Pilot (USA)"}],
                                 "by_type": [{"path": S.rom("nes/Star Pilot (Hack).nes"), "name": None}], "copies": [], "not_games": []},
                            MAME: {"listed": 0, "new": [{"path": S.rom("arcade/galaxy.zip"), "name": "Galaxy Run"}],
                                   "by_type": [], "copies": [], "not_games": []}}}

    def test_recognised_games_go_in_without_a_start(self):
        shutil.rmtree(paths.RA, ignore_errors=True)
        os.makedirs(paths.CORES_DIR, exist_ok=True); open(f"{paths.CORES_DIR}/mesen{S.SUFFIX}", "a").close()
        starts = []
        real = adding.add_found
        def add_found(report, **kw):                     # what add_found would test-start goes to a counting starter
            return real(report, starter=lambda core, rom, env: (starts.append(rom), (True, "started"))[1], **kw)
        with mock.patch.object(adding, "add_found", add_found):
            self.assertEqual(setup.add_recognised(self.report()), 1)
            more = self.report(); more["systems"][NES]["new"] = [{"path": S.rom("nes/Comet Dash (USA).nes"), "name": "Comet Dash (USA)"}]
            self.assertEqual(setup.add_recognised(more), 0)                               # not empty now: background
            labels = [g["label"] for s in S.read(paths.LIBRARY)["systems"] for g in s["games"]]
            self.assertEqual(labels, ["Star Pilot (USA)"])
            self.assertEqual(setup.to_test(self.report()), 2)                             # the one added isn't counted
            with mock.patch.object(adding, "recognised", lambda r: {S.rom("nes/Comet Dash (USA).nes")}):
                self.assertEqual(setup.add_recognised(more, fresh=True), 1)               # the library this setup made
        self.assertEqual(starts, [])                                                       # nothing was test-started

    def test_with_retroarch_and_no_library_everything_waits_for_the_background(self):
        S.sample_library()
        if os.path.exists(paths.LIBRARY): os.remove(paths.LIBRARY)
        self.assertEqual(setup.add_recognised(self.report()), 0)
        self.assertFalse(os.path.exists(paths.LIBRARY))

    def test_databases_kept_when_there(self):
        os.makedirs(os.path.dirname(paths.DATABASES), exist_ok=True)
        from insertcoin import databases
        S.write(databases.MANIFEST, {"files": 151})
        with mock.patch.object(databases, "install", side_effect=AssertionError("no download")):
            self.assertEqual(setup.get_databases(), (True, "already there"))
        os.remove(databases.MANIFEST)
        with mock.patch.object(databases, "install", side_effect=OSError("no network")):
            ok, note = setup.get_databases()
        self.assertFalse(ok); self.assertIn("no network", note)


class Background(unittest.TestCase):
    def setUp(self):
        S.reset()
        if os.path.exists(setup.STATUS): os.remove(setup.STATUS)

    def test_the_background_run_reports_its_progress(self):
        seen = []
        def add_found(report, progress=None, **kw):
            progress(1, 2); seen.append(setup.read_status()); progress(2, 2)
            return {"added": {NES: 3}, "not_added": [{}]}
        arts = []
        with mock.patch("insertcoin.scanner.scan", return_value={"systems": {}}), \
             mock.patch.object(adding, "add_found", add_found), \
             mock.patch.object(setup, "get_art", lambda out=None: arts.append(1) or 0):
            setup.finish([S.TMP], art=True)
        self.assertEqual((seen[0]["phase"], seen[0]["n"], seen[0]["total"]), ("tests", 1, 2))
        st = setup.read_status()
        self.assertEqual((st["phase"], st["added"], st["not_added"]), ("done", 3, 1))
        self.assertEqual(len(arts), 2)                                                     # alongside, then for the new ones
        self.assertFalse(setup.running(st))
        self.assertTrue(setup.running({"phase": "tests", "pid": os.getpid()}))
        self.assertFalse(setup.running({"phase": "tests", "pid": 0x7ffffff0}))           # it stopped (closed, crashed)

    def test_box_art_only(self):
        arts = []
        with mock.patch("insertcoin.scanner.scan", side_effect=AssertionError("no folders: nothing to scan")), \
             mock.patch.object(adding, "add_found", side_effect=AssertionError("nothing to test-start")), \
             mock.patch.object(setup, "get_art", lambda out=None: arts.append(1) or 0):
            setup.finish([], art=True)
        st = setup.read_status()
        self.assertEqual((st["phase"], st["added"], st["art"]), ("done", 0, True))
        self.assertGreaterEqual(len(arts), 1)


class Options(unittest.TestCase):
    def test_setup_takes_folders(self):
        self.assertIsNone(check_options(["--setup"]))
        self.assertIsNone(check_options(["--setup", S.TMP]))
        self.assertIn("no such folder", check_options(["--setup", f"{S.TMP}/nothing"])[0])

    def test_art_on_its_own(self):
        self.assertIsNone(check_options(["--art"]))
        self.assertIn("--art", check_options(["--help"])[0])

    def test_the_art_check_reports_progress(self):
        class P:
            def __init__(self, out): self.stdout, self.code = iter(out), 0
            def wait(self, timeout=None): return 0
            def poll(self): return 0
            def kill(self): pass
        out = ["Looking up box art: 1 of 2 systems (Star Console)\n", "Looking up box art: 2 of 2 systems (Comet 16)\n",
               "Star Console      have 0 ...\n", "TOTAL downloads: 40 ~5 MB\n"]
        seen = []
        with mock.patch("subprocess.Popen", lambda *a, **k: P(out)):
            self.assertEqual(setup.art_estimate(seen.append), (40, 5))
        self.assertEqual(seen, ["1 of 2 systems (Star Console)", "2 of 2 systems (Comet 16)"])
        with mock.patch("subprocess.Popen", lambda *a, **k: P(["no list on GitHub either\n"])):
            with self.assertRaisesRegex(RuntimeError, "GitHub"): setup.art_estimate()

    def test_how_much_art(self):
        self.assertEqual(setup.amount(1, 0), "1 picture, under 1 MB")
        self.assertEqual(setup.amount(1_234, 160), "1,234 pictures, about 160 MB")

    def test_art_in_the_terminal(self):
        got = []
        with mock.patch.object(setup, "art_estimate", lambda p=None: (40, 5)), \
             mock.patch.object(setup, "get_art", lambda out=None: got.append(1) or 0), redirect_stdout(io.StringIO()) as out:
            setup.terminal_art(ask=lambda q: "n"); self.assertEqual(got, [])              # no: nothing downloaded
            setup.terminal_art(ask=lambda q: "y"); self.assertEqual(got, [1])
        with mock.patch.object(setup, "art_estimate", lambda p=None: (0, 0)), redirect_stdout(io.StringIO()) as out:
            setup.terminal_art(ask=lambda q: self.fail("nothing to ask"))
        self.assertIn("already has it", out.getvalue())


class Terminal(unittest.TestCase):
    def test_the_whole_setup_in_a_terminal(self):
        S.reset(); a_home(self)
        calls = []
        rep = {"systems": {NES: {"listed": 0, "new": [], "by_type": [], "copies": [], "not_games": []}},
               "files": 6, "files_read": 6, "took": 0.1, "roots": [f"{HOME}/Games/gb"], "unknown": [], "unreadable": []}
        with mock.patch.object(setup, "find_game_folders", return_value=setup.find_game_folders(roots=[HOME])), \
             mock.patch.object(setup, "get_databases", lambda p=None: (calls.append("db"), (True, "151 downloaded"))[1]), \
             mock.patch.object(setup, "get_cores", lambda p=None: (calls.append("cores"), (True, "16 ready"))[1]), \
             mock.patch.object(setup, "get_bios", lambda f, p=None: (calls.append(("bios", tuple(f))), (True, "3 files"))[1]), \
             mock.patch.object(setup, "find_games", lambda f, p=None: rep), \
             mock.patch.object(setup, "add_recognised", lambda r, p=None: 12), \
             mock.patch.object(setup, "art_estimate", lambda p=None: (40, 5)), \
             mock.patch.object(setup, "get_art", lambda out=None: calls.append("art")):
            answers = iter(["4", "y", "n"])                                        # folder 4, box art yes, login no
            out = io.StringIO()
            with redirect_stdout(out): code = setup.terminal([], ask=lambda q: next(answers), interactive=True)
        self.assertEqual(code, 0)
        self.assertFalse(desktop.autostart_on())
        self.assertIn("insert-coin --autostart on", out.getvalue())
        self.assertEqual(calls, ["db", "cores", ("bios", (f"{HOME}/Games/gb",)), "art"])
        self.assertIn("12 games the databases recognise were added", out.getvalue())
        self.assertIn("* 1. ", out.getvalue()); self.assertIn("    3. ", out.getvalue())   # marked / not marked

    def test_no_answer_means_no(self):
        """--art (or --setup) with nothing to read the answer from, or Ctrl+Z / Ctrl+D: a no, never a crash."""
        S.reset(); a_home(self, links=False)
        def nothing(q): raise EOFError
        got = []
        out = io.StringIO()
        with mock.patch.object(setup, "art_estimate", lambda p=None: (40, 5)), \
             mock.patch.object(setup, "get_art", lambda out=None: got.append("art")), redirect_stdout(out):
            self.assertEqual(setup.terminal_art(ask=nothing), 0)
            setup.ask_autostart(nothing)
            with mock.patch.object(setup, "find_game_folders", return_value=setup.find_game_folders(roots=[HOME])):
                self.assertEqual(setup.terminal([], ask=nothing, interactive=True), 2)
        self.assertEqual(got, []); self.assertFalse(desktop.autostart_on())
        self.assertIn("insert-coin --art", out.getvalue()); self.assertIn("Nothing chosen", out.getvalue())


class PadScreens(unittest.TestCase):
    def setUp(self):
        S.reset(); shutil.rmtree(paths.RA, ignore_errors=True)
        if os.path.exists(setup.STATUS): os.remove(setup.STATUS)
        import insert_coin as ic
        with mock.patch("shutil.which", return_value=None):
            self.app = ic.App(shot=f"{S.TMP}/shots")
        self.app._thread = lambda target: target()                       # do the work right away
        self.app.style = "xbox"; self.app.start_firstrun()

    def press(self, *acts):
        for a in acts: self.app.press(a); self.app.draw()

    def test_from_welcome_to_playing(self):
        app = self.app
        self.assertEqual((app.screen_mode, app.fr["page"]), ("firstrun", "welcome"))
        app.draw()
        found = [(f"{S.TMP}/a", 70, True), (f"{S.TMP}/b", 7, False)]
        started = []
        def add(report, p=None, fresh=False):
            S.write(paths.LIBRARY, {"version": 1, "systems": [{"name": NES, "default_core": S.core(f"mesen{S.SUFFIX}"),
                    "games": [{"label": "Star Pilot (USA)", "path": S.rom("nes/Star Pilot (USA).nes"), "core": None,
                               "db": f"{NES}.lpl"}]}]})
            return 1
        with mock.patch.object(setup, "find_game_folders", return_value=found), \
             mock.patch.object(setup, "get_databases", lambda p=None: (True, "151 downloaded")), \
             mock.patch.object(setup, "get_cores", lambda p=None: (False, "15 ready; not installed: Stella")), \
             mock.patch.object(setup, "get_bios", lambda f, p=None: (True, "3 files")), \
             mock.patch.object(setup, "find_games", lambda f, p=None: {"systems": {NES: {"listed": 0, "new": [], "by_type": [], "copies": [], "not_games": []}}}), \
             mock.patch.object(setup, "add_recognised", add), mock.patch.object(setup, "to_test", lambda r: 25), \
             mock.patch.object(setup, "art_estimate", lambda p=None: (40, 5)), \
             mock.patch.object(setup, "start_background", lambda f, art=False: started.append((f, art))):
            self.press("a")
            self.assertEqual((app.fr["page"], app.fr["pick"]), ("folders", {0}))     # the likely one is ticked
            self.press("down", "a", "up", "a")                                         # tick the second, untick the first
            self.press("down", "down", "down", "a")                                    # past Choose another folder: Continue
            self.assertEqual(app.fr["folders"], [f"{S.TMP}/b"])
            self.assertEqual(app.fr["page"], "art")
            steps = {k: (st, note) for k, _, st, note in app.fr["steps"]}
            self.assertEqual(steps["cores"], ("failed", "15 ready; not installed: Stella"))
            self.assertEqual(steps["add"][0], "done")
            self.press("a")                                                            # download box art
            self.assertEqual(app.fr["page"], "login")
            self.assertFalse(desktop.autostart_on())
            self.press("a")                                                            # start on login: yes
            self.assertEqual(app.fr["page"], "done")
            self.assertTrue(desktop.autostart_on())
            self.press("a")
        self.assertEqual(started, [([f"{S.TMP}/b"], True)])
        self.assertEqual(app.screen_mode, "systems")
        self.assertIn(NES, [s["id"] for s in app.lib.systems])
        self.assertEqual(app.settings["library"], "insertcoin")

    def test_nothing_ticked_and_no_folders(self):
        app = self.app
        with mock.patch.object(setup, "find_game_folders", return_value=[(f"{S.TMP}/b", 7, False)]):
            self.press("a", "down", "down", "a")
        self.assertEqual(app.fr["page"], "folders")                                    # nothing ticked: stays
        self.press("b", "b")
        self.assertFalse(app.running if hasattr(app, "running") else False)           # no games: B leaves
        app.start_firstrun()
        with mock.patch.object(setup, "find_game_folders", return_value=[]):
            self.press("a")
        self.assertEqual(app.fr["page"], "nofolders")

    def test_back_from_ready_to_add_a_forgotten_folder(self):
        app = self.app; calls = []
        found = [(f"{S.TMP}/a", 70, True), (f"{S.TMP}/b", 7, False)]
        def add(report, p=None, fresh=False):
            calls.append(fresh); return 10 if len(calls) == 1 else 5
        empty = {"systems": {NES: {"listed": 0, "new": [], "by_type": [], "copies": [], "not_games": []}}}
        with mock.patch.object(setup, "find_game_folders", return_value=found), \
             mock.patch.object(setup, "get_databases", lambda p=None: (True, "")), \
             mock.patch.object(setup, "get_cores", lambda p=None: (True, "")), \
             mock.patch.object(setup, "get_bios", lambda f, p=None: (True, "")), \
             mock.patch.object(setup, "find_games", lambda f, p=None: empty), \
             mock.patch.object(setup, "library_is_empty", side_effect=[True, False]), \
             mock.patch.object(setup, "add_recognised", add), mock.patch.object(setup, "to_test", lambda r: 0), \
             mock.patch.object(setup, "art_estimate", lambda p=None: (0, 0)):
            self.press("a", "down", "down", "down", "a")                               # Continue with the first folder
            self.assertEqual(app.fr["page"], "login")
            self.press("b")                                                            # not on login
            self.assertEqual(app.fr["page"], "done")
            self.assertFalse(desktop.autostart_on())
            self.press("b")                                                            # forgot one: back to the list
            self.assertEqual((app.fr["page"], app.fr["sel"]), ("folders", 2))          # on Choose another folder…
            self.press("up", "a", "down", "down", "a")                                 # tick the second, Continue
            self.assertEqual(app.fr["folders"], [f"{S.TMP}/a", f"{S.TMP}/b"])
            self.assertEqual(app.fr["page"], "done")
        self.assertEqual(calls, [True, True])               # the library this setup made still takes recognised games
        self.assertEqual(app.fr["added"], 15)

    def to_row(self, name):
        """Move the browser's selection onto a folder's row."""
        rows = self.app.browse_rows()
        k = next(i for i, (kind, n) in enumerate(rows) if n == name)
        self.app.fr["bsel"] = 0; self.press(*["down"] * k)

    def test_choosing_a_folder_by_hand(self):
        app = self.app
        games = f"{S.TMP}/Stuff/My Games"
        files(games, [f"Game {k}.nes" for k in range(6)])
        os.makedirs(f"{S.TMP}/Stuff/Empty", exist_ok=True); os.makedirs(f"{S.TMP}/.hidden", exist_ok=True)
        with mock.patch.object(setup, "find_game_folders", return_value=[(f"{S.TMP}/b", 7, False)]):
            self.press("a")
        self.press("down", "a")                                                        # Choose another folder…
        self.assertEqual((app.fr["page"], app.fr["bdir"]), ("browse", paths.HOME))
        self.assertNotIn(".hidden", app.fr["blist"])
        self.to_row("Stuff"); self.press("a")
        self.assertEqual(app.fr["bdir"], f"{S.TMP}/Stuff")
        self.to_row("Empty"); self.press("a")
        self.press("a")                                                                # Use this folder: no games in it
        self.assertEqual(app.fr["page"], "browse")
        self.press("left")                                                             # up, onto the folder it was in
        self.assertEqual((app.fr["bdir"], app.browse_rows()[app.fr["bsel"]][1]), (f"{S.TMP}/Stuff", "Empty"))
        self.to_row("My Games"); self.press("a")
        self.press("a")                                                                # Use this folder
        self.assertEqual(app.fr["page"], "folders")
        self.assertEqual(app.fr["found"][-1], (games, 6, True))
        self.assertEqual((app.fr["pick"], app.fr["sel"]), ({1}, 1))                    # ticked and selected
        self.press("down", "a")                                                        # the same folder again: no new row
        self.assertEqual(app.fr["bdir"], games)                                        # the browser opens where it was
        self.press("a"); self.assertEqual((len(app.fr["found"]), app.fr["pick"]), (2, {1}))
        app._thread = lambda target: None                                              # don't start the real work
        self.press("down", "down", "a")
        self.assertEqual((app.fr["page"], app.fr["folders"]), ("working", [games]))

    def test_a_folder_chosen_inside_a_ticked_one_unticks_it(self):
        """rc.1: 'Documents' was suggested and stayed ticked when its games folder was chosen by hand, so all of
        Documents was scanned. The folder chosen by hand is the one meant; others unrelated stay ticked."""
        app = self.app
        docs, other = f"{S.TMP}/Docs", f"{S.TMP}/Other"
        files(f"{docs}/Retro", [f"Game {k}.nes" for k in range(6)]); files(other, [f"Game {k}.gb" for k in range(6)])
        with mock.patch.object(setup, "find_game_folders", return_value=[(docs, 60, True), (other, 6, True)]):
            self.press("a")
        self.assertEqual(app.fr["pick"], {0, 1})
        app.fr["bdir"] = f"{docs}/Retro"; app._count()
        self.assertEqual(app.fr["pick"], {1, 2})                                      # Docs unticked, Other kept
        app.fr["bdir"] = docs; app._count()                                           # and the other way round
        self.assertEqual(app.fr["pick"], {0, 1})

    def test_no_folders_found_offers_choosing_one(self):
        app = self.app
        with mock.patch.object(setup, "find_game_folders", return_value=[]):
            self.press("a")
            self.assertEqual(app.fr["page"], "nofolders")
            self.press("a"); self.assertEqual(app.fr["page"], "browse")
            self.press("b"); self.assertEqual(app.fr["page"], "nofolders")             # back where it came from
            self.press("y"); self.assertEqual(app.fr["page"], "nofolders")             # looked again
        self.press("a"); self.press("up")
        self.assertEqual(app.browse_rows()[0][0], "use")
        app.browse_to("/"); self.assertNotIn(("up", None), app.browse_rows())          # nothing above the top

    def test_nothing_found_with_onedrive_says_why(self):
        app = self.app
        with mock.patch.object(setup, "find_game_folders", return_value=[]), \
             mock.patch.object(setup, "has_onedrive", return_value=True):
            self.press("a")
        self.assertEqual((app.fr["page"], app.fr["onedrive"]), ("nofolders", True))

    @unittest.skipUnless(setup.procs.WINDOWS, "drive letters")
    def test_the_browser_reaches_the_other_drives(self):
        app = self.app; d = os.path.splitdrive(S.TMP)[0] + "/"
        with mock.patch.object(setup, "windows_drives", lambda **k: [d, "Q:/"]):
            self.press("a") if app.fr["page"] == "welcome" else None
            app.open_browser(); app.browse_to(d)
            self.press("left")                                                          # above the drive: the drives
            self.assertEqual((app.fr["bdir"], app.browse_rows()), ("", [("dir", d), ("dir", "Q:/")]))
            self.assertEqual(app.fr["bsel"], 0)
            self.press("left"); self.assertEqual(app.fr["bdir"], "")                    # nothing above that
            self.press("down", "a"); self.assertEqual(app.fr["bdir"], "Q:/")

    def test_the_background_run_shows_and_its_games_appear(self):
        app = self.app
        S.write(paths.LIBRARY, {"version": 1, "systems": [{"name": NES, "default_core": S.core(f"mesen{S.SUFFIX}"),
                "games": [{"label": "Star Pilot (USA)", "path": S.rom("nes/Star Pilot (USA).nes"), "core": None, "db": f"{NES}.lpl"}]}]})
        app.reload_library(); app.screen_mode = "systems"
        setup.write_status(pid=os.getpid(), phase="tests", n=5, total=25)
        app._bg_next = 0; app.poll_background(); app.draw()
        self.assertEqual(app.bg["n"], 5)
        setup.write_status(pid=os.getpid(), phase="done", added=4, not_added=21)
        app._bg_next = 0; app.poll_background()
        self.assertIsNone(app.bg)
        self.assertIn("4 more games added", app.toast[0])
        self.assertTrue(setup.read_status()["seen"])
        app.toast = None; app._bg_next = 0; app.poll_background()
        self.assertIsNone(app.toast)                                                   # said once

    def test_the_menu_opens_it_again(self):
        app = self.app
        S.write(paths.LIBRARY, {"version": 1, "systems": [{"name": NES, "default_core": S.core(f"mesen{S.SUFFIX}"),
                "games": [{"label": "Star Pilot (USA)", "path": S.rom("nes/Star Pilot (USA).nes"), "core": None, "db": f"{NES}.lpl"}]}]})
        app.reload_library(); app.screen_mode = "quit"
        app.quit_sel = app.POWER_MENU.index("Find games"); self.press("a")
        self.assertEqual((app.screen_mode, app.fr["from_menu"]), ("firstrun", True))
        self.press("b")
        self.assertEqual(app.screen_mode, "systems")                                   # B goes back, not out

    def test_the_menu_downloads_box_art(self):
        app = self.app; started = []
        S.write(paths.LIBRARY, {"version": 1, "systems": [{"name": NES, "default_core": S.core(f"mesen{S.SUFFIX}"),
                "games": [{"label": "Star Pilot (USA)", "path": S.rom("nes/Star Pilot (USA).nes"), "core": None, "db": f"{NES}.lpl"}]}]})
        app.reload_library()
        def menu():
            app.screen_mode = "quit"; app.quit_sel = app.POWER_MENU.index("Download box art"); self.press("a")
        with mock.patch.object(setup, "art_estimate", lambda p=None: (40, 5)), \
             mock.patch.object(setup, "start_background", lambda f, art=False: started.append((f, art))):
            menu(); self.assertEqual((app.screen_mode, app.fr["page"]), ("firstrun", "art"))
            self.press("b"); self.assertEqual((app.screen_mode, started), ("systems", []))   # not now
            menu(); self.press("a")
        self.assertEqual((app.screen_mode, started), ("systems", [([], True)]))
        with mock.patch.object(setup, "art_estimate", lambda p=None: (0, 0)):
            menu()
        self.assertEqual(app.screen_mode, "systems")                                       # nothing missing: says so
        with mock.patch.object(setup, "art_estimate", side_effect=OSError("no network")):
            menu()
        self.assertEqual(app.screen_mode, "systems")
        with mock.patch.object(setup, "read_status", lambda: {"phase": "art", "pid": os.getpid()}):
            menu()
        self.assertEqual(app.screen_mode, "systems")                                       # one at a time
        setup.write_status(phase="done", art=True, added=0)
        with mock.patch.object(app, "say") as said:
            app._bg_next = 0; app.poll_background()
        said.assert_called_with("Box art downloaded", 4.0)



if __name__ == "__main__":
    unittest.main()
