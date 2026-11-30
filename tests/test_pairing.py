"""Pairing a Bluetooth controller from the pad: the bluetoothctl conversation (with a fake bluetoothctl, so the
machine's real Bluetooth is never touched) and the pages of the pairing screen."""
import support as S  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import os, sys, time, unittest
from unittest import mock
from insertcoin import pairing

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_bluetoothctl.py")


def wait_for(cond, secs=5.0):
    end = time.time() + secs
    while time.time() < end:
        if cond(): return True
        time.sleep(0.02)
    return cond()


class Conversation(unittest.TestCase):
    """A real Session driving the fake bluetoothctl through a pipe."""
    def setUp(self):
        self.log = os.path.join(S.TMP, "fake-bt.log")
        if os.path.exists(self.log): os.remove(self.log)
        wrapper = os.path.join(S.TMP, "bluetoothctl")
        with open(wrapper, "w") as f: f.write(f"#!/bin/sh\nexec '{sys.executable}' '{FAKE}' \"$@\"\n")
        os.chmod(wrapper, 0o755)
        self.env = mock.patch.dict(os.environ, {"INSERT_COIN_BLUETOOTHCTL": wrapper, "FAKE_BT_LOG": self.log})
        self.env.start(); self.addCleanup(self.env.stop)

    def said(self):
        try:
            with open(self.log) as f: return f.read().split("\n")
        except FileNotFoundError: return []

    def session(self, mode=""):
        os.environ["FAKE_BT"] = mode
        s = pairing.Session(); self.addCleanup(s.close)
        return s

    def test_another_pad_is_found_paired_trusted_and_connected(self):
        s = self.session()
        self.assertTrue(wait_for(lambda: s.powered is True))
        self.assertTrue(wait_for(lambda: "10:00:00:00:00:09" in s.known))      # paired before: not offered
        s.search()
        self.assertTrue(wait_for(lambda: len(s.candidates()) == 2))
        self.assertEqual(s.candidates()[0], ("AA:00:00:00:00:01", "Wireless Controller"))   # pads first
        s.pair("AA:00:00:00:00:01")
        self.assertTrue(wait_for(lambda: s.connected))
        self.assertTrue(s.paired and s.trusted)
        said = self.said()
        self.assertEqual(said[0], "default-agent")
        self.assertIn("answer yes", said)                                      # the pad's pairing was confirmed
        for c in ("scan off", "pair AA:00:00:00:00:01", "trust AA:00:00:00:00:01", "connect AA:00:00:00:00:01"):
            self.assertIn(c, said)

    def test_ps3_pad_is_authorized_only_when_asked_for(self):
        s = self.session("ps3")                                                 # not in PS3 mode yet: refused
        self.assertTrue(wait_for(lambda: any("Authorize service" in x for x in s.log)))
        time.sleep(0.2)
        self.assertFalse(s.authorized); self.assertNotIn("answer yes", self.said())
        self.assertIn("> no", s.log)

    def test_a_question_in_the_middle_of_a_line(self):
        s = pairing.Session(run=False); s.ps3()
        sent = []; s.send = sent.append
        s.feed("[agent] Authorize service 00001124-0000-1000-8000-00805f9b34fb (yes/no): [bluetooth]# Device 10:00:00:00:00:09 Old Pad\n")
        self.assertEqual(sent, ["yes"]); self.assertIn("10:00:00:00:00:09", s.known)

    def test_ps3_pad_is_authorized_on_the_ps3_page(self):
        s = pairing.Session(run=False); s.ps3()
        sent = []; s.send = sent.append
        s.feed("\x1b[0;91m[agent]\x1b[0m Authorize service 00001124-0000-1000-8000-00805f9b34fb (yes/no): ")
        self.assertEqual(sent, ["yes"]); self.assertTrue(s.authorized)

    def test_other_services_are_refused_even_on_the_ps3_page(self):
        s = pairing.Session(run=False); s.ps3()
        sent = []; s.send = sent.append
        s.feed("[agent] Authorize service 0000110b-0000-1000-8000-00805f9b34fb (yes/no): ")   # audio, not a pad
        self.assertEqual(sent, ["no"]); self.assertFalse(s.authorized)

    def test_nothing_is_confirmed_unless_pairing_that_pad(self):
        s = pairing.Session(run=False); s.search()
        sent = []; s.send = sent.append
        s.feed("[agent] Confirm passkey 123456 (yes/no): ")
        self.assertEqual(sent, ["no"])

    def test_an_older_bluetoothctl_is_asked_for_an_agent(self):
        with mock.patch.object(pairing, "READY_WAIT", 0.3):
            s = self.session("old")
            self.assertTrue(wait_for(lambda: s.agent is True))
        self.assertEqual(self.said()[:2], ["agent on", "default-agent"])

    def test_bluetooth_off(self):
        s = self.session("off")
        self.assertTrue(wait_for(lambda: s.powered is False))

    def test_a_pin_request_is_refused(self):
        s = pairing.Session(run=False); s.pair("AA:00:00:00:00:01")
        sent = []; s.send = sent.append
        s.feed("[agent] Enter PIN code: ")
        self.assertEqual(s.error, "pin"); self.assertEqual(sent, [""])

    def test_no_bluetoothctl(self):
        with mock.patch.dict(os.environ, {"INSERT_COIN_BLUETOOTHCTL": ""}), mock.patch("shutil.which", return_value=None):
            self.assertEqual(pairing.Session().error, "no-bluez")


class Setting(unittest.TestCase):
    def conf(self, body):
        p = os.path.join(S.TMP, "input.conf")
        with open(p, "w") as f: f.write(body)
        return p

    def test_bonded_only(self):
        self.assertTrue(pairing.bonded_only(self.conf("[General]\n#ClassicBondedOnly=true\n")))     # BlueZ's default
        self.assertFalse(pairing.bonded_only(self.conf("[General]\n#ClassicBondedOnly=true\nClassicBondedOnly=false\n")))
        self.assertTrue(pairing.bonded_only(self.conf("ClassicBondedOnly = true\n")))
        self.assertTrue(pairing.bonded_only(os.path.join(S.TMP, "missing.conf")))

    def test_the_fix_never_restarts_bluetooth(self):
        joined = " ".join(pairing.fix_commands())
        self.assertIn("ClassicBondedOnly=false", joined)
        self.assertNotIn("restart", joined); self.assertNotIn("systemctl", joined)


class Pages(unittest.TestCase):
    """The pairing screen, with a fake Session and fake connected pads."""
    def setUp(self):
        S.sample_library()
        import insert_coin as ic
        self.app = ic.App(shot=f"{S.TMP}/shots"); self.app.style = "xbox"
        self.pads = {}                                                          # what pads_now() returns
        p = mock.patch.object(type(self.app), "pads_now", lambda app: dict(self.pads)); p.start(); self.addCleanup(p.stop)
        self.s = pairing.Session(run=False); self.s.powered = True
        self.s.send = lambda cmd: None; self.s.close = mock.Mock()
        p = mock.patch("insertcoin.pairing.Session", return_value=self.s); p.start(); self.addCleanup(p.stop)
        p = mock.patch("insertcoin.pairing.program", return_value="/usr/bin/bluetoothctl"); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(type(self.app), "remember_players", lambda app: None); p.start(); self.addCleanup(p.stop)

    def open(self, choice):
        app = self.app
        app.screen_mode = "quit"; app.quit_sel = app.POWER_MENU.index("Controllers"); app.press("a")
        with mock.patch("insertcoin.padscreen.player_order", return_value=[]):
            app.press("a")                                                      # Pair a controller (first action)
        self.assertEqual((app.screen_mode, app.pair["page"]), ("pair", "choose"))
        if choice: app.press("down")
        app.press("a"); app.draw()

    def test_ps3_route(self):
        self.open(0)
        self.assertEqual((self.s.mode, self.app.pair["page"]), ("ps3", "ps3_plug"))
        self.s.authorized = time.time(); self.pads = {"usb-1": ("PS3 Controller", "wired", 1)}
        self.app.draw(); self.assertEqual(self.app.pair["page"], "ps3_press")
        self.pads = {"10:00:00:00:00:03": ("PS3 Controller", "wireless", 2)}
        self.app.draw()
        self.assertEqual((self.app.pair["page"], self.app.pair["num"]), ("done", 2))
        self.s.close.assert_called()
        self.app.press("a"); self.assertEqual(self.app.screen_mode, "pads")

    def test_ps3_blocked_by_the_setting(self):
        self.open(0); self.s.authorized = time.time(); self.app.draw()
        self.app.pair["t"] -= 120
        with mock.patch("insertcoin.pairing.bonded_only", return_value=True): self.app.draw()
        self.assertEqual(self.app.pair["page"], "blocked")

    def test_ps3_not_connecting_with_the_setting_off(self):
        self.open(0); self.s.authorized = time.time(); self.app.draw()
        self.app.pair["t"] -= 120
        with mock.patch("insertcoin.pairing.bonded_only", return_value=False): self.app.draw()
        self.assertEqual(self.app.pair["page"], "fail")
        self.app.press("a"); self.assertEqual(self.app.pair["page"], "choose")      # try again

    def test_other_pad_route(self):
        self.open(1)
        self.assertEqual((self.s.mode, self.app.pair["page"]), ("search", "search"))
        self.s.new = ["AA:00:00:00:00:02", "AA:00:00:00:00:01"]
        self.s.found = {"AA:00:00:00:00:02": "Speaker", "AA:00:00:00:00:01": "Wireless Controller"}
        self.app.draw(); self.app.press("a")
        self.assertEqual((self.app.pair["page"], self.s.target), ("pairing", "AA:00:00:00:00:01"))
        self.s.connected = True; self.pads = {"aa:00:00:00:00:01": ("PS4 Controller", "wireless", 1)}
        self.app.draw()
        self.assertEqual((self.app.pair["page"], self.app.pair["name"]), ("done", "PS4 Controller"))

    def test_bluetooth_off_and_back_out(self):
        self.s.powered = False
        self.open(1)
        self.assertEqual(self.app.pair["page"], "off")
        self.app.press("b"); self.assertEqual(self.app.screen_mode, "pads"); self.s.close.assert_called()

    def test_every_page_draws(self):
        self.open(1)
        for page in ("choose", "ps3_plug", "ps3_press", "search", "pairing", "done", "blocked", "nobluez", "off", "fail"):
            self.app.pair.update(page=page, name="Pad", num=1, msg="Something", t=time.time())
            self.app.draw_pair()


if __name__ == "__main__":
    unittest.main()
