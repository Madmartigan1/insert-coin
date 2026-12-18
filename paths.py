"""Where Insert Coin reads and writes its files, in one place.

Every other module imports these names instead of building its own paths.
Linux: the XDG folders (~/.config/insert-coin, ~/.local/share/insert-coin, ~/.cache, ~/.local/state).
Windows: an "Insert Coin" folder in %APPDATA% (Roaming) for the settings, and one in %LOCALAPPDATA% for everything
else (library, saves, states, cores, box art, databases, and its cache and logs subfolders).
Tests point them elsewhere with environment variables:
  INSERT_COIN_CONFIG  settings, controllers, remaps, browser playlists, played.json
  INSERT_COIN_SAVES   the built-in player's saves
  INSERT_COIN_STATES  the built-in player's save states
  INSERT_COIN_SYSTEM  the BIOS folder (test starts use a copy, so a core can't change the real one)
  XDG_STATE_HOME      where the logs go on Linux (standard XDG variable)
  APPDATA, LOCALAPPDATA  Windows' own per-user folders
"""
import os, sys


def slash(p):
    """A path written with / (Windows also gives backslashes): one form for paths that are stored or compared.
    On Linux it returns the path unchanged."""
    return p.replace("\\", "/") if os.sep == "\\" and isinstance(p, str) else p


def native(p):
    """A path in the system's own form, for handing to an emulator core: Windows cores such as FBNeo look for files
    by splitting a path at backslashes only (with / they find no game). On Linux it returns the path unchanged."""
    return p.replace("/", "\\") if os.sep == "\\" and isinstance(p, str) else p


def utf8_mode():
    """Windows: run the program again in Python's UTF-8 mode, so files, names and other programs' output are read
    as UTF-8, as on Linux (Windows would read them in its own code page). Programs it starts inherit the mode.
    Does nothing on Linux.
    Started without a console (pythonw.exe: the Start menu shortcut, start on login), Python has no stdout or
    stderr at all, and a print or flush would fail: they then go nowhere instead.
    When the mode was switched on by -X utf8 (or user site-packages left out by -s), it is also put in the
    environment, so the programs Insert Coin starts (games, test starts) run the same way."""
    if sys.platform != "win32": return
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None: setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    if sys.flags.no_user_site: os.environ["PYTHONNOUSERSITE"] = "1"
    if sys.flags.utf8_mode: os.environ["PYTHONUTF8"] = "1"
    if sys.flags.utf8_mode or os.environ.get("PYTHONUTF8") == "1": return   # (no loop if refused)
    import subprocess
    os.environ["PYTHONUTF8"] = "1"
    sys.exit(subprocess.run([sys.executable, *sys.orig_argv[1:]]).returncode)


def env(name):
    """A folder given in an environment variable (tests), written with /."""
    return slash(os.environ.get(name) or "")


HOME = slash(os.path.expanduser("~"))
if sys.platform == "win32":
    ROAMING = env("APPDATA") or f"{HOME}/AppData/Roaming"             # Windows' per-user folders
    LOCAL = env("LOCALAPPDATA") or f"{HOME}/AppData/Local"
    RA = f"{ROAMING}/RetroArch"                                       # (RetroArch on Windows: not used yet)
    APPDIR = f"{LOCAL}/Insert Coin"
    CACHE = f"{APPDIR}/cache"
    LOGDIR = f"{APPDIR}/logs"
    CONFDIR = env("INSERT_COIN_CONFIG") or f"{ROAMING}/Insert Coin"
    THUMB_SYNC_CACHE = f"{CACHE}/thumb-sync"
else:
    RA = f"{HOME}/.config/retroarch"                                 # RetroArch: playlists, thumbnails, cores, saves
    APPDIR = f"{HOME}/.local/share/insert-coin"                       # launch.cfg, saves, browser profiles, Ruffle
    CACHE = f"{HOME}/.cache/insert-coin"                              # year/publisher parsed from RetroArch's databases
    LOGDIR = f"{env('XDG_STATE_HOME') or HOME + '/.local/state'}/insert-coin"
    CONFDIR = env("INSERT_COIN_CONFIG") or f"{HOME}/.config/insert-coin"
    THUMB_SYNC_CACHE = f"{HOME}/.cache/retroarch-thumb-sync"          # sync_thumbnails.py's download cache
SAVES = env("INSERT_COIN_SAVES") or f"{APPDIR}/saves"
STATES = env("INSERT_COIN_STATES") or f"{APPDIR}/states"   # save states: <core>/<game>.slotN.state + .png
PICTURE = f"{CONFDIR}/picture.json"         # the built-in player's picture look per system (sharp / smooth / scanlines)
OPTIONS = f"{CONFDIR}/options"            # core options the player chose: <core>/<system>.json, <core>/games/<game>.json
LIBRARY = f"{APPDIR}/library.json"                                    # Insert Coin's own game library (B menu: Library)
FAVORITES = f"{APPDIR}/favorites.json"                                # ...its Favorites
HISTORY = f"{APPDIR}/history.json"                                    # ...and Recently Played
CORES_DIR = f"{APPDIR}/cores"                                         # Insert Coin's own copies of the cores (--cores)
THUMBNAILS = f"{APPDIR}/thumbnails"                                   # Insert Coin's own box art (read before RetroArch's)
RA_THUMBNAILS = f"{RA}/thumbnails"                                    # RetroArch's box art
DATABASES = f"{APPDIR}/database/rdb"                                  # Insert Coin's own game databases (--databases)
RA_DATABASES = f"{RA}/database/rdb"                                   # RetroArch's, read when Insert Coin has none
# BIOS files: Insert Coin's own folder once it has one, else the one RetroArch uses (Neo Geo BIOS lives there)
SYSTEM = env("INSERT_COIN_SYSTEM") or (f"{APPDIR}/system" if os.path.isdir(f"{APPDIR}/system") else f"{RA}/system")
HERE = slash(os.path.dirname(os.path.abspath(__file__)))                    # the folder with insert_coin.py and engine.py
