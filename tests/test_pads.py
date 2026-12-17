"""The Controllers screen and what it reads about each pad from Linux (a fake /sys tree here)."""
import support as S  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import os, shutil, sys, time, unittest
from unittest import mock
from insertcoin import padinfo, players


def fake_pad(root, event, uniq="aa:bb:cc:dd:ee:01", bus="0005", battery=None, status="Discharging", lights=(), scope=None):
    d = os.path.join(root, event, "device")
    os.makedirs(os.path.join(d, "id"))
    with open(os.path.join(d, "uniq"), "w") as f: f.write(uniq + "\n")
    with open(os.path.join(d, "id", "bustype"), "w") as f: f.write(bus + "\n")
    if battery is not None:
        ps = os.path.join(d, "device", "power_supply", f"sony_controller_battery_{uniq}"); os.makedirs(ps)
        for name, v in (("capacity", battery), ("status", status)) + ((("scope", scope),) if scope else ()):
            with open(os.path.join(ps, name), "w") as f: f.write(f"{v}\n")
    for n in range(1, 5):
        led = os.path.join(d, "device", "leds", f"0005:054C:0268.0005::sony{n}"); os.makedirs(led)
        with open(os.path.join(led, "brightness"), "w") as f: f.write("1\n" if n in lights else "0\n")


@unittest.skipUnless(sys.platform.startswith("linux"), "reads controllers from Linux's /sys")
class WhatLinuxKnows(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(S.TMP, "sys-input"); shutil.rmtree(self.root, ignore_errors=True)

    def test_wireless_pad(self):
        fake_pad(self.root, "event16", uniq="10:23:AA:00:00:01", battery=75, lights=(2,))
        self.assertEqual(padinfo.info("/dev/input/event16", self.root),
                         {"id": "10:23:aa:00:00:01", "link": "wireless", "battery": 75, "charging": False, "light": 2})

    def test_wired_and_charging(self):
        fake_pad(self.root, "event3", bus="0003", battery=50, status="Charging", lights=(1,))
        d = padinfo.info("/dev/input/event3", self.root)
        self.assertEqual((d["link"], d["battery"], d["charging"]), ("wired", 50, True))

    def test_not_a_player_number(self):
        fake_pad(self.root, "event4", lights=(1, 2, 3, 4))                    # all lit: blinking/searching, no number
        self.assertIsNone(padinfo.info("/dev/input/event4", self.root)["light"])

    def test_a_ps3_pad_on_its_cable_says_charging_only(self):
        fake_pad(self.root, "event4", bus="0003", battery=100, status="Charging")   # hid-sony: always 100 on USB
        d = padinfo.info("/dev/input/event4", self.root)
        self.assertEqual((d["battery"], d["charging"]), (None, True))
        fake_pad(self.root, "event5", uniq="aa:bb:cc:dd:ee:05", bus="0003", battery=100, status="Full")
        self.assertEqual(padinfo.info("/dev/input/event5", self.root)["battery"], 100)

    def test_a_system_battery_is_not_the_pad(self):
        fake_pad(self.root, "event5", battery=40, scope="System")
        self.assertIsNone(padinfo.info("/dev/input/event5", self.root)["battery"])

    def test_nothing_known(self):
        empty = {"id": None, "link": None, "battery": None, "charging": False, "light": None}
        self.assertEqual(padinfo.info(None, self.root), empty)
        self.assertEqual(padinfo.info("/dev/input/event99", self.root), empty)


class PlayerOrder(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(S.TMP, "players.json")
        if os.path.exists(self.path): os.remove(self.path)

    def test_remembered_order_wins_over_connection_order(self):
        pads = [("first to wake", "pad-b"), ("second", "pad-a")]
        self.assertEqual(players.arrange(pads, ["pad-a", "pad-b"]), [("second", "pad-a"), ("first to wake", "pad-b")])

    def test_a_lone_pad_is_player_one(self):
        self.assertEqual(players.arrange([("only", "pad-b")], ["pad-a", "pad-b"]), [("only", "pad-b")])

    def test_unknown_and_unnamed_pads_follow(self):
        pads = [("x", None), ("y", "pad-new"), ("z", "pad-a")]
        self.assertEqual([p for p, _ in players.arrange(pads, ["pad-a"])], ["z", "x", "y"])

    def test_new_pads_join_behind(self):
        self.assertEqual(players.remember(["pad-c", "pad-a", None], ["pad-a", "pad-b"]), ["pad-a", "pad-b", "pad-c"])
        same = ["pad-a"]; self.assertIs(players.remember(["pad-a"], same), same)

    def test_forgets_the_last_ranked_absent_pad(self):
        order = [f"old-{n}" for n in range(players.KEEP)]
        out = players.remember(["old-15", "brand-new"], order)
        self.assertEqual(len(out), players.KEEP)
        self.assertIn("brand-new", out); self.assertIn("old-15", out); self.assertNotIn("old-14", out)

    def test_swap(self):
        self.assertEqual(players.moved(["pad-a", "pad-b"], ["pad-a", "pad-b", "pad-gone"], 0, 1),
                         ["pad-b", "pad-a", "pad-gone"])

    def test_saved_and_loaded(self):
        players.save(["pad-b", "pad-a"], self.path)
        self.assertEqual(players.load(self.path), ["pad-b", "pad-a"])
        with open(self.path, "w") as f: f.write("not json")
        self.assertEqual(players.load(self.path), [])


class BuiltInPlayer(unittest.TestCase):
    """The built-in player numbers pads exactly like the Controllers screen."""
    def test_games_use_the_remembered_order(self):
        import engine
        class Pad:
            def __init__(self, iid): self.iid = iid
            def as_joystick(self): return mock.Mock(get_instance_id=lambda: self.iid)
        a, b = (Pad(1), "playstation"), (Pad(2), "playstation")
        ids = {1: "pad-b", 2: "pad-a"}
        with mock.patch("insertcoin.padinfo.of", side_effect=lambda iid: {"id": ids[iid]}), \
             mock.patch("insertcoin.players.load", return_value=["pad-a", "pad-b"]):
            self.assertEqual(engine.Player.in_player_order([a, b]), [b, a])
        with mock.patch("insertcoin.padinfo.of", side_effect=OSError("no /sys")):
            self.assertEqual(engine.Player.in_player_order([a, b]), [a, b])      # anything odd: SDL's order, as before

    def test_open_pads_applies_it(self):
        import engine
        class Pad:
            def __init__(self, i): self.i, self.name = i, f"Pad {i}"
            def as_joystick(self): return mock.Mock(get_instance_id=lambda: self.i)
            def attached(self): return True
        p = engine.Player.__new__(engine.Player); p.probe = False; p.pads = []
        ids = {0: "pad-b", 1: "pad-a"}
        with mock.patch.object(engine.sdlc, "get_count", return_value=2), \
             mock.patch.object(engine.sdlc, "is_controller", return_value=True), \
             mock.patch.object(engine.sdlc, "Controller", side_effect=Pad), \
             mock.patch("pygame.joystick.Joystick", side_effect=lambda i: mock.Mock(get_instance_id=lambda: i, get_guid=lambda: "")), \
             mock.patch("insertcoin.padinfo.of", side_effect=lambda iid: {"id": ids[iid]}), \
             mock.patch("insertcoin.players.load", return_value=["pad-a", "pad-b"]), mock.patch("builtins.print"):
            p.open_pads()
        self.assertEqual([c.name for c, _ in p.pads], ["Pad 1", "Pad 0"])          # Player 1 = the remembered first


class DropOut(unittest.TestCase):
    """During a game players keep their seats: a pad that goes pauses the game and leaves its player idle."""
    class Pad:
        def __init__(self, iid, key): self.iid, self.key, self.name = iid, key, f"Pad {key}"
        def as_joystick(self): return mock.Mock(get_instance_id=lambda: self.iid)
        def attached(self): return True
        def get_button(self, b): return True                          # every button held
        def get_axis(self, a): return 0

    def setUp(self):
        import engine
        self.engine = engine
        p = engine.Player.__new__(engine.Player)
        p.probe = False; p.shot = None; p.frames_left = None; p.audio = None
        p.paused = False; p.mode = "pause"; p.menu_sel = 0; p.style = "playstation"
        p.pads = []; p.lost = []; p.back = []; p.seated = False
        self.p = p; self.keys = {}
        for patch in (mock.patch("insertcoin.padinfo.of", side_effect=lambda iid: {"id": self.keys.get(iid)}),
                      mock.patch("insertcoin.players.load", return_value=[]), mock.patch("builtins.print")):
            patch.start(); self.addCleanup(patch.stop)

    def connect(self, *pads):
        """SDL now has exactly these pads; open_pads sees them."""
        for q in pads: self.keys[q.iid] = q.key
        e = self.engine
        with mock.patch.object(e.sdlc, "get_count", return_value=len(pads)), \
             mock.patch.object(e.sdlc, "is_controller", return_value=True), \
             mock.patch.object(e.sdlc, "Controller", side_effect=lambda i: pads[i]), \
             mock.patch("pygame.joystick.Joystick", side_effect=lambda i: mock.Mock(get_instance_id=lambda: pads[i].iid, get_guid=lambda: "")):
            self.p.open_pads()

    def seats(self): return [q[0].key if q else None for q in self.p.pads]

    def start(self, *pads):
        self.connect(*pads); self.p.seated = True

    def test_player_one_leaving_does_not_move_player_two(self):
        a, b = self.Pad(1, "pad-a"), self.Pad(2, "pad-b")
        self.start(a, b)
        self.connect(b)                                               # Player 1's pad switched off
        self.assertEqual(self.seats(), [None, "pad-b"])               # Player 2 stays Player 2
        self.assertTrue(self.p.paused); self.assertEqual((self.p.mode, self.p.lost), ("lost", [0]))
        self.p.stick_dpad = False
        bits = [self.p.pad_bits(*q) if q else 0 for q in self.p.pads]   # what poll() builds
        self.assertEqual(bits[0], 0); self.assertNotEqual(bits[1], 0)   # an idle Player 1, Player 2 still playing

    def test_the_same_pad_gets_its_seat_back(self):
        a, b = self.Pad(1, "pad-a"), self.Pad(2, "pad-b")
        self.start(a, b); self.connect(b)
        a2 = self.Pad(5, "pad-a")                                     # reconnected: a new SDL id, the same address
        self.connect(b, a2)
        self.assertEqual(self.seats(), ["pad-a", "pad-b"])
        self.assertEqual((self.p.lost, self.p.back, self.p.mode), ([], [0], "lost"))   # "Player 1's controller is back"
        self.p.menu_key("ok")
        self.assertFalse(self.p.paused); self.assertEqual(self.p.back, [])

    def test_each_pad_finds_its_own_seat(self):
        a, b, c = self.Pad(1, "pad-a"), self.Pad(2, "pad-b"), self.Pad(3, "pad-c")
        self.start(a, b, c); self.connect(c)                          # Players 1 and 2 gone
        self.assertEqual(self.p.lost, [0, 1])
        self.connect(c, self.Pad(7, "pad-b"))                        # Player 2's pad comes back first
        self.assertEqual(self.seats(), [None, "pad-b", "pad-c"])
        self.assertEqual((self.p.lost, self.p.back), ([0], [1]))

    def test_carry_on_without_it(self):
        a, b = self.Pad(1, "pad-a"), self.Pad(2, "pad-b")
        self.start(a, b); self.connect(a)
        self.p.menu_key("ok")
        self.assertFalse(self.p.paused); self.assertEqual(self.p.lost, [])
        self.assertEqual(self.seats(), ["pad-a", None])               # Player 2 stays idle
        c = self.Pad(9, "pad-c"); self.connect(a, c)                 # another pad takes the empty seat
        self.assertEqual(self.seats(), ["pad-a", "pad-c"])

    def test_a_new_pad_joins_at_the_end(self):
        a = self.Pad(1, "pad-a"); self.start(a)
        b = self.Pad(2, "pad-b"); self.connect(b, a)                  # SDL lists it first; seats don't move
        self.assertEqual(self.seats(), ["pad-a", "pad-b"])
        self.assertFalse(self.p.paused)

    def test_before_the_game_numbers_are_compact(self):
        b = self.Pad(2, "pad-b"); self.connect(b)
        self.assertEqual(self.seats(), ["pad-b"])                     # a lone pad is Player 1

    def test_test_runs_never_pause(self):
        self.p.probe = False; self.p.frames_left = 100               # --frames: not interactive
        a, b = self.Pad(1, "pad-a"), self.Pad(2, "pad-b")
        self.start(a, b); self.connect(b)
        self.assertFalse(self.p.paused); self.assertEqual(self.seats(), [None, "pad-b"])

    def test_the_lost_screen_draws(self):
        import pygame
        a, b = self.Pad(1, "pad-a"), self.Pad(2, "pad-b")
        self.start(a, b); self.connect(a)
        self.p.screen = pygame.Surface((self.engine.W, self.engine.H))
        pygame.font.init(); self.p.font = lambda n: pygame.font.Font(None, n)
        self.p.draw_menu()
        self.connect(a, b); self.p.draw_menu()                         # "... is back"


class Screen(unittest.TestCase):
    def setUp(self):
        S.sample_library()
        import insert_coin as ic
        self.app = ic.App(shot=f"{S.TMP}/shots")
        self.app.style = "xbox"
        fake = mock.patch("insertcoin.padscreen.player_order", return_value=[])   # never the machine's own pads
        fake.start(); self.addCleanup(fake.stop)

    def open(self):
        app = self.app
        app.screen_mode = "quit"; app.quit_sel = app.POWER_MENU.index("Controllers"); app.press("a")
        self.assertEqual(app.screen_mode, "pads")

    def test_menu_row_opens_it_and_b_comes_back(self):
        self.assertNotIn("Set up controller", self.app.POWER_MENU)
        self.open(); self.app.draw()
        self.app.press("b")
        self.assertEqual(self.app.screen_mode, "quit")
        self.assertEqual(self.app.POWER_MENU[self.app.quit_sel], "Controllers")

    def test_set_up_stays_on_the_screen_when_nothing_needs_it(self):
        self.open()                                    # the real pads on the machine running the tests don't count
        self.app.raw = {}; self.app.pads = {}; self.app.press("down"); self.app.press("a")   # Pair, then Set up
        self.assertEqual(self.app.screen_mode, "pads")
        self.assertIn("Connect a controller first", self.app.toast[0])
        self.app.pads = {0: object()}; self.app.press("a")
        self.assertEqual(self.app.screen_mode, "pads")
        self.assertIn("recognised automatically", self.app.toast[0])

    def test_rows_follow_the_built_in_players_order(self):
        with mock.patch("insertcoin.padscreen.player_order", return_value=[(7, "Pad One"), (3, "Pad Two")]), \
             mock.patch("insertcoin.padinfo.of", return_value={"id": None, "link": "wireless", "battery": 25, "charging": False, "light": 1}):
            self.open()
            self.assertEqual(self.app.pad_rows(), [(1, 7, "Pad One"), (2, 3, "Pad Two")])
            self.app.draw()

    def test_change_player_number_swaps_and_is_remembered(self):
        info = {7: "pad-b", 3: "pad-a"}
        with mock.patch("insertcoin.padscreen.player_order", return_value=[(7, "Pad One"), (3, "Pad Two")]), \
             mock.patch("insertcoin.padinfo.of", side_effect=lambda iid: {"id": info[iid], "link": None, "battery": None,
                                                                          "charging": False, "light": None}), \
             mock.patch.object(players, "FILE", os.path.join(S.TMP, "players-screen.json")):
            players.save([])
            self.open()
            self.assertEqual([r[:2] for r in self.app.pad_rows()], [(1, 7), (2, 3)])
            self.app.press("right")                                     # row 1 (Player 1) -> Player 2
            self.assertEqual(players.load(), ["pad-a", "pad-b"])
            self.assertEqual([r[:2] for r in self.app.pad_rows()], [(1, 3), (2, 7)])
            self.assertIn("Pad One is Player 2", self.app.toast[0])
            self.app.press("down"); self.app.press("down"); self.assertEqual(self.app.pads_sel, 2)   # onto the actions
            self.app.press("down"); self.app.press("down"); self.assertEqual(self.app.pads_sel, 3)   # stops at the last
            self.app.draw()

    def test_one_pad_has_nothing_to_swap(self):
        with mock.patch("insertcoin.padscreen.player_order", return_value=[(7, "Pad One")]), \
             mock.patch("insertcoin.padinfo.of", return_value={"id": "pad-a", "link": None, "battery": None,
                                                               "charging": False, "light": None}), \
             mock.patch.object(players, "save") as save:
            self.open(); self.app.press("a")
            save.assert_not_called(); self.assertIn("Only one controller", self.app.toast[0])

    def test_a_press_lights_its_row_only_here(self):
        self.app.pad_flash = {}
        self.app.pad_pressed(7); self.assertEqual(self.app.pad_flash, {})           # not on another screen
        self.open(); self.app.pad_pressed(7)
        self.assertGreater(self.app.pad_flash[7], time.time())


if __name__ == "__main__":
    unittest.main()


class LetGoDuringAGame(unittest.TestCase):
    """Windows: while a game runs, Insert Coin lets go of the controllers and takes them back afterwards. Watching
    them from the waiting process cost a Windows window object per press in the game's window, never given back:
    a few minutes of play used up the 10,000 Windows allows and Insert Coin couldn't open its window again."""
    class Menu:                                              # just the controller part of the app
        cur_pad = None; style = "keyboard"
        def __init__(self): self.pads = {0: "pad"}; self.raw = {1: "stick"}; self.opened = 0
        def open_pads(self): self.opened += 1

    def setUp(self):
        import pygame
        from pygame._sdl2 import controller as sdlc
        from insertcoin import pads
        self.pygame, self.sdlc, self.pads = pygame, sdlc, pads
        pygame.display.init(); pygame.joystick.init(); sdlc.init()
        for name in ("release_pads", "rescan_pads"): setattr(self.Menu, name, getattr(pads.Pads, name))

    def test_windows_lets_go_and_takes_them_back(self):
        m = self.Menu()
        with mock.patch.object(self.pads.procs, "WINDOWS", True):
            m.release_pads()
            self.assertEqual((m.pads, m.raw), ({}, {}))
            self.assertFalse(self.sdlc.get_init()); self.assertFalse(self.pygame.joystick.get_init())
            m.rescan_pads()                                  # after the game
        self.assertTrue(self.sdlc.get_init()); self.assertTrue(self.pygame.joystick.get_init())
        self.assertEqual(m.opened, 1)

    def test_linux_keeps_them(self):
        m = self.Menu()
        with mock.patch.object(self.pads.procs, "WINDOWS", False): m.release_pads()
        self.assertEqual(m.pads, {0: "pad"}); self.assertTrue(self.sdlc.get_init())

    def test_a_launch_lets_go(self):
        import inspect
        from insertcoin import launch
        src = inspect.getsource(launch.Launcher.launch)
        self.assertIn("pygame.display.quit(); self.release_pads()", src)
