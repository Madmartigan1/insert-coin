"""insert-coin --options: the emulators' own settings on the command line (insertcoin/optscli.py), the layer for
every game of an emulator, and the list of options the engine keeps from the last game start."""
import io, json, os, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock
import support  # noqa: F401  (sets up a throwaway HOME before anything else is imported)
import paths
from insertcoin import optscli
from insertcoin.app import check_options
from insertcoin.coreopts import Option, Options, read_catalogue

MESEN = f"mesen{support.SUFFIX}"
OPTS = [Option("mesen_region", "Region", "Which console to be", "system",
               [("Auto", "Auto"), ("NTSC", "NTSC"), ("PAL", "PAL")], "Auto"),
        Option("mesen_palette", "Palette", "", "video", [("Default", "Default"), ("Nes Classic", "NES Classic")], "Default")]
CATS = {"system": ("System", ""), "video": ("Video", "")}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=support.TMP)
        p = mock.patch.object(paths, "OPTIONS", self.dir); p.start(); self.addCleanup(p.stop)
        q = mock.patch.object(optscli, "from_core", lambda f: None); q.start(); self.addCleanup(q.stop)  # no real cores

    def played(self):
        """A game started in the built-in player: the engine kept the core's list."""
        o = Options("Mesen", "Nintendo - Nintendo Entertainment System.lpl", folder=self.dir, ra=support.TMP)
        o.define(OPTS, CATS); o.set_game("Star Pilot (USA)"); o.save_catalogue()

    def run_cli(self, *words, game=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err): code = optscli.main(list(words), game)
        return code, out.getvalue() + err.getvalue()

    def file(self, *parts):
        try: return json.load(open(os.path.join(self.dir, "Mesen", *parts)))["values"]
        except FileNotFoundError: return None


class Layers(Base):
    def test_every_game_of_the_core_sits_below_system_and_game(self):
        o = Options("Mesen", "NES", folder=self.dir, ra=support.TMP); o.define(OPTS, CATS)
        o.save(o.core_path(), {"mesen_region": "PAL", "mesen_palette": "Nes Classic"})
        o.save(o.system_path(), {"mesen_palette": "Default"})
        o = Options("Mesen", "NES", folder=self.dir, ra=support.TMP); o.define(OPTS, CATS); o.set_game("Star Pilot (USA)")
        self.assertEqual((o.value("mesen_region"), o.source("mesen_region")), ("PAL", "core"))
        self.assertEqual((o.value("mesen_palette"), o.source("mesen_palette")), ("Default", "system"))
        o.save(o.game_path(), {"mesen_region": "NTSC"}); o.set_game("Star Pilot (USA)")
        self.assertEqual(o.value("mesen_region"), "NTSC")

    def test_the_list_is_kept_only_by_real_games(self):
        o = Options("Mesen", None, folder=self.dir, writable=False); o.define(OPTS, CATS); o.save_catalogue()
        self.assertFalse(os.path.exists(o.catalogue_path()))                     # test starts write nothing
        self.played()
        opts, cats, game = read_catalogue(o.catalogue_path())
        self.assertEqual(([x.key for x in opts], opts[1].values, cats, game),
                         (["mesen_region", "mesen_palette"], [("Default", "Default"), ("Nes Classic", "NES Classic")],
                          CATS, "Star Pilot (USA)"))


class Command(Base):
    def test_the_list_of_emulators(self):
        self.played(); self.run_cli("mesen", "mesen_region=PAL")
        code, text = self.run_cli()
        self.assertEqual(code, 0)
        self.assertRegex(text, r"mesen +Mesen +1 changed by you")
        self.assertRegex(text, r"\n  fbneo +FinalBurn Neo\n")

    def test_one_emulators_settings(self):
        self.played(); self.run_cli("mesen", "mesen_region=PAL")
        code, text = self.run_cli("Mesen")
        self.assertEqual(code, 0)
        self.assertIn("  mesen_region = PAL   [set by you]", text)
        self.assertIn("  mesen_palette = Default\n", text)
        self.assertIn("Choices: Default, Nes Classic (NES Classic)  (default Default)", text)
        self.assertIn("Region. Which console to be", text)

    def test_an_emulator_not_installed_yet(self):
        with mock.patch.object(optscli, "core_path", lambda f: None):
            code, text = self.run_cli("mesen")
        self.assertEqual(code, 1); self.assertIn("Mesen isn't installed yet", text)

    def test_a_core_that_lists_nothing_without_a_game(self):
        with mock.patch.object(optscli, "core_path", lambda f: "/cores/" + f):
            code, text = self.run_cli("mame2003_plus")
        self.assertEqual(code, 1); self.assertIn("Play any MAME 2003-Plus game once", text)
        self.assertEqual(self.run_cli("mame2003_plus", "mame2003-plus_tate_mode=enabled")[0], 1)
        self.assertEqual(self.run_cli("MAME 2003-Plus", "mame2003-plus_tate_mode=")[0], 0)   # clearing always works

    def test_setting_for_every_game(self):
        self.played()
        code, text = self.run_cli("mesen", "mesen_region=pal", "mesen_palette=NES Classic")    # value or label
        self.assertEqual(code, 0); self.assertIn("For every Mesen game", text)
        self.assertEqual(self.file("Mesen.json"), {"mesen_region": "PAL", "mesen_palette": "Nes Classic"})

    def test_it_replaces_a_systems_own_choice(self):
        self.played()
        o = Options("Mesen", "NES", folder=self.dir); o.save(o.system_path(), {"mesen_region": "NTSC", "mesen_palette": "Default"})
        self.run_cli("mesen", "mesen_region=PAL")
        self.assertEqual(self.file("NES.json"), {"mesen_palette": "Default"})
        self.run_cli("mesen", "mesen_palette=")
        self.assertIsNone(self.file("NES.json"))                                  # an empty file is removed

    def test_just_one_game(self):
        self.played()
        code, text = self.run_cli("mesen", "mesen_region=NTSC", game="Star Pilot (USA)")
        self.assertEqual(code, 0); self.assertIn("For Star Pilot (USA) only", text)
        self.assertEqual(self.file("games", "Star Pilot (USA).json"), {"mesen_region": "NTSC"})
        self.assertIsNone(self.file("Mesen.json"))
        self.run_cli("mesen", "mesen_region=", game="Star Pilot (USA)")
        self.assertIsNone(self.file("games", "Star Pilot (USA).json"))

    def test_mistakes(self):
        self.played()
        for words, game, says in ((["zzz"], None, "no emulator called zzz"), (["mesen", "mesen_region=Mars"], None, "Choices: Auto, NTSC, PAL"),
                                  (["mesen", "nope=1"], None, "no setting called nope"), (["mesen", "mesen_region"], None, "isn't KEY=VALUE"),
                                  (["mesen"], "Star Pilot", "--game goes with a setting"), ([], "Star Pilot", "--game goes with a setting")):
            code, text = self.run_cli(*words, game=game)
            self.assertEqual(code, 2, words); self.assertIn(says, text)
        self.assertIsNone(self.file("Mesen.json"))                                # nothing written

    def test_the_command_line_accepts_it(self):
        for a in (["--options"], ["--options", "mesen"], ["--options", "mesen", "mesen_region=PAL"],
                  ["--options", "mesen", "mesen_region=PAL", "--game", "Star Pilot (USA)"]):
            self.assertIsNone(check_options(a), a)
        for a in (["--game", "x"], ["--options", "mesen", "--game"], ["mesen"], ["--options", "--bogus"]):
            self.assertEqual(check_options(a)[1], 2, a)
        self.assertIn("--options", check_options(["--help"])[0])


if __name__ == "__main__":
    unittest.main()
