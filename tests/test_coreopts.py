"""Core options: what a core offers (the three libretro forms), which value it gets, and where the player's choices
are kept (per system, or just for one game)."""
import ctypes as C, json, os, tempfile, unittest
import support  # noqa: F401  (sets up a throwaway HOME before anything else is imported)
import pygame
import engine
from insertcoin import coreopts
from insertcoin.coreopts import Option, Options
import test_states                                     # its fake core player (imported as a module: its tests run once)


def opts(ra_lines=None, writable=True, system="Star System"):
    d = tempfile.mkdtemp(dir=support.TMP)
    ra = f"{d}/ra"; os.makedirs(f"{ra}/config/Fake Core")
    if ra_lines: open(f"{ra}/config/Fake Core/Fake Core.opt", "w").write("\n".join(ra_lines) + "\n")
    o = Options("Fake Core", system, writable=writable, ra=ra, folder=f"{d}/options")
    o.define([Option("fake_region", "Region", "Which console", "sys", [("auto", "Auto"), ("ntsc", "NTSC"), ("pal", "PAL")], "auto"),
              Option("fake_palette", "Palette", "", "", [("default", "Default"), ("warm", "Warm")], "default"),
              Option("fake_fixed", "Fixed", "", "sys", [("on", "On")], "on")],
             {"sys": ("System", "")})
    return o


class Values(unittest.TestCase):
    def test_the_core_default_first(self):
        self.assertEqual(opts().value("fake_region"), "auto")

    def test_retroarch_then_system_then_game_then_the_core_itself(self):
        o = opts(['fake_region = "ntsc"'])
        self.assertEqual((o.value("fake_region"), o.source("fake_region")), ("ntsc", "retroarch"))
        o.choose("fake_region", "pal")
        self.assertEqual((o.value("fake_region"), o.source("fake_region")), ("pal", "system"))
        o.set_game("Star Pilot (USA)"); o.choose("fake_region", "ntsc", just_game=True)
        self.assertEqual((o.value("fake_region"), o.source("fake_region")), ("ntsc", "game"))
        o.core_sets("fake_region", "auto")
        self.assertEqual(o.value("fake_region"), "auto")

    def test_a_value_the_core_doesnt_offer_is_skipped(self):
        o = opts(['fake_region = "secam"'])
        self.assertEqual((o.value("fake_region"), o.source("fake_region")), ("auto", "default"))

    def test_an_option_the_core_never_described(self):
        o = opts(['fake_extra = "yes"'])
        self.assertEqual(o.value("fake_extra"), "yes")
        self.assertIsNone(o.value("fake_unknown"))

    def test_the_old_form(self):
        o = coreopts.v0_option("fake_speed", "Speed; normal|fast|slow")
        self.assertEqual((o.desc, o.default, [v for v, _ in o.values]), ("Speed", "normal", ["normal", "fast", "slow"]))


class Files(unittest.TestCase):
    def test_a_system_choice_is_kept_for_every_game(self):
        o = opts(); o.set_game("Star Pilot (USA)"); o.choose("fake_palette", "warm")
        again = Options("Fake Core", "Star System", ra=support.TMP, folder=o.folder); again.define(list(o.defs.values()))
        again.set_game("Comet Dash (USA)")
        self.assertEqual(again.value("fake_palette"), "warm")
        self.assertEqual(json.load(open(o.system_path()))["values"], {"fake_palette": "warm"})

    def test_just_this_game(self):
        o = opts(); o.set_game("Star Pilot (USA)"); o.choose("fake_palette", "warm", just_game=True)
        self.assertFalse(os.path.exists(o.system_path()))
        o.set_game("Comet Dash (USA)"); self.assertEqual(o.value("fake_palette"), "default")
        o.set_game("Star Pilot (USA)"); self.assertEqual(o.value("fake_palette"), "warm")
        o.forget_game()
        self.assertFalse(os.path.exists(o.game_path())); self.assertEqual(o.value("fake_palette"), "default")

    def test_a_system_choice_replaces_the_games_own(self):
        o = opts(); o.set_game("Star Pilot (USA)")
        o.choose("fake_palette", "warm", just_game=True); o.choose("fake_palette", "default")
        self.assertEqual((o.value("fake_palette"), o.source("fake_palette")), ("default", "system"))
        self.assertFalse(os.path.exists(o.game_path()))

    def test_test_runs_never_write(self):
        o = opts(writable=False); o.set_game("Star Pilot (USA)")
        o.choose("fake_palette", "warm"); o.choose("fake_region", "pal", just_game=True)
        self.assertEqual(o.value("fake_palette"), "warm")
        self.assertFalse(os.path.exists(o.folder))

    def test_a_damaged_file(self):
        o = opts(); os.makedirs(os.path.dirname(o.system_path()), exist_ok=True)
        open(o.system_path(), "w").write("{not json")
        again = Options("Fake Core", "Star System", ra=support.TMP, folder=o.folder)
        self.assertEqual(again.mine, {})


class Screen(unittest.TestCase):
    def test_groups(self):
        o = opts()
        self.assertEqual([(t, [x.key for x in g]) for _, t, g in o.groups()],
                         [("General", ["fake_palette"]), ("System", ["fake_region"])])     # one-value options left out
        o.set_visible("fake_region", False)
        self.assertEqual([t for _, t, _ in o.groups()], ["General"])

    def test_the_change_is_told_once(self):
        o = opts(); self.assertFalse(o.take_changed())
        o.choose("fake_palette", "warm")
        self.assertTrue(o.take_changed()); self.assertFalse(o.take_changed())


def cstr(keep, s):
    b = C.create_string_buffer(s.encode()); keep.append(b); return C.cast(b, C.c_char_p)


def values(keep, pairs):
    arr = (engine.OptValue * engine.OPT_VALUES_MAX)()
    for i, (v, lb) in enumerate(pairs): arr[i] = engine.OptValue(cstr(keep, v), cstr(keep, lb) if lb else None)
    return arr


class FromTheCore(unittest.TestCase):
    """The engine reading what a real core hands over (libretro.h structures)."""
    @classmethod
    def setUpClass(cls):
        pygame.display.init(); pygame.font.init()

    def player(self):
        p = test_states.player("mesen"); p.opt_buf = {}; p.opt_update = None
        p.opts = Options("Fake Core", "Star System", ra=support.TMP, folder=tempfile.mkdtemp(dir=support.TMP))
        return p

    def ask(self, p, key):
        keep = []; v = engine.Variable(cstr(keep, key), None)
        ok = p.env(15, C.cast(C.pointer(v), C.c_void_p))
        return v.value.decode() if ok else None

    def test_it_asks_for_version_two(self):
        p = self.player(); n = C.c_uint(0)
        self.assertTrue(p.env(52, C.cast(C.pointer(n), C.c_void_p))); self.assertEqual(n.value, 2)

    def v2(self, keep):
        cats = (engine.OptCategory * 2)(engine.OptCategory(cstr(keep, "video"), cstr(keep, "Video"), cstr(keep, "Picture")))
        defs = (engine.OptDefV2 * 3)()
        defs[0] = engine.OptDefV2(cstr(keep, "fake_palette"), cstr(keep, "Video > Palette"), cstr(keep, "Palette"),
                                  cstr(keep, "Colours"), None, cstr(keep, "video"),
                                  values(keep, [("default", "Default"), ("warm", "Warm")]), cstr(keep, "warm"))
        defs[1] = engine.OptDefV2(cstr(keep, "fake_turbo"), cstr(keep, "Turbo"), None, None, None, None,
                                  values(keep, [("disabled", None), ("enabled", None)]), None)
        s = engine.OptionsV2(cats, defs); keep += [cats, defs, s]
        return s

    def test_version_two_with_groups(self):
        p = self.player(); keep = []; s = self.v2(keep)
        self.assertTrue(p.env(67, C.cast(C.pointer(s), C.c_void_p)))
        pal = p.opts.defs["fake_palette"]
        self.assertEqual((pal.desc, pal.info, pal.category, pal.default), ("Palette", "Colours", "video", "warm"))
        self.assertEqual(p.opts.defs["fake_turbo"].values, [("disabled", "disabled"), ("enabled", "enabled")])
        self.assertEqual(p.opts.defs["fake_turbo"].default, "disabled")
        self.assertEqual([t for _, t, _ in p.opts.groups()], ["General", "Video"])
        self.assertEqual(self.ask(p, "fake_palette"), "warm")

    def test_version_two_in_the_players_language(self):
        p = self.player(); keep = []; s = self.v2(keep)
        intl = engine.OptionsIntl(C.cast(C.pointer(s), C.c_void_p), None)
        self.assertTrue(p.env(68, C.cast(C.pointer(intl), C.c_void_p)))
        self.assertIn("fake_palette", p.opts.defs)

    def test_version_one(self):
        p = self.player(); keep = []
        defs = (engine.OptDefV1 * 2)()
        defs[0] = engine.OptDefV1(cstr(keep, "fake_region"), cstr(keep, "Region"), cstr(keep, "Which console"),
                                  values(keep, [("auto", "Auto"), ("pal", "PAL")]), None)
        self.assertTrue(p.env(53, C.cast(defs, C.c_void_p)))
        self.assertEqual((p.opts.defs["fake_region"].default, self.ask(p, "fake_region")), ("auto", "auto"))

    def test_the_old_form(self):
        p = self.player(); keep = []
        arr = (engine.Variable * 2)(engine.Variable(cstr(keep, "fake_speed"), cstr(keep, "Speed; normal|fast")))
        self.assertTrue(p.env(16, C.cast(arr, C.c_void_p)))
        self.assertEqual(self.ask(p, "fake_speed"), "normal")

    def test_the_players_choice_reaches_the_core(self):
        p = self.player(); keep = []; s = self.v2(keep); p.env(67, C.cast(C.pointer(s), C.c_void_p))
        flag = C.c_bool(True); p.env(17, C.cast(C.pointer(flag), C.c_void_p)); self.assertFalse(flag.value)
        p.opts.choose("fake_palette", "default")
        p.env(17, C.cast(C.pointer(flag), C.c_void_p)); self.assertTrue(flag.value)
        self.assertEqual(self.ask(p, "fake_palette"), "default")

    def test_shown_hidden_and_set_by_the_core(self):
        p = self.player(); keep = []; s = self.v2(keep); p.env(67, C.cast(C.pointer(s), C.c_void_p))
        d = engine.OptDisplay(cstr(keep, "fake_turbo"), False)
        self.assertTrue(p.env(55, C.cast(C.pointer(d), C.c_void_p)))
        self.assertEqual([o.key for o in p.opts.visible()], ["fake_palette"])
        calls = []
        cb = engine.OPT_UPDATE_T(lambda: calls.append(1) or True)
        holder = C.c_void_p(C.cast(cb, C.c_void_p).value)
        self.assertTrue(p.env(69, C.cast(C.pointer(holder), C.c_void_p)))
        p.opt_update(); self.assertEqual(calls, [1])
        v = engine.Variable(cstr(keep, "fake_palette"), cstr(keep, "default"))
        self.assertTrue(p.env(70, C.cast(C.pointer(v), C.c_void_p)))
        self.assertEqual(self.ask(p, "fake_palette"), "default")


if __name__ == "__main__":
    unittest.main()
