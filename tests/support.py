"""Shared set-up for the tests: a throwaway home folder and a small made-up RetroArch library.

Import this before anything from Insert Coin. It points HOME and every Insert Coin folder at a temporary
directory first, so the tests never read or write a real setup. All games here are fictional."""
import atexit, json, logging, os, shutil, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="insert-coin-tests-").replace(os.sep, "/")   # paths are written with / (as paths.slash)
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
logging.getLogger("insert-coin").addHandler(logging.NullHandler())   # expected warnings stay out of the output
os.environ.update(HOME=TMP, USERPROFILE=TMP, APPDATA=f"{TMP}/AppData/Roaming", LOCALAPPDATA=f"{TMP}/AppData/Local",
                  XDG_STATE_HOME=f"{TMP}/state", XDG_CONFIG_HOME=f"{TMP}/.config",   # (CI sets XDG_*)
                  XDG_DATA_HOME=f"{TMP}/.local/share", XDG_CACHE_HOME=f"{TMP}/.cache", INSERT_COIN_CONFIG=f"{TMP}/config",
                  INSERT_COIN_SAVES=f"{TMP}/saves", SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
if "paths" in sys.modules and sys.modules["paths"].HOME != TMP:
    raise RuntimeError("paths was imported before tests/support.py: the tests would use the real home folder")
if ROOT not in sys.path: sys.path.insert(0, ROOT)

import paths                                                        # noqa: E402  (after HOME is set)
from insertcoin.cores import SUFFIX                                 # noqa: E402  (a core's file ending: _libretro.so, or .dll on Windows)

if os.path.normcase(os.path.expanduser("~")) != os.path.normcase(TMP) or paths.HOME != TMP:   # Windows reads USERPROFILE
    raise RuntimeError(f"the tests' home folder isn't the temporary one ({paths.HOME}): they would use the real one")
for _name in ("RA", "APPDIR", "CACHE", "LOGDIR", "CONFDIR", "SAVES", "STATES", "SYSTEM", "THUMB_SYNC_CACHE"):
    if not getattr(paths, _name).startswith(TMP + "/"):                 # every folder Insert Coin writes, in the temp one
        raise RuntimeError(f"paths.{_name} is outside the tests' temporary folder: {getattr(paths, _name)}")

RA = paths.RA
CORES = f"{RA}/cores"
ROMS = f"{TMP}/roms"
NES = "Nintendo - Nintendo Entertainment System"
ARCADE = "FBNeo - Arcade Games"


def core(name):
    """A stand-in core file (only its existence matters to the library)."""
    os.makedirs(CORES, exist_ok=True)
    p = f"{CORES}/{name}"
    open(p, "a").close()
    return p


def join(*parts):
    """os.path.join written with / (as Insert Coin writes paths: paths.slash)."""
    return paths.slash(os.path.join(*parts))


def symlink(target, link, test):
    """os.symlink, or skip the test where links need a privilege the user doesn't have (Windows without Developer
    Mode)."""
    try: os.symlink(target, link)
    except OSError as e:
        if sys.platform == "win32" and getattr(e, "winerror", None) == 1314:
            test.skipTest("symbolic links need Developer Mode on Windows")
        raise


# Checks of process handling Windows doesn't have yet (alive check, restarts, priority): the Windows port's step 8
LINUX_PROCESSES = unittest.skipIf(sys.platform == "win32", "Windows process handling comes in a later step")


def rom(rel):
    """An empty stand-in ROM under the roms folder; returns its full path."""
    p = f"{ROMS}/{rel}"
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "a").close()
    return p


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: json.dump(data, f, indent=2)


def read(path):
    with open(path, encoding="utf-8") as f: return json.load(f)


def playlist(name, items, default_core=""):
    """Write a RetroArch playlist: items are (label, path) or (label, path, core_path)."""
    write(f"{RA}/playlists/{name}.lpl", {"version": "1.5", "default_core_path": default_core, "items": [
        {"path": it[1], "label": it[0], "core_path": it[2] if len(it) > 2 else "DETECT", "core_name": "DETECT",
         "crc32": "DETECT", "db_name": name + ".lpl"} for it in items]})


def reset():
    """An empty home folder again (every test class starts from scratch)."""
    for d in os.listdir(TMP): shutil.rmtree(f"{TMP}/{d}", ignore_errors=True)


def sample_library():
    """A small library: an NES playlist with copies and versions, an arcade playlist, an empty one."""
    reset()
    mesen, fbneo = core(f"mesen{SUFFIX}"), core(f"fbneo{SUFFIX}")
    core(f"mame2003_plus{SUFFIX}")
    playlist(NES, [
        ("Star Pilot (USA)", rom("nes/Star Pilot (USA).zip") + "#Star Pilot (USA).nes"),
        ("Star Pilot (USA)", rom("nes/best-of/Star Pilot (USA).zip") + "#Star Pilot (USA).nes"),   # a copy
        ("Star Pilot (Japan)", rom("nes/Star Pilot (Japan).zip") + "#Star Pilot (Japan).nes"),
        ("Star Pilot (Europe)", rom("nes/Star Pilot (Europe).zip") + "#Star Pilot (Europe).nes"),
        ("Star Pilot (USA) [T+Ger]", rom("nes/# Translations #/Star Pilot (USA) [T+Ger].nes")),
        ("Pixel Knights, The (Europe)", rom("nes/Pixel Knights, The (Europe).nes")),
        ("Pixel Knights (Japan)", rom("nes/Pixel Knights (Japan).nes")),
        ("Turbo Tanks II (USA)", rom("nes/Turbo Tanks II (USA).nes")),
        ("Turbo-Tanks 2 (Japan)", rom("nes/Turbo-Tanks 2 (Japan).nes")),
        ("Wavebreaker (USA)", rom("nes/Wavebreaker (USA).nes"), f"{CORES}/missing{SUFFIX}"),
    ], default_core=mesen)
    playlist(ARCADE, [
        ("Moon Raiders", rom("arcade/moonraid.zip")),
        ("Moon Raiders (set 2)", rom("arcade/moonraid2.zip"), f"{CORES}/mame2003_plus{SUFFIX}"),
    ], default_core=fbneo)
    playlist("Sega - 32X", [])                                      # empty: not shown
    playlist("Homebrew - Console", [("Byte Runner", rom("home/byte-runner.bin"))])   # unknown system
    return mesen, fbneo
