"""MUGEN games: Player 1's buttons set in a game's own settings file, and everything else left alone."""
import support as S  # noqa: F401  (must come first: points HOME etc. at a temp dir)
import json, os, types, unittest
from unittest import mock
import paths
from insertcoin import mugenpad

CFG = ("[Config]\r\nLeft = 5\r\n; caf\xe9\r\n[P1 Keys]\r\nJump   = 119\r\nA = 103\r\n\r\n[P1 Joystick]\r\nJump   = 1\r\nCrouch = 2\r\nLeft   = 3\r\n"
       "Right  = 4\r\nA      = 18   ; first\r\nB      = 19\r\nC      = 22\r\nX      = 17\r\nY      = 20\r\nZ      = 21\r\nStart  = 26\r\n\r\n"
       "[P2 Joystick]\r\nJump   = 33\r\nA      = 41\r\n")
JSON = """{
  "Motif": "data/system.def",
  "KeyConfig": [ {"Joystick": -1, "Buttons": ["UP", "DOWN"]} ],
  "JoystickConfig": [
    {
      "Joystick": 0,
      "Buttons": [
        "-3", "-4", "-1", "-2", "0", "1", "3", "2", "4", "5", "7", "-10", "-12", "6"
      ]
    },
    { "Joystick": 1, "Buttons": ["10", "12", "13", "11", "0", "1", "5", "2", "3", "-12", "7", "4", "-10", "6"] }
  ]
}"""
RIGHT = dict(up=11, down=12, left=13, right=14, x=17, y=19, z=20, a=18, b=15, c=16, start=22)   # 5 axes and a D-pad


class Base(unittest.TestCase):
    def setUp(self):
        S.reset(); self.axes = 5
        p = mock.patch.object(mugenpad, "xbox_axes", lambda: self.axes); p.start(); self.addCleanup(p.stop)

    def game(self, name="Comet Fighters", ikemen=False, text=None, program="mugen.exe"):
        d = f"{S.TMP}/games/{name}"; f = f"{d}/save/config.json" if ikemen else f"{d}/data/mugen.cfg"
        os.makedirs(os.path.dirname(f)); self.put(f, text or (JSON if ikemen else CFG))
        return types.SimpleNamespace(folder=d, path=f"{d}/{program}", engine="Ikemen GO" if ikemen else "MUGEN"), f

    def put(self, f, text):
        with open(f, "wb") as out: out.write(text.encode("latin-1"))

    def get(self, f):
        with open(f, "rb") as inp: return inp.read().decode("latin-1")


class Mugen(Base):
    def test_only_player_ones_controller_changes(self):
        g, f = self.game(); self.assertIn("set for", mugenpad.set_up(g))
        text = self.get(f); now, _ = mugenpad.cfg_edit(text)
        self.assertEqual(now, RIGHT); self.assertIn("A      = 18   ; first\r\n", text)
        changed = [(a, b) for a, b in zip(CFG.split("\n"), text.split("\n")) if a != b]
        self.assertEqual(len(changed), 9); self.assertEqual(len(CFG.split("\n")), len(text.split("\n")))
        self.assertEqual(text.split("[P2 Joystick]")[1], CFG.split("[P2 Joystick]")[1])
        self.assertEqual(text.split("[P1 Joystick]")[0], CFG.split("[P1 Joystick]")[0])
        self.assertEqual(self.get(mugenpad.original(g.folder, f)), CFG)              # as it came
        self.assertEqual(os.listdir(os.path.dirname(f)), ["mugen.cfg"])              # nothing else left there

    def test_the_players_own_are_kept(self):
        g, f = self.game(); mugenpad.set_up(g); self.assertIn("already", mugenpad.set_up(g))
        own = self.get(f).replace("X      = 17", "X      = 15"); self.put(f, own)    # saved in the game's options
        self.assertIn("your own", mugenpad.set_up(g)); self.assertEqual(self.get(f), own)

    def test_another_controller(self):
        g, f = self.game(); mugenpad.set_up(g); self.axes = 6                        # numbered differently: set again
        self.assertIn("set for", mugenpad.set_up(g)); self.assertEqual(mugenpad.cfg_edit(self.get(f))[0]["up"], 13)
        self.assertEqual(self.get(mugenpad.original(g.folder, f)), CFG)              # still the first one
        now = self.get(f); self.axes = None                                          # not an Xbox-type one, or none
        self.assertIn("left as they are", mugenpad.set_up(g)); self.assertEqual(self.get(f), now)

    def test_left_alone(self):
        for name, kw in (("No Section", dict(text="[Config]\r\nA = 1\r\n")), ("Half", dict(text="[P1 Joystick]\r\nJump = 1\r\n")),
                         ("Old", dict(program="winmugen.exe"))):
            g, f = self.game(name, **kw); before = self.get(f)
            self.assertIn("left as they are", mugenpad.set_up(g)); self.assertEqual(self.get(f), before)
        os.remove(f); g.path = "mugen.exe"; self.assertIn("no settings file", mugenpad.set_up(g))

    def test_no_copy_no_change(self):
        g, f = self.game(); real = mugenpad.write
        def full(p, data):
            if "mugen-originals" in p: raise OSError("disk full")
            real(p, data)
        with mock.patch.object(mugenpad, "write", full): self.assertIn("disk full", mugenpad.set_up(g))
        self.assertEqual(self.get(f), CFG)

    def test_own_layout_and_off(self):
        g, f = self.game()
        S.write(f"{paths.CONFDIR}/mugen_games.json", {"buttons": False}); mugenpad.set_up(g); self.assertEqual(self.get(f), CFG)
        S.write(f"{paths.CONFDIR}/mugen_games.json", {"buttons": {"Y": "y", "z": "nonsense"}}); mugenpad.set_up(g)
        self.assertEqual(mugenpad.cfg_edit(self.get(f))[0], {**RIGHT, "y": 18})


class IkemenGo(Base):
    def test_only_player_ones_controller_changes(self):
        g, f = self.game(ikemen=True); self.assertIn("set for", mugenpad.set_up(g))
        a, b = json.loads(JSON), json.loads(self.get(f))
        self.assertEqual(b["JoystickConfig"][0]["Buttons"], ["10", "12", "13", "11", "3", "0", "1", "2", "4", "5", "7", "-10", "-12", "6"])
        a["JoystickConfig"][0] = b["JoystickConfig"][0]; self.assertEqual(a, b)
        self.assertEqual(self.get(mugenpad.original(g.folder, f)), JSON); self.assertIn("already", mugenpad.set_up(g))

    def test_left_alone(self):
        for n, text in enumerate(("{oops", "{}", JSON.replace('"Joystick": 0', '"Joystick": 3'))):
            g, f = self.game(f"g{n}", True, text); self.assertIn("left as they are", mugenpad.set_up(g)); self.assertEqual(self.get(f), text)


class ThisComputer(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows' controller list")
    def test_reading_the_controllers(self):
        self.assertIn(type(mugenpad.xbox_axes()), (int, type(None)))


if __name__ == "__main__": unittest.main()
