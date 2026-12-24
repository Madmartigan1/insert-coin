"""MUGEN games: Player 1's controller buttons, set before a game starts.

Every MUGEN game keeps its own button numbers, made for its maker's controller, so on another one the D-pad may do
nothing and the attacks sit in odd places. Insert Coin writes the arcade six-button layout for an Xbox-type controller
into the game's settings file (the only thing it ever changes in a game's folder):
- M.U.G.E.N 1.x, data/mugen.cfg, [P1 Joystick]: MUGEN counts a controller's directions and buttons through, from 1: two
  per axis, then the D-pad's four, then the buttons (worked out from the settings games come with, and checked with the
  SDL 1.2 library MUGEN uses).
- Ikemen GO, save/config.json, the first JoystickConfig: buttons from 0, as GLFW numbers them, the D-pad after the ten
  buttons of an Xbox controller; axes are negative.
The file as the game came is copied to Insert Coin's own folder first. Buttons the player saves in the game later are
theirs and are left alone; so is everything when the controller isn't an Xbox-type one (its numbers aren't known).

mugen_games.json can change the layout or switch this off: {"buttons": {"x": "X", "y": "Y", ...}} or false."""
import hashlib, json, os, re
from paths import APPDIR, CONFDIR
from insertcoin.logs import log

# MUGEN's button -> the controller's: x y z are the light, medium and heavy punch, a b c the kicks
LAYOUT = {"x": "X", "y": "LB", "z": "RB", "a": "Y", "b": "A", "c": "B", "start": "START"}
XBOX = ["A", "B", "X", "Y", "LB", "RB", "BACK", "START", "LS", "RS"]          # in the order Windows numbers them
ORDER = ("up", "down", "left", "right", "a", "b", "c", "x", "y", "z", "start")   # Ikemen GO's list (d, w, menu follow)
CFG_KEYS = {"jump": "up", "crouch": "down", "left": "left", "right": "right", **{k: k for k in ORDER[4:]}}
STATE = f"{CONFDIR}/mugen-buttons.json"                                       # what was written, per game folder
ORIGINALS = f"{APPDIR}/mugen-originals"


def xbox_axes():
    """How many axes Windows gives the first controller, if it is an Xbox-type one (a D-pad and ten buttons), else
    None. The same Windows interface (winmm) MUGEN's SDL reads."""
    import ctypes as C

    class Caps(C.Structure):                                        # JOYCAPSW
        _fields_ = [("mid", C.c_ushort), ("pid", C.c_ushort), ("name", C.c_wchar * 32), ("ranges1", C.c_uint * 6),
                    ("buttons", C.c_uint), ("ranges2", C.c_uint * 2), ("ranges3", C.c_uint * 6), ("caps", C.c_uint),
                    ("maxaxes", C.c_uint), ("axes", C.c_uint), ("maxbuttons", C.c_uint), ("key", C.c_wchar * 32),
                    ("oem", C.c_wchar * 260)]

    class Info(C.Structure): _fields_ = [("size", C.c_uint), ("flags", C.c_uint), ("rest", C.c_uint * 11)]   # JOYINFOEX
    w = C.WinDLL("winmm")
    for i in range(w.joyGetNumDevs()):
        c, now = Caps(), Info(C.sizeof(Info), 0xFF)
        if w.joyGetPosEx(i, C.byref(now)) or w.joyGetDevCapsW(C.c_size_t(i), C.byref(c), C.sizeof(c)): continue   # not there
        return c.axes if c.mid == 0x45E and c.caps & 0x10 and c.buttons >= len(XBOX) else None   # 0x45E: Xbox driver
    return None


def config():
    """The layout to write, or None when it is switched off."""
    try:
        with open(f"{CONFDIR}/mugen_games.json", encoding="utf-8") as f: own = json.load(f).get("buttons", {})
    except Exception: own = {}                                      # (none, or unreadable: mugen.folders says so)
    if own is False: return None
    ok = {k.lower(): str(v).upper() for k, v in own.items() if k.lower() in LAYOUT and str(v).upper() in XBOX} \
        if isinstance(own, dict) else {}
    return {**LAYOUT, **ok}


def numbers(layout, engine, axes):
    """{direction or button: the number this engine knows it by} for an Xbox-type controller."""
    if engine == "Ikemen GO":
        pad, first = {"up": 10, "right": 11, "down": 12, "left": 13}, 0
    else:
        d = 2 * axes + 1; pad, first = {"up": d, "down": d + 1, "left": d + 2, "right": d + 3}, d + 4
    return {**pad, **{k: first + XBOX.index(v) for k, v in layout.items()}}


def cfg_edit(text, want=None):
    """(Player 1's buttons in a mugen.cfg, the text with them changed to `want`). ({}, text) without the section."""
    m = re.search(r"(?ims)^[ \t]*\[P1 Joystick\][^\n]*\n(.*?)(?=^[ \t]*\[|\Z)", text)
    if not m: return {}, text
    now = {}

    def line(x):
        k = CFG_KEYS.get(x[2].lower())
        if not k: return x[0]
        now[k] = int(x[4])
        return x[1] + x[2] + x[3] + str(want[k]) if want else x[0]
    body = re.sub(r"(?m)^([ \t]*)(\w+)([ \t]*=[ \t]*)(-?\d+)", line, m[1])
    return now, text[:m.start(1)] + body + text[m.end(1):]


def json_edit(text, want=None):
    """The same for Ikemen GO's config.json: only the numbers change, not the file's form."""
    try: first = json.loads(text)["JoystickConfig"][0]
    except (ValueError, KeyError, IndexError, TypeError): return {}, text
    m = re.search(r'"JoystickConfig"\s*:\s*\[\s*\{[^\[\]{}]*?"Buttons"\s*:\s*\[([^\]]*)\]', text)
    if not m or first.get("Joystick") != 0 or len(first.get("Buttons", [])) < len(ORDER): return {}, text
    now = dict(zip(ORDER, map(str, first["Buttons"])))
    if not want: return now, text
    keys = iter(ORDER)

    def item(x):
        k = next(keys, None)
        return f'"{want[k]}"' if k else x[0]
    return now, text[:m.start(1)] + re.sub(r'"[^"]*"', item, m[1]) + text[m.end(1):]


def original(folder, file):
    """Where the copy of the game's own settings file is kept."""
    mark = hashlib.sha256(os.path.normcase(folder).encode()).hexdigest()[:8]
    return f"{ORIGINALS}/{os.path.basename(folder)}-{mark}/{os.path.basename(file)}"


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".insert-coin"
    try:
        with open(tmp, "wb") as f: f.write(data)
        os.replace(tmp, path)
    except OSError:                                                 # (a read-only file): nothing left behind
        if os.path.exists(tmp): os.remove(tmp)
        raise


def set_up(g):
    """Before a game starts. Returns what was done, for the log; never stops the game from starting."""
    try: return _set_up(g)
    except Exception as e:
        log.exception("MUGEN buttons"); return f"left as they are ({e})"


def _set_up(g):
    layout = config()
    if not layout: return "left as they are (switched off in mugen_games.json)"
    if os.path.basename(g.path).lower() == "winmugen.exe": return "left as they are (WinMUGEN)"
    axes = xbox_axes()
    if axes is None: return "left as they are (no Xbox-type controller first)"
    ikemen = g.engine == "Ikemen GO"
    file, edit = (f"{g.folder}/save/config.json", json_edit) if ikemen else (f"{g.folder}/data/mugen.cfg", cfg_edit)
    want = {k: str(v) for k, v in numbers(layout, g.engine, axes).items()}
    try:
        with open(file, "rb") as f: raw = f.read()
    except FileNotFoundError: return "left as they are (no settings file yet)"
    text = raw.decode("latin-1")                                    # byte for byte: these files come in any encoding
    now = {k: str(v) for k, v in edit(text)[0].items()}
    if set(now) != set(want): return "left as they are (settings of another kind)"
    try:
        with open(STATE, encoding="utf-8") as f: state = json.load(f)
        assert isinstance(state, dict)
    except FileNotFoundError: state = {}
    key = os.path.normcase(g.folder); wrote = state.get(key)
    if wrote and now != wrote: return "left as they are (you set your own in the game)"
    if now != want:
        keep = original(g.folder, file)
        if not os.path.exists(keep): write(keep, raw)
        new = edit(text, want)[1]
        if {k: str(v) for k, v in edit(new)[0].items()} != want: return "left as they are (could not change them)"
        write(file, new.encode("latin-1"))
    if wrote != want:
        state[key] = want; write(STATE, json.dumps(state, indent=1).encode())
    return "already right for this controller" if now == want else "set for this controller"
