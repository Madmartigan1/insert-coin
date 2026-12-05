"""Core options: the settings a libretro core offers (region, palette, renderer, ...) and the player's choices.

A core describes its options to the frontend through the libretro environment callback (the libretro API by the
libretro team, MIT licensed: https://github.com/libretro/libretro-common/blob/master/include/libretro.h):
  * SET_VARIABLES (16), the oldest form: "Description; first|second|third", the first value being the default;
  * SET_CORE_OPTIONS (53) / _INTL (54), version 1: a description, a help text and labelled values per option;
  * SET_CORE_OPTIONS_V2 (67) / _V2_INTL (68), version 2: the same, grouped in categories.
The engine reads those structures (ctypes) and hands plain Python values to `Options.define`.

Which value the core gets, first match wins:
  1. a value the core set itself this session (SET_VARIABLE, 70);
  2. the player's choice for this game:      ~/.config/insert-coin/options/<core>/games/<game>.json
  3. the player's choice for this system:    ~/.config/insert-coin/options/<core>/<system>.json
  4. the player's choice for every game of the core: ~/.config/insert-coin/options/<core>/<core>.json
  5. RetroArch's choice, when it has one (its per-core .opt file, then retroarch-core-options.cfg; key = "value"
     lines, RetroArch's own format), so games play as they did in RetroArch until the player changes something;
  6. the core's default.
A stored value the core doesn't offer (any more) is skipped, as RetroArch does. The player makes these choices on
the command line (insert-coin --options, insertcoin/optscli.py); the engine also keeps the list of options the core
offered at its last game start in <core>/available.json, since some cores (arcade) only describe them for a game.
"""
import json, os
from dataclasses import dataclass, field

from paths import RA, OPTIONS


@dataclass
class Option:
    key: str
    desc: str
    info: str = ""
    category: str = ""
    values: list = field(default_factory=list)      # [(value, label)]
    default: str = ""

    def label(self, value):
        return next((lb for v, lb in self.values if v == value), value)


def v0_option(key, text):
    """An option from SET_VARIABLES: 'Description; first|second|...' (the first value is the default)."""
    desc, _, choices = text.partition(";")
    vals = [c for c in choices.strip().split("|")] if choices.strip() else []
    return Option(key, desc.strip() or key, values=[(v, v) for v in vals], default=vals[0] if vals else "")


def read_kv(path):
    """RetroArch's option files: key = "value" per line."""
    out = {}
    try:
        for ln in open(path, errors="replace"):
            if "=" in ln:
                k, v = ln.split("=", 1); out[k.strip()] = v.strip().strip('"')
    except OSError: pass
    return out


def read_values(path):
    try: d = json.load(open(path))
    except (OSError, ValueError): return {}
    v = d.get("values") if isinstance(d, dict) else None
    return {str(k): str(x) for k, x in v.items()} if isinstance(v, dict) else {}


def safe(name):
    return (name or "").replace("/", "-").replace("\0", "").strip() or "unnamed"


class Options:
    def __init__(self, core, system=None, writable=True, ra=RA, folder=None):
        self.core, self.system, self.writable = core, system or core, writable
        self.folder = folder or OPTIONS
        self.defs = {}                     # key -> Option, in the core's order
        self.cats = {}                     # category key -> (desc, info), in the core's order
        self.hidden = set()                # options the core hides for now (SET_CORE_OPTIONS_DISPLAY)
        self.session = {}                  # values the core set itself (SET_VARIABLE)
        self.ra = read_kv(f"{ra}/retroarch-core-options.cfg")
        self.ra.update(read_kv(f"{ra}/config/{core}/{core}.opt"))
        self.mine = read_values(self.system_path())
        self.everywhere = read_values(self.core_path())
        self.game, self.game_vals = None, {}
        self.changed = False               # told to the core through GET_VARIABLE_UPDATE

    # -- files
    def system_path(self): return f"{self.folder}/{safe(self.core)}/{safe(self.system)}.json"
    def game_path(self): return f"{self.folder}/{safe(self.core)}/games/{safe(self.game)}.json"
    def core_path(self): return f"{self.folder}/{safe(self.core)}/{safe(self.core)}.json"
    def catalogue_path(self): return f"{self.folder}/{safe(self.core)}/available.json"

    def set_game(self, name):
        self.game = name
        vals = read_values(self.game_path()) if name else {}
        if vals != self.game_vals: self.changed = True
        self.game_vals = vals

    def save(self, path, values):
        if not self.writable: return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not values:
            try: os.remove(path)
            except FileNotFoundError: pass
            return
        with open(path + ".tmp", "w") as f:
            json.dump({"version": 1, "core": self.core, "values": values}, f, indent=1, sort_keys=True)
        os.replace(path + ".tmp", path)

    # -- what the core tells us
    def define(self, options, categories=None):
        """The core's full list of options (each SET_* call replaces the previous one)."""
        self.defs = {o.key: o for o in options}
        self.cats = dict(categories or {})
        self.hidden &= set(self.defs)

    def set_visible(self, key, visible):
        (self.hidden.discard if visible else self.hidden.add)(key)

    def core_sets(self, key, value):
        self.session[key] = value; self.changed = True

    # -- what the core gets
    def offered(self, key, value):
        o = self.defs.get(key)
        return value is not None and (o is None or not o.values or any(v == value for v, _ in o.values))

    def value(self, key):
        for layer in (self.session, self.game_vals, self.mine, self.everywhere, self.ra):
            v = layer.get(key)
            if self.offered(key, v): return v
        o = self.defs.get(key)
        return o.default if o else None

    def source(self, key):
        """Where the value comes from: 'game', 'system', 'core', 'retroarch' or 'default'."""
        for name, layer in (("game", self.game_vals), ("system", self.mine), ("core", self.everywhere), ("retroarch", self.ra)):
            if self.offered(key, layer.get(key)): return name
        return "default"

    def take_changed(self):
        c, self.changed = self.changed, False
        return c

    # -- what the player chooses
    def choose(self, key, value, just_game=False):
        """The player's choice: for this game only, or for every game of the system."""
        self.session.pop(key, None)
        if just_game and self.game:
            self.game_vals[key] = value; self.save(self.game_path(), self.game_vals)
        else:
            self.mine[key] = value; self.save(self.system_path(), self.mine)
            if self.game_vals.pop(key, None) is not None: self.save(self.game_path(), self.game_vals)
        self.changed = True

    def forget_game(self):
        """Drop this game's own choices: it plays with the system's again."""
        if self.game_vals:
            self.game_vals = {}; self.save(self.game_path(), {}); self.changed = True

    def save_catalogue(self):
        """Keep the list of options the core offered (for insert-coin --options): arcade cores describe theirs only
        once a game is loaded."""
        if not self.writable or not self.defs: return
        path = self.catalogue_path(); os.makedirs(os.path.dirname(path), exist_ok=True)
        d = {"version": 1, "core": self.core, "game": self.game,
             "options": [{"key": o.key, "desc": o.desc, "info": o.info, "category": o.category,
                          "values": [list(v) for v in o.values], "default": o.default} for o in self.defs.values()],
             "categories": {k: list(v) for k, v in self.cats.items()}}
        with open(path + ".tmp", "w") as f: json.dump(d, f, indent=1)
        os.replace(path + ".tmp", path)

    # -- lists
    def visible(self):
        return [o for o in self.defs.values() if o.key not in self.hidden and len(o.values) > 1]

    def groups(self):
        """[(category key, title, [Option])] in the core's order; options without a category come first."""
        opts = self.visible()
        out = []
        loose = [o for o in opts if o.category not in self.cats]
        if loose: out.append(("", "General" if self.cats else "Options", loose))
        for k, (desc, _info) in self.cats.items():
            g = [o for o in opts if o.category == k]
            if g: out.append((k, desc or k, g))
        return out


def read_catalogue(path):
    """The options a core offered at its last game start: ([Option], {category: (desc, info)}, game) or None."""
    try: d = json.load(open(path))
    except (OSError, ValueError): return None
    try:
        opts = [Option(o["key"], o.get("desc") or o["key"], o.get("info", ""), o.get("category", ""),
                       [tuple(v) for v in o.get("values", [])], o.get("default", "")) for o in d["options"]]
        return opts, {k: tuple(v) for k, v in d.get("categories", {}).items()}, d.get("game")
    except (KeyError, TypeError, ValueError): return None


def use_safe_options(core_name, game_name, pairs):
    """Gives one game the core's safe settings (cores.Core.safe_options), keeping its other choices.
    Returns an undo function, or None if the game has them already (nothing to try)."""
    o = Options(core_name, None, writable=True); o.set_game(game_name)
    before = dict(o.game_vals)
    if all(before.get(k) == v for k, v in pairs): return None
    path = o.game_path(); o.save(path, dict(before, **dict(pairs)))
    return lambda: o.save(path, before)
