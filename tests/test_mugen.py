"""MUGEN games: finding their folders, listing them, and starting and closing their programs. All made up."""
import support as S  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import json, os, sys, time, types, unittest
from unittest import mock
import paths
from insertcoin import launch, library, mugen, procs

TOP = f"{S.TMP}/Documents/MUGEN"


def game(name, exes=("mugen.exe",), files=("data/mugen.cfg",), top=TOP, dirs=("chars", "data")):
    d = f"{top}/{name}"
    for x in dirs: os.makedirs(f"{d}/{x}", exist_ok=True)
    for f in (*exes, *files):
        os.makedirs(os.path.dirname(f"{d}/{f}"), exist_ok=True); open(f"{d}/{f}", "w").close()
    return d


class OnWindows(unittest.TestCase):
    def setUp(self):
        S.reset()
        p = mock.patch.object(mugen, "procs", types.SimpleNamespace(WINDOWS=True)); p.start()   # only here: programs still start
        self.addCleanup(p.stop)

    def found(self): return {g.title: (os.path.basename(g.path), g.engine) for g in mugen.find_games()}


class Finding(OnWindows):
    def test_each_kind_of_game(self):
        game("Comet Fighters")
        game("Pixel Brawl", ("PBrawl.exe",))                                        # MUGEN's program, renamed
        game("Moon Duel", ("Ikemen_GO.exe", "VSelect.exe", "chars/Rex/tool.exe"))   # carries a mugen.cfg too
        self.assertEqual(self.found(), {"Comet Fighters": ("mugen.exe", "MUGEN"), "Pixel Brawl": ("PBrawl.exe", "MUGEN"),
                                        "Moon Duel": ("Ikemen_GO.exe", "Ikemen GO")})

    def test_what_is_left_out(self):
        open(f"{game('Tools', ())}/../packed.zip", "w").close()                     # no program; a download still packed
        game("Two Programs", ("one.exe", "two.exe"))                                # which one? never guessed
        game("Other Game", ("other.exe",), files=())                                # chars and data, but not MUGEN
        game("Not A Game", dirs=("data",))
        self.assertEqual(self.found(), {})

    def test_a_tool_beside_a_renamed_program(self):
        game("Pixel Brawl", ("PBrawl.exe", "VSelect.exe"))
        self.assertEqual(self.found()["Pixel Brawl"][0], "PBrawl.exe")

    def test_other_folders(self):
        game("Comet Fighters", top=f"{S.TMP}/far"); d = game("Moon Duel", top=f"{S.TMP}/one")
        S.write(f"{paths.CONFDIR}/mugen_games.json", {"folders": [f"{S.TMP}/far/", d, d]})   # one is the game itself
        self.assertEqual(sorted(self.found()), ["Comet Fighters", "Moon Duel"])
        with open(f"{paths.CONFDIR}/mugen_games.json", "w") as f: f.write("{oops")
        game("Star Clash"); self.assertEqual(sorted(self.found()), ["Star Clash"])

    def test_the_players_own_picture(self):
        game("Comet Fighters"); os.makedirs(mugen.ART); open(f"{mugen.ART}/Comet Fighters.png", "w").close()
        self.assertEqual(mugen.find_games()[0].thumb("Named_Boxarts"), f"{mugen.ART}/Comet Fighters.png")

    def test_not_on_linux(self):
        game("Comet Fighters")
        with mock.patch.object(mugen.procs, "WINDOWS", False): self.assertEqual(mugen.load_playlists(), [])


class InTheLibrary(OnWindows):
    def test_tile_search_favorite_and_recent(self):
        S.sample_library(); game("Comet Fighters"); game("Moon Duel")
        lib = library.Library(); ids = [s["id"] for s in lib.systems]
        tile = lib.systems[ids.index("MUGEN")]; g = tile["games"][0]
        self.assertGreater(ids.index("MUGEN"), ids.index(S.NES)); self.assertEqual(g.title, "Comet Fighters")
        self.assertEqual([x.title for x in lib.search("comet fig")], ["Comet Fighters"])
        self.assertTrue(lib.toggle_favorite(g)); lib.note_launch(g)
        lib = library.Library()                                                     # the next start
        by = {s["id"]: [x.title for x in s["games"]] for s in lib.systems}
        self.assertEqual((by["favorites"], by["recent"]), (["Comet Fighters"], ["Comet Fighters"]))
        self.assertTrue(lib.is_fav(g)); self.assertFalse(lib.toggle_favorite(g))

    def test_no_games_no_tile(self):
        S.sample_library(); self.assertNotIn("MUGEN", [s["id"] for s in library.Library().systems])


class Starting(OnWindows):
    def test_its_own_folder_and_no_sdl_settings(self):
        d = game("Comet Fighters"); g = mugen.find_games()[0]
        with mock.patch.dict(os.environ, {"SDL_APP_NAME": "Insert Coin", "KEEP_ME": "1"}): c = mugen.command(g)
        self.assertEqual((paths.slash(c["cwd"]), paths.slash(c["args"][0])), (d, f"{d}/mugen.exe"))
        self.assertIn("KEEP_ME", c["env"]); self.assertFalse([k for k in c["env"] if k.upper().startswith("SDL_")])

    def play(self, code, quits):
        d = game("Comet Fighters"); g = mugen.find_games()[0]
        m = mock.MagicMock(screen_hidden=True); m.watch_quit_combo = quits
        cmd = {"args": [sys.executable, "-c", code], "cwd": d}
        with mock.patch.object(mugen, "command", lambda g: cmd), mock.patch.object(launch.mugenpad, "set_up", lambda g: "x"), mock.patch.object(launch, "close_browser", lambda pid: os.kill(pid, 15)):
            launch.Launcher.launch_mugen(m, g)
        return m, d

    def test_select_start_closes_it(self):
        def quits(proc): time.sleep(0.3); return True
        t = time.time(); m, _ = self.play("import time; time.sleep(60)", quits)
        self.assertLess(time.time() - t, 20); m.screen_back_from_browser.assert_called_once(); m.err.assert_not_called()

    def test_closing_straight_away_is_said(self):
        m, d = self.play("import os; open('here', 'w').close()", lambda proc: bool(proc.wait()))
        self.assertTrue(os.path.exists(f"{d}/here")); self.assertIn("straight away", m.err.call_args[0][0])
        m.lib.note_launch.assert_not_called()

    def test_the_menu_starts_it(self):
        game("Comet Fighters"); g = mugen.find_games()[0]; m = mock.MagicMock()
        launch.Launcher.launch(m, g); m.launch_mugen.assert_called_once_with(g)


class OnTheScreen(OnWindows):
    def test_splash_details_and_back(self):
        """Without a pad the splash names Alt + F4 (Esc belongs to the game); after it, Recently Played is up to date."""
        import pygame
        from insertcoin import app, screens
        S.sample_library(); game("Comet Fighters")
        a = app.App(windowed=True); self.addCleanup(pygame.quit)
        a.si = [s["id"] for s in a.lib.systems].index("MUGEN"); a.screen_mode = "games"
        g = a.cur_game(); said = []
        real = screens.text
        def text(surf, font, s, *k, **kw): said.append(s); return real(surf, font, s, *k, **kw)
        with mock.patch.object(screens, "text", text):
            a.draw(); a.style = "keyboard"; a.splash(g, web=True)
        self.assertNotIn("No core assigned", said); self.assertIn("MUGEN", " ".join(said))
        self.assertIn("Alt + F4 returns to Insert Coin", " ".join(said))
        self.assertEqual([x.title for x in a.lib.search("mugen")], ["Comet Fighters"])
        a.lib.note_launch(g); a.lists_back()
        self.assertIn("recent", [s["id"] for s in a.lib.systems]); self.assertEqual(a.sys["id"], "MUGEN")

    def test_only_mugen_games_still_opens_the_setup(self):
        import pygame
        from insertcoin import app
        self.addCleanup(pygame.quit); game("Comet Fighters")
        with mock.patch.object(app, "retroarch_installed", lambda: False): a = app.App(windowed=True)
        self.assertEqual(a.screen_mode, "firstrun")
        a.press("b"); self.assertEqual((a.screen_mode, a.sys["id"]), ("systems", "MUGEN"))    # B: on to the games


if __name__ == "__main__": unittest.main()
