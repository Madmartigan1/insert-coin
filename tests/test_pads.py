"""The Controllers screen and what it reads about each pad from Linux (a fake /sys tree here)."""
import support as S  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import os, shutil, time, unittest
from unittest import mock
from insertcoin import padinfo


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

    def test_a_system_battery_is_not_the_pad(self):
        fake_pad(self.root, "event5", battery=40, scope="System")
        self.assertIsNone(padinfo.info("/dev/input/event5", self.root)["battery"])

    def test_nothing_known(self):
        empty = {"id": None, "link": None, "battery": None, "charging": False, "light": None}
        self.assertEqual(padinfo.info(None, self.root), empty)
        self.assertEqual(padinfo.info("/dev/input/event99", self.root), empty)


class Screen(unittest.TestCase):
    def setUp(self):
        S.sample_library()
        import insert_coin as ic
        self.app = ic.App(shot=f"{S.TMP}/shots")
        self.app.style = "xbox"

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
        self.app.raw = {}; self.app.pads = {}; self.app.press("a")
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

    def test_a_press_lights_its_row_only_here(self):
        self.app.pad_flash = {}
        self.app.pad_pressed(7); self.assertEqual(self.app.pad_flash, {})           # not on another screen
        self.open(); self.app.pad_pressed(7)
        self.assertGreater(self.app.pad_flash[7], time.time())


if __name__ == "__main__":
    unittest.main()
