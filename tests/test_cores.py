"""The core table: one entry per core, and everything derived from it."""
import sys, unittest
import support  # noqa: F401
from insertcoin import cores
from insertcoin.cores import (CORES, DEFAULT_CORE, ENGINE_CORES, core_file, core_short, is_arcade, is_builtin, stick_is_dpad,
                              not_builtin_systems)
from insertcoin.systems import FRIENDLY


class CoreTable(unittest.TestCase):
    def test_built_in_player_cores(self):
        self.assertEqual(len(ENGINE_CORES), 15)
        self.assertIn(f"mesen{support.SUFFIX}", ENGINE_CORES)
        self.assertIn(f"mupen64plus_next{support.SUFFIX}", ENGINE_CORES)         # N64: drawn on the graphics card (glvideo)
        self.assertTrue(is_builtin(f"/x/cores/fbneo{support.SUFFIX}"))
        self.assertFalse(is_builtin(None))

    def test_arcade(self):
        for f in (f"fbneo{support.SUFFIX}", f"mame2003_plus{support.SUFFIX}", f"mame2003{support.SUFFIX}", f"fbalpha2012_cps3{support.SUFFIX}"):
            self.assertTrue(is_arcade(f"/x/{f}"), f)
        self.assertFalse(is_arcade(f"/x/mesen{support.SUFFIX}", "Mesen"))
        # a core missing from the table is judged by the name it reports
        self.assertTrue(is_arcade(f"/x/fbalpha2012_cps1{support.SUFFIX}", "FB Alpha 2012 CPS-1"))
        self.assertFalse(is_arcade(f"/x/someother{support.SUFFIX}", "Some Console"))

    def test_every_default_system_is_known(self):
        for system, f in DEFAULT_CORE.items():
            self.assertIn(system, FRIENDLY, f)
            self.assertIn(f, CORES)

    def test_one_default_core_per_system(self):
        listed = [s for c in CORES.values() for s in c.systems]
        self.assertEqual(len(listed), len(set(listed)))

    def test_systems_left_to_retroarch(self):
        """What the B menu says when the built-in player is switched on."""
        self.assertEqual(not_builtin_systems(), [])                         # none left since 0.8

    def test_the_stick_is_the_dpad_except_on_the_n64(self):
        """N64 games read the stick itself and use the d-pad for other things, as in RetroArch."""
        self.assertFalse(stick_is_dpad(f"/x/mupen64plus_next{support.SUFFIX}"))
        self.assertTrue(stick_is_dpad(f"/x/mesen{support.SUFFIX}"))
        self.assertTrue(stick_is_dpad(f"/x/some_unknown{support.SUFFIX}"))          # as before

    def test_names(self):
        self.assertEqual(core_file(f"/home/me/cores/mesen-s{support.SUFFIX}"), f"mesen-s{support.SUFFIX}")
        self.assertEqual(core_short(f"/home/me/cores/mesen-s{support.SUFFIX}"), "mesen-s")
        self.assertEqual(core_short(None), "")

    def test_file_names_follow_the_system(self):
        """Core files end in _libretro.dll on Windows and _libretro.so on Linux (the libretro buildbot's names)."""
        ending = "_libretro.dll" if sys.platform == "win32" else "_libretro.so"
        self.assertEqual(cores.file("mesen"), "mesen" + ending)
        self.assertTrue(all(f.endswith(ending) for f in CORES), sorted(CORES))
        self.assertIn("mesen" + ending, ENGINE_CORES)

    def test_short_names_from_either_system(self):
        for ending in ("_libretro.so", "_libretro.dll"):                    # a library made on the other system
            self.assertEqual(core_short("C:/RetroArch/cores/fbneo" + ending), "fbneo")
            self.assertEqual(core_short("/x/mame2003_plus" + ending), "mame2003_plus")


if __name__ == "__main__":
    unittest.main()
