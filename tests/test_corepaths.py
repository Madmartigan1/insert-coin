"""Paths the built-in player hands to a core. Windows cores get backslashes (paths.native, see test_paths), and a
core that opens files with Windows' old code-page functions (Mesen) gets an ASCII copy of a game whose path has
other letters, since it couldn't open it. Saves keep the game's real name. Nothing of this happens on Linux."""
import os, shutil, unittest
import support  # noqa: F401  (sets up a throwaway HOME before anything else is imported)
import engine
from insertcoin.cores import CORES, file, needs_ascii_path

MESEN, SNES = "/cores/" + file("mesen"), "/cores/" + file("mesen-s")


class AsciiCopy(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(support.TMP, "Jogos ação")
        os.makedirs(self.dir, exist_ok=True)
        self.p = engine.Player.__new__(engine.Player); self.p.tmpdir = None

    def tearDown(self):
        if self.p.tmpdir: shutil.rmtree(self.p.tmpdir, ignore_errors=True)
        shutil.rmtree(self.dir, ignore_errors=True)

    def game(self, name, data=b"NES\x1a" + bytes(16)):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f: f.write(data)
        return path

    def test_only_mesen_needs_it(self):
        self.assertEqual([k for k, c in CORES.items() if c.ascii_path], [file("mesen")])
        self.assertTrue(needs_ascii_path(MESEN))
        self.assertFalse(needs_ascii_path(SNES))
        self.assertFalse(needs_ascii_path("/cores/" + file("unknown")))

    def test_only_on_windows_and_only_for_other_letters(self):
        self.assertTrue(engine.wants_ascii_copy(MESEN, "C:/Jogos ação/Pilote.nes", "win32"))
        self.assertFalse(engine.wants_ascii_copy(MESEN, "C:/Games/Pilote.nes", "win32"))         # plain ASCII
        self.assertFalse(engine.wants_ascii_copy(SNES, "C:/Jogos ação/Pilote.sfc", "win32"))     # a core that copes
        self.assertFalse(engine.wants_ascii_copy(MESEN, "/home/a/Jogos ação/Pilote.nes", "linux"))

    def test_the_copy_is_ascii_and_the_same_game(self):
        src = self.game("Café Pilote Été (Fr).nes")
        new = self.p.ascii_copy(src)
        self.assertTrue(new.isascii(), new)
        self.assertTrue(os.path.basename(new).startswith("Cafe Pilote Ete (Fr) "))
        self.assertTrue(new.endswith(".nes"))
        with open(new, "rb") as a, open(src, "rb") as b: self.assertEqual(a.read(), b.read())
        self.assertTrue(os.path.exists(src))                         # the game itself is left alone

    def test_each_game_keeps_its_own_name(self):
        a, b = self.p.ascii_copy(self.game("Été.nes")), self.p.ascii_copy(self.game("Eté.nes"))
        self.assertNotEqual(a, b)                                    # same letters once the accents go: still apart
        again = engine.Player.__new__(engine.Player); again.tmpdir = None
        try: self.assertEqual(os.path.basename(again.ascii_copy(self.game("Été.nes"))), os.path.basename(a))
        finally: shutil.rmtree(again.tmpdir, ignore_errors=True)    # the same name every time it starts

    def test_a_game_unpacked_from_a_zip_is_renamed_not_copied(self):
        import tempfile
        self.p.tmpdir = tempfile.mkdtemp(prefix="insert-coin-")
        unpacked = os.path.join(self.p.tmpdir, "Pilote Été.nes")
        with open(unpacked, "wb") as f: f.write(b"x")
        new = self.p.ascii_copy(unpacked)
        self.assertEqual(os.listdir(self.p.tmpdir), [os.path.basename(new)])

    def test_a_name_with_no_ascii_letters(self):
        new = self.p.ascii_copy(self.game("ピクセル.nes"))
        self.assertTrue(os.path.basename(new).startswith("game "))
        self.assertTrue(new.isascii() or not self.p.tmpdir.isascii())


if __name__ == "__main__":
    unittest.main()
