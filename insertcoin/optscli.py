"""insert-coin --options: the emulators' own settings (region, palette, renderer...), on the command line only.

    insert-coin --options                                list the emulators, and the settings you changed
    insert-coin --options CORE                           every setting CORE offers, its value and its choices
    insert-coin --options CORE KEY=VALUE [KEY=VALUE...]  set them for every game CORE plays
    insert-coin --options CORE KEY=VALUE --game NAME     ...or for one game (its file name without the extension)
    insert-coin --options CORE KEY=                      back to the default (RetroArch's choice, or the core's)

The values are kept by insertcoin/coreopts.py (files in ~/.config/insert-coin/options/<core>/) and reach the core
the next time a game starts. Which settings a core has comes from the core itself: most describe them when loaded
on their own (engine.py --list-options); arcade cores only once a game is loaded, so the engine keeps the list
from the last game start (available.json).
"""
import glob, json, os, re, subprocess, sys, textwrap

import paths
from paths import CORES_DIR, HERE, RA
from insertcoin.cores import CORES, option_defaults
from insertcoin.coreopts import Options, read_catalogue, read_values, safe
from insertcoin.systems import FRIENDLY

MARK = "@@insert-coin-options@@ "                             # engine.OPTIONS_MARK
CHOICES_SHOWN = 12


def short(file): return file.removesuffix("_libretro.so")
def norm(text): return re.sub(r"[^a-z0-9]", "", text.lower())
def folder(): return paths.OPTIONS


def find(word):
    """The core file a word names: its short name (mesen, fbneo, mame2003_plus) or its own name (MAME 2003-Plus)."""
    w = norm(word)
    return next((f for f, c in CORES.items() if c.builtin and w in (norm(short(f)), norm(c.name))), None)


def core_path(file):
    for p in (f"{CORES_DIR}/{file}", f"{RA}/cores/{file}"):
        if os.path.isfile(p): return p
    return None


def from_core(file):
    """The options the core describes when loaded on its own (in a separate process: a core can crash)."""
    path = core_path(file)
    if not path: return None
    try:
        out = subprocess.run([sys.executable, f"{HERE}/engine.py", "--list-options", path], capture_output=True,
                             text=True, errors="replace", timeout=60).stdout
        d = json.loads(out[out.index(MARK) + len(MARK):].splitlines()[0])
    except (OSError, ValueError, subprocess.SubprocessError): return None
    from insertcoin.coreopts import Option
    opts = [Option(o["key"], o["desc"], o["info"], o["category"], [tuple(v) for v in o["values"]], o["default"])
            for o in d["options"]]
    return (opts, {k: tuple(v) for k, v in d["categories"].items()}, None) if opts else None


def catalogue(file):
    """([Option], categories, game it came from or None), or None when the core hasn't told us yet."""
    name = CORES[file].name
    got = read_catalogue(f"{folder()}/{safe(name)}/available.json")
    return got if got and got[0] else from_core(file)


def stored(name):
    """The player's choices for a core: {"core": {...}, "systems": {system: {...}}, "games": {game: {...}}}."""
    base = f"{folder()}/{safe(name)}"
    out = {"core": read_values(f"{base}/{safe(name)}.json"), "systems": {}, "games": {}}
    for p in sorted(glob.glob(f"{base}/*.json")):
        n = os.path.basename(p)[:-5]
        if n not in (safe(name), "available"): out["systems"][n] = read_values(p)
    for p in sorted(glob.glob(f"{base}/games/*.json")): out["games"][os.path.basename(p)[:-5]] = read_values(p)
    return out


def system_name(s):
    n = s.removesuffix(".lpl")
    return FRIENDLY[n][0] if n in FRIENDLY else n


def choices(o):
    vals = [v if lb == v else f"{v} ({lb})" for v, lb in o.values]
    more = f", … ({len(vals)} in all)" if len(vals) > CHOICES_SHOWN else ""
    return ", ".join(vals[:CHOICES_SHOWN - 2] if more else vals) + more


def listing():
    lines = ["The emulators' own settings. See one emulator's with: insert-coin --options NAME", ""]
    for f, c in CORES.items():
        if not c.builtin: continue
        s = stored(c.name)
        n = len(s["core"]) + sum(map(len, s["systems"].values())) + sum(map(len, s["games"].values()))
        mine = f"{n} changed by you" if n else ""
        lines.append(f"  {short(f):20} {c.name:22} {mine}".rstrip())
    lines += ["", "Changes reach a game the next time it starts. They are kept in " + tilde(folder()) + "/"]
    return "\n".join(lines)


def tilde(p): return p.replace(os.path.expanduser("~"), "~", 1)


def unknown(file):
    """Why there's no list of settings for a core."""
    name = CORES[file].name
    if not core_path(file):
        return f"{name} isn't installed yet: the setup installs it (or: insert-coin --cores)."
    return (f"{name} describes its settings only when a game is loaded, and Insert Coin hasn't seen one yet.\n"
            f"Play any {name} game once in the built-in player, then try again.")


def show(file):
    name = CORES[file].name
    got = catalogue(file)
    s = stored(name)
    if not got: return unknown(file), 1
    opts, cats, game = got
    o = Options(name, None, writable=False, folder=folder(), defaults=option_defaults(file))
    o.define(opts, cats)
    lines = [f"{name}: {len(o.visible())} settings" + (f" (as listed for {game})" if game else ""),
             f"Change one with: insert-coin --options {short(file)} KEY=VALUE   (add --game NAME for one game only)"]
    where = {"core": "you, every game", "system": "you", "retroarch": "RetroArch", "insert-coin": "Insert Coin"}
    for _k, title, group in o.groups():
        lines += ["", title]
        for x in group:
            v = o.value(x.key); src = o.source(x.key)
            if src == "retroarch" and v == x.default: src = "default"   # RetroArch's file lists every option
            tag = f"   [set by {where[src]}]" if src in where else ""
            lines.append(f"  {x.key} = {v}{tag}")
            text = x.desc + (f". {x.info}" if x.info else "")
            lines += textwrap.wrap(text, 100, initial_indent="      ", subsequent_indent="      ")
            lines += textwrap.wrap(f"Choices: {choices(x)}  (default {x.default})", 100,
                                   initial_indent="      ", subsequent_indent="        ")
    for sysname, vals in s["systems"].items():
        if vals: lines += ["", f"Set for {system_name(sysname)} games only:"] + [f"  {k} = {v}" for k, v in vals.items()]
    for g, vals in s["games"].items():
        if vals: lines += ["", f"Set for {g} only:"] + [f"  {k} = {v}" for k, v in vals.items()]
    return "\n".join(lines), 0


def change(file, pairs, game=None):
    name = CORES[file].name
    got = catalogue(file)
    clearing = all(p.endswith("=") for p in pairs)            # needs no list: always possible
    if not got and not clearing: return unknown(file), 1
    defs = {o.key: o for o in got[0]} if got else {}
    changes = []
    for p in pairs:
        key, _, val = p.partition("=")
        o = defs.get(key)
        if not o and not (clearing and not got):
            return f"{name} has no setting called {key}. See them all with: insert-coin --options {short(file)}", 2
        if val:
            v = next((v for v, lb in o.values if val in (v, lb)), None) or \
                next((v for v, lb in o.values if val.lower() in (v.lower(), lb.lower())), None)
            if v is None: return f"{key} can't be {val}. Choices: {choices(o)}", 2
            val = v
        changes.append((key, val))
    base = f"{folder()}/{safe(name)}"
    w = Options(name, None, writable=True, folder=folder())
    if game:
        path = f"{base}/games/{safe(game)}.json"; vals = read_values(path)
        for k, v in changes:
            if v: vals[k] = v
            else: vals.pop(k, None)
        w.save(path, vals); who = f"{game} only"
    else:
        path = f"{base}/{safe(name)}.json"; vals = read_values(path)
        for k, v in changes:
            if v: vals[k] = v
            else: vals.pop(k, None)
        w.save(path, vals)
        for p in glob.glob(f"{base}/*.json"):              # a system's own choice would hide it: dropped
            if os.path.basename(p) in (f"{safe(name)}.json", "available.json"): continue
            sv = read_values(p); keep = {k: v for k, v in sv.items() if k not in dict(changes)}
            if keep != sv: w.save(p, keep)
        who = f"every {name} game"
    lines = [f"{k} = {v}" if v else f"{k}: back to the default" for k, v in changes]
    lines.append(f"For {who}. It takes effect the next time a game starts.")
    return "\n".join(lines), 0


def main(words, game=None):
    """words: what followed --options. Returns the exit code."""
    if not words:
        if game: print("insert-coin: --game goes with a setting: insert-coin --options CORE KEY=VALUE --game NAME", file=sys.stderr); return 2
        print(listing()); return 0
    file = find(words[0])
    if not file:
        print(f"insert-coin: no emulator called {words[0]}. See them with: insert-coin --options", file=sys.stderr); return 2
    bad = [w for w in words[1:] if "=" not in w]
    if bad: print(f"insert-coin: {bad[0]} isn't KEY=VALUE", file=sys.stderr); return 2
    if game and not words[1:]:
        print("insert-coin: --game goes with a setting: insert-coin --options CORE KEY=VALUE --game NAME", file=sys.stderr); return 2
    text, code = show(file) if not words[1:] else change(file, words[1:], game)
    print(text, file=sys.stdout if code == 0 else sys.stderr); return code
