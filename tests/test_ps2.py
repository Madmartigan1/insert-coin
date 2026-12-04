"""PlayStation 2 (ParaLLEl PS2): the BIOS from the player's own console, which every game needs; games recognised
without a test start while it's missing; the message instead of a failed start; the OpenGL renderer default."""
import ctypes as C, os, shutil, unittest
from unittest import mock
import support as S
import paths
from insertcoin import adding, bios, coreopts, launch
from insertcoin.coreopts import Option
from insertcoin.cores import CORES, DEFAULT_CORE, option_defaults
from insertcoin.games import Game

PS2 = "Sony - PlayStation 2"
PCSX2 = "pcsx2_libretro.so"


def bios_file(folder, name="my console.bin", size=None):
    os.makedirs(f"{folder}/pcsx2/bios", exist_ok=True)
    with open(f"{folder}/pcsx2/bios/{name}", "wb") as f: f.write(bytes(size or bios.PS2_BIOS_SIZE))


class Bios(unittest.TestCase):
    def setUp(self):
        self.sys = f"{S.TMP}/ps2-system"; shutil.rmtree(self.sys, ignore_errors=True)
        self.entry = next(b for b in bios.TABLE if b.core == PCSX2)

    def test_any_name_but_the_size_of_a_bios(self):
        self.assertIsNone(bios.locate(self.entry, self.sys))
        bios_file(self.sys, "readme.txt", 100)                                        # not a BIOS
        self.assertIsNone(bios.locate(self.entry, self.sys))
        self.assertEqual(bios.judge(self.entry, None)[0], "missing")
        bios_file(self.sys)
        self.assertTrue(bios.locate(self.entry, self.sys).endswith("my console.bin"))
        self.assertEqual(bios.label(self.entry), "a BIOS file in pcsx2/bios/")

    def test_every_game_needs_it(self):
        core = f"/x/{PCSX2}"
        self.assertIs(bios.needs_missing(core, "/g/Game.cue", self.sys), self.entry)
        bios_file(self.sys)
        self.assertIsNone(bios.needs_missing(core, "/g/Game.cue", self.sys))
        self.assertIsNone(bios.needs_missing("/x/pcsx_rearmed_libretro.so", "/g/Game.cue", self.sys))   # PS1: no

    def test_the_message_comes_before_the_start(self):
        g = Game("Comet Dash 2", "/g/Comet Dash 2 (USA).cue", f"/x/{PCSX2}", f"{PS2}.lpl")
        with mock.patch.object(bios, "SYSTEM", self.sys):
            msg = launch.bios_first(g)
            self.assertIn("PlayStation 2 games need the PlayStation 2 BIOS from your own console\nPut it in ", msg)
            self.assertIn("/pcsx2/bios/", msg)
            self.assertIsNone(launch.bios_first(Game("x", "/g/x.cue", "/x/pcsx_rearmed_libretro.so", "x.lpl")))
            bios_file(self.sys)
            self.assertIsNone(launch.bios_first(g))


class SetupNote(unittest.TestCase):
    def test_told_only_when_ps2_games_are_found(self):
        from insertcoin import setup
        shutil.rmtree(f"{bios.OWN_SYSTEM}/pcsx2", ignore_errors=True)
        none = {"systems": {"Nintendo - Nintendo Entertainment System": {"listed": 3, "new": [], "by_type": []}}}
        some = {"systems": {PS2: {"listed": 0, "new": [{"path": "/g/x.cue"}], "by_type": []}}}
        self.assertEqual(setup.bios_note(none), "")
        self.assertIn("PlayStation 2 games need the PlayStation 2 BIOS from your own console, to start: put it in ~/",
                      setup.bios_note(some))
        bios_file(bios.OWN_SYSTEM)
        self.assertEqual(setup.bios_note(some), "")
        ok, note = setup.get_bios([])
        self.assertNotIn("pcsx2", note)                                                  # not in the general list


class Adding(unittest.TestCase):
    def setUp(self):
        S.sample_library(); S.core(PCSX2)
        shutil.rmtree(f"{paths.SYSTEM}/pcsx2", ignore_errors=True)
        self.known = S.rom("ps2/Comet Dash 2 (USA).cue"); self.other = S.rom("ps2/Pixel Knights 2 (Proto).cue")
        self.report = {"systems": {PS2: {"listed": 0, "new": [{"path": self.known, "name": "Comet Dash 2 (USA)"}],
                                         "by_type": [{"path": self.other, "name": None}], "copies": [], "not_games": []}}}

    def games(self):
        return {g["label"] for s in S.read(paths.LIBRARY)["systems"] if s["name"] == PS2 for g in s["games"]}

    def test_without_the_bios_recognised_games_go_in_untested(self):
        starts = []
        r = adding.add_found(self.report, starter=lambda *a: (starts.append(a), (True, "started"))[1], workers=1)
        self.assertEqual(starts, [])                                                   # nothing could start
        self.assertEqual(self.games(), {"Comet Dash 2 (USA)"})
        self.assertEqual([x["why"] for x in r["not_added"]],
                         ["not tested yet: PlayStation 2 games need the PlayStation 2 BIOS from your own console"])
        again = []                                                                     # still no BIOS: nothing new
        adding.add_found(self.report, starter=lambda *a: (again.append(a), (True, "started"))[1], workers=1)
        self.assertEqual(again, [])
        bios_file(paths.SYSTEM)                                                        # the BIOS is there now
        later = []
        adding.add_found(self.report, starter=lambda *a: (later.append(a[1]), (True, "started"))[1], workers=1)
        self.assertEqual(later, [self.other])                                          # the waiting one is tried
        self.assertEqual(self.games(), {"Comet Dash 2 (USA)", "Pixel Knights 2 (Proto)"})


class Renderer(unittest.TestCase):
    def test_opengl_unless_the_player_chose(self):
        self.assertEqual(DEFAULT_CORE[PS2], PCSX2); self.assertEqual(CORES[PCSX2].name, "ParaLLEl PS2")
        self.assertEqual(option_defaults(f"/x/{PCSX2}"), {"pcsx2_renderer": "OpenGL"})
        self.assertEqual(option_defaults("/x/mesen_libretro.so"), {})
        d = f"{S.TMP}/ps2-opts"; shutil.rmtree(d, ignore_errors=True)
        o = coreopts.Options("ParaLLEl PS2", None, folder=d, ra=d, defaults=option_defaults(PCSX2))
        o.define([Option("pcsx2_renderer", "Renderer", values=[(v, v) for v in ("Auto", "OpenGL", "Vulkan")], default="Auto")])
        self.assertEqual((o.value("pcsx2_renderer"), o.source("pcsx2_renderer")), ("OpenGL", "insert-coin"))
        o.choose("pcsx2_renderer", "Vulkan")
        self.assertEqual(o.value("pcsx2_renderer"), "Vulkan")                         # the player's choice wins

    def test_the_engine_prefers_opengl(self):
        import test_states
        p = test_states.player("mesen"); v = C.c_uint(0)
        self.assertTrue(p.env(56, C.cast(C.pointer(v), C.c_void_p)))
        self.assertEqual(v.value, 3)                                                    # RETRO_HW_CONTEXT_OPENGL_CORE


if __name__ == "__main__":
    unittest.main()
