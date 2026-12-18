"""Windows' graphics chip for Insert Coin (insertcoin/gpu.py): one chip, nothing changes; two, Windows is asked once
for its high-performance one for the installer's own Python; the player's own choice in Windows always stays."""
import support as S
import os, sys, unittest
from insertcoin import gpu

TWO = ["Iris Example Graphics", "GeForce Example Laptop GPU"]


@unittest.skipUnless(sys.platform == "win32", "Windows' graphics settings")
class Choosing(unittest.TestCase):
    def setUp(self):
        import winreg
        self.w = winreg
        S.reset()
        if os.path.exists(gpu.ASKED): os.remove(gpu.ASKED)
        app = f"{S.TMP}/Programs/Insert Coin/python"
        self.python, self.pythonw = os.path.normpath(f"{app}/python.exe"), os.path.normpath(f"{app}/pythonw.exe")

    def value(self, exe):
        try:
            with self.w.OpenKey(self.w.HKEY_CURRENT_USER, gpu.KEY) as k: return self.w.QueryValueEx(k, exe)[0]
        except OSError: return None

    def set_value(self, exe, data):
        with self.w.CreateKey(self.w.HKEY_CURRENT_USER, gpu.KEY) as k: self.w.SetValueEx(k, exe, 0, self.w.REG_SZ, data)

    def test_one_chip_changes_nothing(self):
        said = gpu.choose(["Iris Example Graphics"], [self.python])
        self.assertIn("one chip", said); self.assertIsNone(self.value(self.python))

    def test_two_chips_ask_for_the_strong_one_once(self):
        said = gpu.choose(TWO, [self.python, self.pythonw])
        self.assertIn("GeForce Example", said); self.assertIn("high-performance", said)
        self.assertEqual(self.value(self.python), "GpuPreference=2;"); self.assertEqual(self.value(self.pythonw), "GpuPreference=2;")
        self.assertIn("made before", gpu.choose(TWO, [self.python, self.pythonw]))

    def test_the_players_choice_stays(self):
        self.set_value(self.python, "GpuPreference=1;")                 # power saving, chosen in Windows' Settings
        said = gpu.choose(TWO, [self.python])
        self.assertEqual(self.value(self.python), "GpuPreference=1;"); self.assertIn("power saving", said)

    def test_removed_in_windows_isnt_put_back(self):
        gpu.choose(TWO, [self.python])
        with self.w.OpenKey(self.w.HKEY_CURRENT_USER, gpu.KEY, 0, self.w.KEY_SET_VALUE) as k: self.w.DeleteValue(k, self.python)
        gpu.choose(TWO, [self.python])
        self.assertIsNone(self.value(self.python))

    def test_a_shared_python_is_left_alone(self):
        said = gpu.choose(TWO, [])
        self.assertIn(gpu.WHERE, said); self.assertIsNone(self.value(self.python))

    def test_only_the_installers_python(self):
        from unittest import mock
        with mock.patch("insertcoin.desktop.installed_copy", return_value=False):
            self.assertEqual(gpu.own_pythons(), [])

    def test_the_chips_are_read(self):
        found = gpu.chips()                                             # (a CI machine may list none: no hardware chip)
        self.assertIsInstance(found, list); self.assertTrue(all(isinstance(n, str) and n for n in found))


class OnLinux(unittest.TestCase):
    def test_nothing_on_linux(self):
        from unittest import mock
        with mock.patch.object(gpu, "WINDOWS", False):
            self.assertIsNone(gpu.choose(TWO, ["/usr/bin/python3"])); self.assertEqual(gpu.chips(), [])


if __name__ == "__main__":
    unittest.main()
