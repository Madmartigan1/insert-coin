"""Finding 7-Zip (insertcoin.sevenzip): on PATH on every system, and on Windows also where its installer puts it
(not on PATH); its output read as UTF-8, so names inside archives come through whole."""
import support as S
import os, subprocess, unittest
from unittest import mock
from insertcoin import scanner, sevenzip

PROGRAMS = f"{S.TMP}/Program Files"


def installed_in(folder):
    os.makedirs(f"{folder}/7-Zip", exist_ok=True)
    with open(f"{folder}/7-Zip/7z.exe", "wb"): pass


class Finding(unittest.TestCase):
    def test_path_first(self):
        with mock.patch("shutil.which", side_effect=lambda n: "/usr/bin/7zz" if n == "7zz" else None):
            self.assertEqual(sevenzip.find(), "/usr/bin/7zz")

    def test_windows_looks_in_program_files(self):
        installed_in(PROGRAMS)
        with mock.patch("shutil.which", return_value=None), mock.patch.object(sevenzip, "WINDOWS", True), \
             mock.patch.dict(os.environ, {"ProgramFiles": PROGRAMS}):
            self.assertEqual(sevenzip.find(), f"{PROGRAMS}/7-Zip/7z.exe")

    def test_windows_finds_the_installers_own_copy(self):
        """Installed with Insert Coin's installer: <install>/python/pythonw.exe and <install>/7-Zip/7za.exe. Started
        from the Start menu nothing is on PATH, so it is found beside Python (before any other copy)."""
        app = f"{S.TMP}/Programs/Insert Coin"
        os.makedirs(f"{app}/7-Zip", exist_ok=True); os.makedirs(f"{app}/python", exist_ok=True)
        with open(f"{app}/7-Zip/7za.exe", "wb"): pass
        installed_in(PROGRAMS)
        with mock.patch("shutil.which", return_value=None), mock.patch.object(sevenzip, "WINDOWS", True), \
             mock.patch.object(sevenzip.sys, "executable", f"{app}/python/pythonw.exe"), \
             mock.patch.dict(os.environ, {"ProgramFiles": PROGRAMS}):
            self.assertEqual(os.path.normcase(sevenzip.find()), os.path.normcase(os.path.abspath(f"{app}/7-Zip/7za.exe")))

    def test_no_console_window_on_windows(self):
        self.assertEqual(sevenzip.HIDDEN, {"creationflags": 0x08000000} if sevenzip.WINDOWS else {})

    def test_linux_doesnt(self):
        installed_in(PROGRAMS)
        with mock.patch("shutil.which", return_value=None), mock.patch.object(sevenzip, "WINDOWS", False), \
             mock.patch.dict(os.environ, {"ProgramFiles": PROGRAMS}):
            self.assertIsNone(sevenzip.find())

    def test_not_installed(self):
        with mock.patch("shutil.which", return_value=None), mock.patch.object(sevenzip, "WINDOWS", True), \
             mock.patch.dict(os.environ, {"ProgramFiles": f"{S.TMP}/nowhere", "ProgramW6432": "", "ProgramFiles(x86)": ""}):
            self.assertIsNone(sevenzip.find())
            self.assertIsNone(sevenzip.command("l", "x.7z"))


class Command(unittest.TestCase):
    def test_utf8_on_windows_only(self):
        with mock.patch.object(sevenzip, "find", return_value="7z"):
            with mock.patch.object(sevenzip, "WINDOWS", True):
                self.assertEqual(sevenzip.command("e", "-so", "a.7z", "b.nes"), ["7z", "e", "-sccUTF-8", "-so", "a.7z", "b.nes"])
            with mock.patch.object(sevenzip, "WINDOWS", False):
                self.assertEqual(sevenzip.command("e", "-so", "a.7z", "b.nes"), ["7z", "e", "-so", "a.7z", "b.nes"])

    def test_the_message_says_how_to_get_it(self):
        self.assertIn("7-zip.org" if sevenzip.WINDOWS else "p7zip-full", sevenzip.HOW)


@unittest.skipUnless(sevenzip.find(), "no 7-Zip here")
class RealArchive(unittest.TestCase):
    def test_names_with_accents_come_through(self):
        loose, archive = f"{S.TMP}/Été Pilote (Fr).nes", f"{S.TMP}/accents.7z"
        with open(loose, "wb") as f: f.write(b"NES\x1a" + bytes(16))
        if os.path.exists(archive): os.remove(archive)
        subprocess.run(sevenzip.command("a", "-bd", archive, loose), capture_output=True, check=True)
        self.assertEqual([m[0] for m in scanner.read_file(archive)["members"]], ["Été Pilote (Fr).nes"])
        import engine                                                       # the built-in player reads it too
        self.assertEqual(engine.archive_names(archive), ["Été Pilote (Fr).nes"])
        self.assertEqual(engine.archive_read(archive, "Été Pilote (Fr).nes"), b"NES\x1a" + bytes(16))


if __name__ == "__main__":
    unittest.main()
