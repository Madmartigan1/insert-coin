"""Idle wireless controllers are switched off (insertcoin/idlepads.py): in the menus, and in a paused game only."""
import support as S  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import io, json, os, unittest
from unittest import mock
import paths
from insertcoin import idlepads
from insertcoin.idlepads import IdleWatch

WIRELESS = {"id": "aa:bb:cc:dd:ee:01", "link": "wireless"}
WIRED = {"id": "aa:bb:cc:dd:ee:02", "link": "wired"}
NO_ADDRESS = {"id": None, "link": "wireless"}


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


class Watch(unittest.TestCase):
    def setUp(self):
        self.clock = Clock(); self.off = []; self.pads = {1: WIRELESS, 2: WIRED, 3: NO_ADDRESS}
        self.w = IdleWatch(10, about=lambda iid: self.pads[iid], off=lambda a: self.off.append(a) or True, now=self.clock)

    def later(self, minutes, iids=(1,)):
        self.clock.t += minutes * 60
        return self.w.check(list(iids), {1: "Pad One"})

    def test_switched_off_after_the_time(self):
        self.later(0)
        self.assertEqual(self.later(9.9), [])
        self.assertEqual(self.later(0.2), ["Pad One"])
        self.assertEqual(self.off, ["aa:bb:cc:dd:ee:01"])
        self.later(20)
        self.assertEqual(len(self.off), 1)                                    # asked once, not again and again

    def test_using_it_keeps_it_on(self):
        self.later(0)
        for _ in range(5):
            self.clock.t += 8 * 60; self.w.used(1)
            self.assertEqual(self.later(0), [])
        self.assertEqual(self.off, [])

    def test_only_wireless_pads_with_an_address(self):
        self.later(0, (1, 2, 3)); self.later(11, (1, 2, 3))
        self.assertEqual(self.off, ["aa:bb:cc:dd:ee:01"])

    def test_off_means_never(self):
        w = IdleWatch(0, about=lambda iid: WIRELESS, off=lambda a: self.off.append(a), now=self.clock)
        self.clock.t += 10_000; w.check([1]); self.clock.t += 10_000; w.check([1])
        self.assertEqual(self.off, [])

    def test_a_pad_that_comes_back_counts_from_then(self):
        self.later(0); self.later(11)                                         # switched off
        self.later(0.1, ())                                                   # gone
        self.assertEqual(self.later(5), [])                                   # back (PS pressed): counts from now
        self.assertEqual(self.later(9), [])
        self.assertEqual(self.later(1.5), ["Pad One"])

    def test_restart(self):
        self.later(0); self.clock.t += 9 * 60; self.w.restart()
        self.assertEqual(self.later(2), [])

    def test_drift_is_not_use(self):
        self.assertFalse(idlepads.moved(3000)); self.assertTrue(idlepads.moved(-30000))
        self.assertFalse(idlepads.moved(0.2, 1.0)); self.assertTrue(idlepads.moved(0.9, 1.0))

    def test_the_setting(self):
        self.assertEqual(idlepads.minutes({}), 10)
        self.assertEqual(idlepads.minutes({"controller_timeout": 0}), 0)
        self.assertEqual(idlepads.minutes({"controller_timeout": 25}), 25)
        for bad in ("x", -1, 9999, None): self.assertEqual(idlepads.minutes({"controller_timeout": bad}), 10)


class Command(unittest.TestCase):
    def setUp(self):
        self.path = f"{paths.CONFDIR}/settings.json"
        os.makedirs(paths.CONFDIR, exist_ok=True)
        with open(self.path, "w") as f: json.dump({"sound": False}, f)

    def run_it(self, word, running=False):
        out = io.StringIO()
        code = idlepads.command(word, out=lambda t: print(t, file=out), running=lambda: running)
        with open(self.path) as f: return code, out.getvalue(), json.load(f)

    def test_show(self):
        code, said, _ = self.run_it(None)
        self.assertEqual(code, 0); self.assertIn("after 10 minutes", said)

    def test_set_and_off(self):
        code, said, s = self.run_it("25")
        self.assertEqual((code, s), (0, {"sound": False, "controller_timeout": 25}))   # the other settings stay
        self.assertIn("after 25 minutes", self.run_it(None)[1])
        code, said, s = self.run_it("off")
        self.assertEqual((code, s["controller_timeout"]), (0, 0)); self.assertIn("never", said)

    def test_bad_values(self):
        for w in ("soon", "-5", "9999"):
            code, _, s = self.run_it(w)
            self.assertEqual(code, 2); self.assertNotIn("controller_timeout", s)

    def test_not_while_insert_coin_is_open(self):
        code, said, s = self.run_it("5", running=True)
        self.assertEqual(code, 1); self.assertIn("Close Insert Coin first", said); self.assertNotIn("controller_timeout", s)

    def test_on_the_command_line(self):
        from insertcoin.app import check_options
        with mock.patch("insertcoin.procs.WINDOWS", False):                         # Linux: Windows says it's Linux only (test_options)
            self.assertIsNone(check_options(["--controller-timeout"]))
            self.assertIsNone(check_options(["--controller-timeout", "15"]))
            self.assertIsNone(check_options(["--controller-timeout", "off"]))


class InAGame(unittest.TestCase):
    """The built-in player: never while the game is being played; while it's paused, as in the menus."""
    class Pad:
        name = "Pad One"
        def as_joystick(self): return mock.Mock(get_instance_id=lambda: 7)

    def setUp(self):
        import engine
        p = engine.Player.__new__(engine.Player)
        p.probe = False; p.shot = None; p.frames_left = None; p.audio = None
        p.paused = False; p.mode = "pause"; p.menu_sel = 0
        p.pads = [(self.Pad(), "playstation")]
        self.clock = Clock(); self.off = []
        p._idle = IdleWatch(10, about=lambda iid: WIRELESS, off=lambda a: self.off.append(a) or True, now=self.clock)
        p.discs = lambda: 1
        self.p = p
        patch = mock.patch("builtins.print"); patch.start(); self.addCleanup(patch.stop)

    def test_paused_and_left_alone(self):
        self.p.watch_idle_pads(); self.clock.t += 30 * 60                     # 30 minutes of play
        self.p.set_pause(True)                                                # the clock starts at the pause
        self.p.watch_idle_pads(); self.assertEqual(self.off, [])
        self.clock.t += 11 * 60; self.p.watch_idle_pads()
        self.assertEqual(self.off, ["aa:bb:cc:dd:ee:01"])

    def test_a_real_session_reads_the_setting(self):
        import engine
        p = engine.Player.__new__(engine.Player)
        p.probe = False; p.shot = None; p.frames_left = None
        with mock.patch("insertcoin.settings.load_settings", return_value={"controller_timeout": 3}):
            self.assertEqual(p.idle.limit, 180)
        q = engine.Player.__new__(engine.Player)
        q.probe = True; q.shot = None; q.frames_left = None                   # a test start: never
        self.assertEqual(q.idle.limit, 0)


class InTheMenus(unittest.TestCase):
    def test_a_button_or_a_push_counts_as_use(self):
        import insert_coin as ic, pygame
        with mock.patch("shutil.which", return_value=None): app = ic.App(windowed=True)
        used = []; app.idle.used = used.append
        app.handle(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, instance_id=4, button=pygame.CONTROLLER_BUTTON_A))
        app.handle(pygame.event.Event(pygame.CONTROLLERAXISMOTION, instance_id=5, axis=0, value=30000))
        app.handle(pygame.event.Event(pygame.CONTROLLERAXISMOTION, instance_id=6, axis=0, value=2000))   # drift
        self.assertEqual(used, [4, 5])

    def test_after_a_game_the_clocks_start_again(self):
        import insert_coin as ic
        with mock.patch("shutil.which", return_value=None): app = ic.App(windowed=True)
        self.assertEqual(app.idle.limit, 600)
        app.idle.used(9); app.rescan_pads()
        self.assertEqual(app.idle.last, {})


if __name__ == "__main__":
    unittest.main()
