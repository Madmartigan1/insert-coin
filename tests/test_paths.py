"""Where Insert Coin keeps its files: the XDG folders on Linux, Windows' own per-user folders on Windows; every
path written with / (paths.slash), whatever the system gives."""
import support as S
import sys, unittest
import paths

FOLDERS = ("RA", "APPDIR", "CACHE", "LOGDIR", "CONFDIR", "SAVES", "STATES", "SYSTEM", "THUMB_SYNC_CACHE", "LIBRARY",
           "FAVORITES", "HISTORY", "CORES_DIR", "THUMBNAILS", "DATABASES", "PICTURE", "OPTIONS", "HOME", "HERE")


class Folders(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows folders")
    def test_windows_folders(self):
        local, roaming = f"{S.TMP}/AppData/Local", f"{S.TMP}/AppData/Roaming"   # (support.py's LOCALAPPDATA, APPDATA)
        self.assertEqual(paths.APPDIR, f"{local}/Insert Coin")
        self.assertEqual((paths.CACHE, paths.LOGDIR), (f"{local}/Insert Coin/cache", f"{local}/Insert Coin/logs"))
        self.assertEqual(paths.LIBRARY, f"{local}/Insert Coin/library.json")
        self.assertEqual(paths.RA, f"{roaming}/RetroArch")
        self.assertEqual(paths.CONFDIR, f"{S.TMP}/config")                     # INSERT_COIN_CONFIG still wins

    @unittest.skipIf(sys.platform == "win32", "Linux folders")
    def test_linux_folders(self):
        self.assertEqual(paths.APPDIR, f"{S.TMP}/.local/share/insert-coin")
        self.assertEqual(paths.CACHE, f"{S.TMP}/.cache/insert-coin")
        self.assertEqual(paths.LOGDIR, f"{S.TMP}/state/insert-coin")             # (support.py's XDG_STATE_HOME)
        self.assertEqual(paths.RA, f"{S.TMP}/.config/retroarch")
        self.assertEqual(paths.THUMB_SYNC_CACHE, f"{S.TMP}/.cache/retroarch-thumb-sync")

    def test_every_path_written_with_slashes(self):
        for name in FOLDERS:
            self.assertNotIn("\\", getattr(paths, name), name)

    def test_slash(self):
        windows = r"C:\Games\nes"
        self.assertEqual(paths.slash(windows), "C:/Games/nes" if sys.platform == "win32" else windows)
        self.assertEqual(paths.slash("/home/a/b"), "/home/a/b")

    def test_native(self):
        """Paths handed to a core: backslashes on Windows (FBNeo finds no game with /), unchanged on Linux."""
        stored = "C:/Games/arcade/set.zip"
        self.assertEqual(paths.native(stored), r"C:\Games\arcade\set.zip" if sys.platform == "win32" else stored)
        self.assertEqual(paths.native("/home/a/b.zip"), r"\home\a\b.zip" if sys.platform == "win32" else "/home/a/b.zip")
        self.assertEqual(paths.slash(paths.native(stored)), stored)


if __name__ == "__main__":
    unittest.main()
