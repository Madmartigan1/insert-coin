"""Games on several discs in the built-in player: the core's disc control (libretro env 13 / 57 / 58) and the pause
menu's Disc row, which opens the tray, puts another disc in and closes it."""
import ctypes as C, unittest
import support  # noqa: F401  (sets up a throwaway HOME before anything else is imported)
import pygame
import engine
import test_states                                     # its fake core player (imported as a module: its tests run once)


class FakeTray:
    """A core's disc control: a tray, two or more discs, and a record of what the frontend did."""
    def __init__(self, discs=2, refuse=None):
        self.discs, self.index, self.open, self.calls, self.refuse = discs, 0, False, [], refuse
        D = engine._DC
        self.funcs = dict(
            set_eject_state=D["set_eject_state"](self.eject), get_eject_state=D["get_eject_state"](lambda: self.open),
            get_image_index=D["get_image_index"](lambda: self.index), set_image_index=D["set_image_index"](self.put),
            get_num_images=D["get_num_images"](lambda: self.discs),
            replace_image_index=D["replace_image_index"](lambda i, info: False),
            add_image_index=D["add_image_index"](lambda: False))

    def eject(self, on):
        self.calls.append("open" if on else "close"); self.open = on; return True

    def put(self, i):
        self.calls.append(f"disc {i}")
        if not self.open or i == self.refuse: return False                 # a real tray: only while it's open
        self.index = i; return True

    def hand_to(self, p, ext=False):
        """The core telling the player about its disc control, as it does while loading the game."""
        kind = engine.DiskControlExt if ext else engine.DiskControl
        s = kind(**self.funcs)
        version = C.c_uint(0)
        p.env(57, C.cast(C.pointer(version), C.c_void_p))
        ok = p.env(58 if ext else 13, C.cast(C.pointer(s), C.c_void_p))
        return ok, version.value


def disc_player(tray=None, ext=True):
    p = test_states.player("pcsx_rearmed"); p.disk = None; p.disc_pick = 0
    if tray: tray.hand_to(p, ext)
    return p


class DiscSwap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init(); pygame.font.init()

    def test_the_core_hands_over_its_disc_control(self):
        for ext in (False, True):
            tray = FakeTray(); p = disc_player()
            ok, version = tray.hand_to(p, ext)
            self.assertTrue(ok); self.assertEqual(version, 1)
            self.assertEqual((p.discs(), p.disc_index()), (2, 0))

    def test_the_disc_row_is_only_there_for_several_discs(self):
        self.assertNotIn("Disc", disc_player().MENU)                       # no disc control at all
        self.assertNotIn("Disc", disc_player(FakeTray(discs=1)).MENU)      # one disc
        menu = disc_player(FakeTray()).MENU
        self.assertEqual(menu[-2:], ("Disc", "Quit game"))

    def test_putting_in_disc_two(self):
        tray = FakeTray(); p = disc_player(tray)
        p.set_pause(True); p.menu_sel = p.MENU.index("Disc")
        p.menu_key("right")
        self.assertEqual((tray.index, p.disc_pick), (0, 1))                # picking alone changes nothing yet
        p.menu_key("ok")
        self.assertEqual(tray.calls, ["open", "disc 1", "close"])           # the lid, the disc, the lid
        self.assertEqual((tray.index, tray.open, p.paused), (1, False, False))
        self.assertEqual(p.osd[0], "Disc 2 is in")

    def test_the_row_starts_at_the_disc_that_is_in(self):
        tray = FakeTray(discs=3); p = disc_player(tray); tray.index = 2
        p.set_pause(True)
        self.assertEqual(p.disc_pick, 2)
        p.menu_sel = p.MENU.index("Disc"); p.menu_key("right")
        self.assertEqual(p.disc_pick, 0)                                    # wraps round
        p.menu_key("left"); p.menu_key("ok")
        self.assertEqual(tray.calls, [])                                    # the disc in already: nothing done
        self.assertTrue(p.paused)

    def test_a_disc_the_core_refuses(self):
        tray = FakeTray(refuse=1); p = disc_player(tray)
        p.set_pause(True); p.menu_sel = p.MENU.index("Disc"); p.menu_key("right"); p.menu_key("ok")
        self.assertEqual((tray.index, tray.open, p.paused), (0, False, True))   # tray closed again, still paused
        self.assertIn("couldn't be put in", p.osd[0])

    def test_the_menu_shows_the_disc(self):
        tray = FakeTray(); p = disc_player(tray)
        p.set_pause(True); p.menu_sel = p.MENU.index("Disc")
        shown = []
        real = p.font
        def font(n):
            f = real(n)
            class Spy:
                def render(self, text, *a): shown.append(text); return f.render(text, *a)
            return Spy()
        p.font = font
        p.draw_menu(); self.assertIn("‹  Disc 1 of 2  ›", shown)
        p.menu_key("right"); shown.clear(); p.draw_menu()
        self.assertIn("‹  Put in disc 2  ›", shown)


if __name__ == "__main__":
    unittest.main()
