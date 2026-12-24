"""MUGEN games: fan-made fighting games, each a folder with its own program, listed as one playlist.

They run on M.U.G.E.N (Elecbyte's freeware engine) or Ikemen GO (its open-source successor, by Suehiro, K4thos and
others: https://github.com/ikemen-engine/Ikemen-GO). Neither engine comes with Insert Coin: every game brings its own.
Windows only for now: the programs in these folders are Windows ones.

Insert Coin looks in the MUGEN folder of the player's home and Documents folders, and in the folders named in
mugen_games.json in the config folder: {"folders": ["D:/Fighting games"]}. In a
game's folder it only changes Player 1's buttons (insertcoin/mugenpad.py)."""
import json, os
from paths import CONFDIR, HOME, native, slash
from insertcoin import procs
from insertcoin.games import OutsideGame
from insertcoin.logs import log

SYSTEM = "MUGEN"
ART = f"{CONFDIR}/mugen-art"                                        # the player's own pictures: <game folder's name>.png
IKEMEN = ("ikemen_go.exe",)                                         # Ikemen GO games may carry a mugen.cfg too: first
MUGEN = ("mugen.exe", "winmugen.exe")
NOT_THE_GAME = ("vselect.exe", "unins000.exe")                      # tools seen beside the game's program


class MugenGame(OutsideGame):
    """A MUGEN game's folder. Its name is the game's name: what the player sees and can change (the name inside the
    game is often the engine's own, such as "MUGEN1"). path: the program that starts it."""
    __slots__ = ("engine",)

    def __init__(self, folder, program, engine):
        self.engine = engine
        self.setup(os.path.basename(folder), folder, f"{folder}/{program}", SYSTEM)
        art = next((p for x in ("png", "jpg", "jpeg") if os.path.isfile(p := f"{ART}/{self.label}.{x}")), "")
        self.art = dict.fromkeys(("Named_Boxarts", "Named_Titles", "Named_Snaps"), art)
        self.info = ["", engine]


def find_program(folder):
    """(program, engine) of the MUGEN game in this folder, or None. Known names first; else a game whose maker renamed
    MUGEN's program: the one .exe beside data/mugen.cfg. Only the folder's top level: the characters in chars/ sometimes
    come with programs of their own."""
    if not (os.path.isdir(f"{folder}/chars") and os.path.isdir(f"{folder}/data")): return None
    try: exes = sorted(e.name for e in os.scandir(folder) if e.name.lower().endswith(".exe") and e.is_file())
    except OSError: return None
    by_name = {e.lower(): e for e in exes}
    for names, engine in ((IKEMEN, "Ikemen GO"), (MUGEN, "MUGEN")):
        for n in names:
            if n in by_name: return by_name[n], engine
    if not os.path.isfile(f"{folder}/data/mugen.cfg"): return None
    rest = [e for e in exes if e.lower() not in NOT_THE_GAME]
    if len(rest) == 1: return rest[0], "MUGEN"
    if rest: log.warning("MUGEN: can't tell which program starts the game in %s: %s", folder, ", ".join(rest))
    return None


def folders():
    """Where to look, each once."""
    out = [f"{HOME}/Documents/MUGEN", f"{HOME}/MUGEN"]
    try:
        with open(f"{CONFDIR}/mugen_games.json", encoding="utf-8") as f: more = json.load(f).get("folders", [])
        out += [slash(os.path.expanduser(p)).rstrip("/") for p in more if isinstance(p, str)]
    except FileNotFoundError: pass
    except Exception as e: log.warning("mugen_games.json could not be read: %s", e)
    seen = set()
    return [p for p in out if not (os.path.normcase(p) in seen or seen.add(os.path.normcase(p)))]


def find_games():
    """The MUGEN games: a folder itself, or the folders right inside it (this runs at every start, so no deeper)."""
    if not procs.WINDOWS: return []
    games = {}
    for top in folders():
        try: subs = [f"{top}/{e.name}" for e in os.scandir(top) if e.is_dir()]
        except OSError: continue                                    # not there
        for d in [top] if find_program(top) else subs:
            got = find_program(d)
            if got: games.setdefault(os.path.normcase(d), MugenGame(d, *got))
    return sorted(games.values(), key=lambda g: g.key)


def load_playlists():
    games = find_games()
    return [{"id": SYSTEM, "name": "MUGEN", "maker": "Fan-made fighting games", "color": (210, 60, 90), "games": games,
             "special": None}] if games else []


def command(g):
    """Popen arguments that start the game: in its own folder (it finds its files from there), and without the SDL
    settings Insert Coin made for itself (MUGEN uses SDL too, and would take them over)."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("SDL_")}
    return {"args": [native(g.path)], "cwd": native(g.folder), "env": env}
