"""A game that makes its core crash as it starts gets one more try with the core's safe settings (N64: the software
graphics). They're kept for that game only if it gets past the start; otherwise they're undone."""
import support  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import support as S
import json, os, shutil, tempfile, unittest
from unittest import mock
import paths
from insertcoin import launch
from insertcoin.games import Game

N64 = f"/ra/cores/mupen64plus_next{support.SUFFIX}"
NES_CORE = f"/ra/cores/mesen{support.SUFFIX}"
GAME_FILE = f"{paths.OPTIONS}/Mupen64Plus-Next/games/Comet Dash (USA).json"


def _touch(path):
    with open(path, "wb") as f: f.write(b"\0" * 64)


def _mine(vals):
    with open(GAME_FILE, "w") as f: json.dump({"version": 1, "values": vals}, f)


def values():
    try:
        with open(GAME_FILE) as f: return json.load(f)["values"]
    except FileNotFoundError: return None


class SafeSettings(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(paths.OPTIONS, ignore_errors=True)
        self.dir = tempfile.mkdtemp(dir=support.TMP)

    def play(self, codes, core=N64, name="Comet Dash (USA).n64", retroarch=True):
        """Starts the game; the player's exits come from codes in turn. Returns (commands run, messages shown)."""
        calls, said = [], []
        codes = list(codes)

        class Stub(launch.Launcher):
            settings = {"engine": True}; windowed = False
            sfx = mock.MagicMock(); lib = mock.MagicMock()
            def draw(self): pass
            def splash(self, *a, **k): pass
            def err(self, msg, *a): said.append(msg)
            def back_from_game(self): pass
            def release_pads(self): pass

        def fake_run(args, **k):
            calls.append(args); return mock.Mock(returncode=codes.pop(0) if codes else 0)
        path = f"{self.dir}/{name}"; _touch(path.split("#")[0])
        with mock.patch.object(launch.subprocess, "run", side_effect=fake_run), \
             mock.patch.object(launch.pygame.display, "quit"), \
             mock.patch.object(launch, "after_game", return_value=None), \
             mock.patch.object(launch, "retroarch_installed", return_value=retroarch):
            Stub().launch(Game(name.rsplit(".", 1)[0], path, core, "Nintendo - Nintendo 64.lpl"))
        return [c[0] if c[0] == "retroarch" else "engine" for c in calls], said

    def test_kept_when_the_game_then_starts(self):
        ran, said = self.play([S.CRASH, 0])
        self.assertEqual(ran, ["engine", "engine"])
        self.assertEqual(values(), {"mupen64plus-rdp-plugin": "angrylion"})
        self.assertEqual(said, [launch.SAFE_KEPT])
        self.assertTrue(os.path.exists(f"{paths.LOGDIR}/engine-previous.log"))   # the crash's log kept

    def test_without_retroarch_too(self):
        ran, said = self.play([S.CRASH, 0], retroarch=False)
        self.assertEqual(ran, ["engine", "engine"])
        self.assertEqual(values(), {"mupen64plus-rdp-plugin": "angrylion"})
        self.assertEqual(said, [launch.SAFE_KEPT])
        ran, _ = self.play([S.CRASH, S.CRASH], retroarch=False, name="Moon Raiders.n64")   # no help: nothing else to try
        self.assertEqual(ran, ["engine", "engine"])

    def test_undone_when_it_crashes_with_them_too(self):
        ran, said = self.play([S.CRASH, S.CRASH, 0])
        self.assertEqual(ran, ["engine", "engine", "retroarch"])                   # then RetroArch, as before
        self.assertIsNone(values())
        self.assertNotIn(launch.SAFE_KEPT, said)

    def test_the_games_other_choices_stay(self):
        os.makedirs(os.path.dirname(GAME_FILE))
        _mine({"mupen64plus-aspect": "16:9"})
        self.play([S.CRASH, 0])
        self.assertEqual(values(), {"mupen64plus-aspect": "16:9", "mupen64plus-rdp-plugin": "angrylion"})
        os.remove(GAME_FILE)
        _mine({"mupen64plus-aspect": "16:9"})
        self.play([S.CRASH, S.CRASH, 0])
        self.assertEqual(values(), {"mupen64plus-aspect": "16:9"})                 # undone to exactly what it was

    def test_not_tried_twice(self):
        self.play([S.CRASH, 0])
        ran, _ = self.play([S.CRASH, 0])                                               # it has them; still crashed
        self.assertEqual(ran, ["engine", "retroarch"])

    def test_only_for_a_crash_as_it_starts(self):
        self.assertEqual(self.play([1, 0])[0], ["engine", "retroarch"])           # an error exit, not a crash
        self.assertIsNone(values())

    def test_only_cores_that_have_safe_settings(self):
        ran, _ = self.play([S.CRASH, 0], core=NES_CORE, name="Comet Dash (USA).nes")
        self.assertEqual(ran, ["engine", "retroarch"])
        self.assertFalse(os.path.exists(paths.OPTIONS))

    def test_a_game_in_a_zip_uses_the_name_inside(self):
        from insertcoin import coreopts
        with mock.patch.object(launch, "use_safe_options", wraps=coreopts.use_safe_options) as used:
            self.play([S.CRASH, 0], name="Comet Dash.zip#Comet Dash (USA).z64")
        self.assertEqual(used.call_args[0][:2], ("Mupen64Plus-Next", "Comet Dash (USA)"))


if __name__ == "__main__":
    unittest.main()
