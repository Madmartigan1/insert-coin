"""insert-coin --backup / --restore: the player's own things in one .zip, checked, and put back without losing
anything newer; paths in the old home folder follow to the new one."""
import support as S
import glob, io, json, os, shutil, time, unittest, warnings, zipfile
from unittest import mock
import paths
from insertcoin import backup

SAVE = f"{paths.SAVES}/Mesen/Star Pilot (USA).srm"
STATE = f"{paths.STATES}/Mesen/Star Pilot (USA).slot1.state"
SETTINGS = f"{paths.CONFDIR}/settings.json"


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f: f.write(data if isinstance(data, bytes) else data.encode("utf-8"))   # as given (no \r)


def get(path):
    with open(path, "rb") as f: return f.read()


class BackUp(unittest.TestCase):
    def setUp(self):
        for d in (paths.SAVES, paths.STATES, paths.CONFDIR, f"{paths.APPDIR}/discs", f"{paths.APPDIR}/system"):
            shutil.rmtree(d, ignore_errors=True)
        for d in glob.glob(f"{paths.APPDIR}/replaced-by-restore-*"): shutil.rmtree(d)
        for f in (paths.LIBRARY, paths.FAVORITES, paths.HISTORY):
            if os.path.exists(f): os.remove(f)
        put(SAVE, b"battery"); put(STATE, b"state"); put(SETTINGS, '{"sound": true}')
        put(f"{paths.APPDIR}/system/neogeo.zip", b"bios")
        put(f"{paths.APPDIR}/discs/Comet Dash.m3u", f"{paths.HOME}/Games/Comet Dash (Disc 1).cue\n")
        S.write(paths.LIBRARY, {"version": 1, "systems": [{"name": "Nintendo - Nintendo Entertainment System",
                "default_core": None, "games": [{"label": "Star Pilot (USA)", "path": f"{paths.HOME}/Games/Star Pilot (USA).nes",
                                                  "core": None, "db": "x.lpl"}]}]})
        put(f"{paths.CONFDIR}/settings.json.pre-test-2026", "{}")             # backups of backups stay out
        put(f"{paths.SAVES}/Mesen/half.srm.tmp", b"")
        self.zip = f"{S.TMP}/backups/insert-coin-backup.zip"
        if os.path.exists(self.zip): os.remove(self.zip)

    def make(self):
        out = io.StringIO(); self.assertEqual(backup.make(self.zip, out=out), 0); return out.getvalue()

    def restore(self, answer="n", path=None):
        out = io.StringIO()
        with mock.patch.object(backup, "running_elsewhere", return_value=False):
            code = backup.restore(path or self.zip, out=out, ask=lambda q: answer)
        return code, out.getvalue()

    def names(self):
        with zipfile.ZipFile(self.zip) as z: return set(z.namelist())

    def test_what_goes_in(self):
        said = self.make()
        self.assertEqual(self.names(), {"backup.json", "saves/Mesen/Star Pilot (USA).srm",
                                        "states/Mesen/Star Pilot (USA).slot1.state", "config/settings.json",
                                        "system/neogeo.zip", "discs/Comet Dash.m3u", "library.json"})
        self.assertIn("Every file was read back and checked", said)

    def test_a_folder_gets_a_dated_name(self):
        os.makedirs(f"{S.TMP}/backups", exist_ok=True)
        out = io.StringIO(); backup.make(f"{S.TMP}/backups", out=out)
        self.assertIn(f"insert-coin-backup-{time.strftime('%Y-%m-%d')}", out.getvalue())

    def test_everything_comes_back(self):
        self.make()
        os.remove(SAVE); put(STATE, b"older"); os.utime(STATE, (1, 1))
        code, said = self.restore()
        self.assertEqual(code, 0)
        self.assertEqual((get(SAVE), get(STATE)), (b"battery", b"state"))
        kept = [os.path.join(r, f) for r, _, fs in os.walk(paths.APPDIR) if "replaced-by-restore" in r for f in fs]
        self.assertEqual([get(k) for k in kept], [b"older"])                        # what it replaced, kept
        self.assertIn("Restored 2 files", said)

    def test_one_file_is_one_file(self):
        """1.2.0 said 'Backing up 1 files' and '1 were already the same'."""
        for f in (STATE, f"{paths.APPDIR}/system/neogeo.zip", f"{paths.APPDIR}/discs/Comet Dash.m3u", paths.LIBRARY):
            os.remove(f)
        os.remove(SETTINGS)                                                          # only the battery save left
        said = self.make()
        self.assertIn("Backing up 1 file (", said)
        os.remove(SAVE)
        code, said = self.restore()
        self.assertIn(": 1 file.", said); self.assertIn("Restored 1 file.", said)
        put(SETTINGS, '{"sound": true}'); self.make()                               # two files: one changes, one same
        os.remove(SAVE)
        code, said = self.restore()
        self.assertIn("Restored 1 file; 1 was already the same.", said)
        self.assertEqual([backup.files_text(n) for n in (0, 1, 2, 1204)], ["0 files", "1 file", "2 files", "1,204 files"])

    def test_a_newer_file_here_is_asked_about(self):
        self.make()
        put(SAVE, b"played since"); os.utime(SAVE, (time.time() + 60,) * 2)
        _, said = self.restore("n")
        self.assertEqual(get(SAVE), b"played since"); self.assertIn("newer than the backup", said)
        self.restore("y")
        self.assertEqual(get(SAVE), b"battery")

    def test_paths_follow_to_the_new_home(self):
        self.make()
        with zipfile.ZipFile(self.zip) as z: entries = {n: z.read(n) for n in z.namelist()}
        man = json.loads(entries["backup.json"]); man["home"] = "/home/someone"
        for n in ("library.json", "discs/Comet Dash.m3u"):
            entries[n] = entries[n].replace(paths.HOME.encode(), b"/home/someone")
            man["files"][n]["sha256"] = backup.hashlib.sha256(entries[n]).hexdigest()
        entries["backup.json"] = json.dumps(man).encode()
        with zipfile.ZipFile(self.zip, "w") as z:
            for n, d in entries.items(): z.writestr(n, d)
        os.remove(paths.LIBRARY); os.remove(f"{paths.APPDIR}/discs/Comet Dash.m3u")
        _, said = self.restore()
        self.assertIn(f"{paths.HOME}/Games/Star Pilot (USA).nes", get(paths.LIBRARY).decode())
        self.assertEqual(get(f"{paths.APPDIR}/discs/Comet Dash.m3u").decode(), f"{paths.HOME}/Games/Comet Dash (Disc 1).cue\n")
        self.assertIn("now point to", said)
        self.assertIn("1 game in the library is not on this computer", said)

    def test_a_damaged_backup_changes_nothing(self):
        self.make()
        with warnings.catch_warnings(), zipfile.ZipFile(self.zip, "a") as z:
            warnings.simplefilter("ignore"); z.writestr("saves/Mesen/Star Pilot (USA).srm", b"other")
        os.remove(SAVE)
        code, said = self.restore()
        self.assertEqual(code, 1); self.assertIn("can't be used", said)
        self.assertFalse(os.path.exists(SAVE))

    def test_not_while_insert_coin_is_open(self):
        self.make(); os.remove(SAVE)
        out = io.StringIO()
        with mock.patch.object(backup, "running_elsewhere", return_value=True):
            self.assertEqual(backup.restore(self.zip, out=out), 1)
        self.assertIn("Close Insert Coin first", out.getvalue()); self.assertFalse(os.path.exists(SAVE))

    def test_names_outside_its_folders_are_ignored(self):
        self.assertIsNone(backup.destination("saves/../../.bashrc"))
        self.assertIsNone(backup.destination("elsewhere/file"))
        self.assertIsNone(backup.destination("library.json/x"))
        self.assertEqual(backup.destination("library.json"), paths.LIBRARY)

    def test_on_the_command_line(self):
        from insertcoin.app import check_options
        self.assertIsNone(check_options(["--backup"]))
        self.assertIsNone(check_options(["--backup", "/media/stick"]))
        self.assertIsNone(check_options(["--restore", "b.zip"]))
        self.assertEqual(check_options(["--restore"])[1], 2)

    def test_the_restore_command_it_prints_works(self):
        """The 'Put it back with' line: on Windows the path is quoted and written %USERPROFILE%\\..., which cmd fills
        in and PowerShell passes on as it is (then Insert Coin fills it in)."""
        from insertcoin.logs import typed_path
        target = f"{paths.HOME}/insert-coin-backup-2026-01-01.zip"
        shown = backup.shown(target)
        if os.name == "nt":
            self.assertEqual(shown, '"%USERPROFILE%\\insert-coin-backup-2026-01-01.zip"')
            typed = shown.strip('"')                                    # PowerShell's and cmd's quotes go
            self.assertEqual(os.path.normcase(os.path.abspath(typed_path(typed))), os.path.normcase(os.path.abspath(target)))
        else:
            self.assertEqual(shown, "~/insert-coin-backup-2026-01-01.zip")


if __name__ == "__main__":
    unittest.main()
