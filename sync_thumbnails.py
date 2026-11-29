#!/usr/bin/env python3
"""Download missing thumbnails (box art, snaps, titles) for every RetroArch playlist,
and for the games in Insert Coin's own library (library.json: e.g. games added by --scan --add).
New pictures go into Insert Coin's own art folder (~/.local/share/insert-coin/thumbnails/); a game
counts as having a picture when either that folder or RetroArch's has it.

Usage:  python3 sync_thumbnails.py --dry     # show what would be downloaded, per system
        python3 sync_thumbnails.py           # download (the table, then a progress line and the result)
        python3 sync_thumbnails.py --quiet   # download without the table (insert-coin --art uses this)

Looks up each playlist entry's label on thumbnails.libretro.com: exact name first,
then a fuzzy match ignoring (tags)/[tags]/punctuation, preferring the same region.
Only fills in missing images; never overwrites existing ones. MAME* playlists use
the shared "MAME" thumbnail folder, like RetroArch does.

When thumbnails.libretro.com doesn't answer with its file lists (it returned empty pages and 404s on
2026-11-25), the same pictures come from the libretro-thumbnails repositories on GitHub
(https://github.com/libretro-thumbnails), which the server is built from: one request per system for the
file list (GitHub allows 60 an hour without an account), the pictures from raw.githubusercontent.com.
"""
import json, os, re, sys, glob, html, urllib.parse, urllib.request, concurrent.futures as cf
import threading, time
from paths import LIBRARY, RA, RA_THUMBNAILS, THUMBNAILS, THUMB_SYNC_CACHE as S
BASE = "https://thumbnails.libretro.com"; TYPES = ["Named_Boxarts", "Named_Snaps", "Named_Titles"]
GH_API = "https://api.github.com/repos/libretro-thumbnails/{repo}/git/trees/master?recursive=1"
GH_TREE = "https://api.github.com/repos/libretro-thumbnails/{repo}/git/trees/{sha}"   # one folder, not recursive
GH_RAW = "https://raw.githubusercontent.com/libretro-thumbnails/{repo}/master/{t}/{name}.png"
SOURCE = {}                                           # (system, type) -> "server" or "github": where its pictures come from
DRY = "--dry" in sys.argv; QUIET = "--quiet" in sys.argv and not DRY
os.makedirs(f"{S}/idx", exist_ok=True)
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "retroarch-thumb-sync"})
    with urllib.request.urlopen(req, timeout=60) as r: return r.read()
def sanitize(s): return re.sub(r'[&*/:`<>?\\|"]', "_", s)
def key(s):
    s = s.lower().replace("_", " ")
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    s = re.sub(r"\bthe\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)
def load(path):
    with open(path, encoding="utf-8") as f: return json.load(f)
def save(path, data):
    """Written whole or not at all (another run, or a thread, may be reading it)."""
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f)
    os.replace(tmp, path)
UNIT = {"K": 1e3, "M": 1e6, "G": 1e9}
INDEXES = {}                                          # (system, type) -> its file list, read once per run
SERVER = {"ok": 0, "fails": 0}                        # how the art server has answered this run
SERVER_GIVE_UP = 3                                    # failures with no success: use GitHub for the rest
GH_TRIES, GH_FAILED = 3, set()                        # tries per GitHub list; repositories that failed this run
GH_WAIT = 5                                           # seconds before the 2nd try, twice that before the 3rd
LISTS_MISSING = set()                                 # systems whose picture lists couldn't be had this run
MISSING_FILE = f"{S}/lists-missing.json"              # ...told to Insert Coin, which names them after a download
def index(system, t):
    if (system, t) not in INDEXES: INDEXES[(system, t)] = read_index(system, t)
    return INDEXES[(system, t)]
def read_index(system, t):
    cache = f"{S}/idx/{sanitize(system)}__{t}.json"
    if os.path.exists(cache):
        got = load(cache); age = time.time() - os.path.getmtime(cache)
        files = got["files"] if isinstance(got, dict) and "files" in got else got   # a flat list: saved before 0.8.3
        # nothing there: ask again tomorrow; an empty list saved before 1.0.0-rc.2 may have been a GitHub error: ask now
        trusted = files or (isinstance(got, dict) and got.get("checked"))
        if trusted and age < (7 if files else 1) * 86400:
            SOURCE[(system, t)] = got["source"] if isinstance(got, dict) and "source" in got else "server"; return files
    out = {}
    if SERVER["fails"] < SERVER_GIVE_UP or SERVER["ok"]:              # not asked again once it clearly isn't answering
        try:
            page = get(f"{BASE}/{urllib.parse.quote(system)}/{t}/").decode("utf-8", "replace")
            for href, size in re.findall(r'<a href="([^"?/][^"]*\.png)">.*?</a></td><td[^>]*>[^<]*</td><td[^>]*>\s*([\d.]+[KMG]?)', page):
                name = html.unescape(urllib.parse.unquote(href))[:-4]
                out[name] = float(size[:-1]) * UNIT[size[-1]] if size[-1] in UNIT else float(size)
        except Exception: pass
        SERVER["ok" if out else "fails"] += 1
    source = "server"
    if not out:                                       # the server didn't answer: GitHub has the same pictures
        out, source = github_index(system, t), "github"
        if out is None:                               # it failed: don't save that as "none"
            SOURCE[(system, t)] = source; LISTS_MISSING.add(system); return {}
    SOURCE[(system, t)] = source
    save(cache, {"source": source, "files": out, "checked": True})
    return out
def github_index(system, t):
    """{picture name: bytes} for one system and type from the libretro-thumbnails repository on GitHub (the whole
    repository's file list is fetched once and cached)."""
    repo = system.replace(" ", "_")
    cache = f"{S}/idx/github__{sanitize(repo)}.json"
    if os.path.exists(cache) and time.time() - os.path.getmtime(cache) < 7 * 86400: tree = load(cache)
    else:
        if repo in GH_FAILED: return None
        tree, err = github_tree(repo)
        if tree is None:
            GH_FAILED.add(repo)
            print(f"  couldn't get the box-art list for {system} from GitHub ({err}); it's asked again next time", flush=True)
            return None                              # not "nothing there": nothing is saved, so the next run asks again
        save(cache, tree)
    return {p[len(t) + 1:-4]: size for p, size in tree if p.startswith(t + "/")}
def github_tree(repo):
    """([[path, bytes], ...] of the repository's pictures, None) or (None, the error). GitHub sometimes answers 500
    while it builds the whole list of a big repository (FBNeo, MAME: 30,000 files and more), so the whole list is
    tried GH_TRIES times, waiting a little longer each time; then each picture folder is asked for on its own (a
    third of the size each, which GitHub sends more readily: 4 requests instead of 1, only when needed)."""
    q = urllib.parse.quote(repo)
    def pics(entries, folder=""):
        return [[folder + x["path"], x.get("size", 0)] for x in entries if x.get("type") == "blob" and x["path"].endswith(".png")]
    err = None
    for attempt in range(GH_TRIES):
        try: return pics(json.loads(get(GH_API.format(repo=q)))["tree"]), None
        except Exception as e:
            err = e
            if attempt + 1 < GH_TRIES: time.sleep(GH_WAIT * (attempt + 1))
    try:                                             # the folders one by one
        top = {x["path"]: x.get("sha") for x in json.loads(get(GH_TREE.format(repo=q, sha="master")))["tree"]
               if x.get("type") == "tree"}                                 # the folders (and their ids)
        out = []
        for t in TYPES:
            if top.get(t): out += pics(json.loads(get(GH_TREE.format(repo=q, sha=top[t])))["tree"], t + "/")
        if out: return out, None
    except Exception as e: err = e
    return None, err
def picture_url(system, t, name):
    if SOURCE.get((system, t)) == "github":
        return GH_RAW.format(repo=urllib.parse.quote(system.replace(" ", "_")), t=t, name=urllib.parse.quote(name))
    return f"{BASE}/{urllib.parse.quote(system)}/{t}/{urllib.parse.quote(name)}.png"
BAD = re.compile(r"\((?:[^)]*\b(?:Demo|Beta|Proto|Sample|Kiosk|Hack|Pirate)\b[^)]*)\)", re.I)
def rank(n, label=""):
    lab = re.search(r"\b(USA|World|Europe|Japan|Brazil|Korea|Asia)\b", label)
    order = ([lab.group(1)] if lab else []) + ["USA", "World", "Europe", "Japan"]
    for i, r in enumerate(order):
        if re.search(rf"\([^)]*\b{r}\b", n): return (bool(BAD.search(n)), i, len(n))
    return (bool(BAD.search(n)), 9, len(n))
def games():
    """(playlist, label) of every game: RetroArch's playlists, then Insert Coin's own library (each once)."""
    seen = set()
    def once(db, label):
        if label and (db, label) not in seen: seen.add((db, label)); return [(db, label)]
        return []
    out = []
    for pl in sorted(glob.glob(f"{RA}/playlists/*.lpl")):
        for it in load(pl)["items"]:
            out += once((it.get("db_name") or os.path.basename(pl))[:-4], it.get("label"))
    try:
        with open(LIBRARY, encoding="utf-8") as f: lib = json.load(f)
        for sy in lib.get("systems", []):
            for g in sy.get("games", []): out += once((g.get("db") or sy["name"] + ".lpl")[:-4], g.get("label"))
    except (OSError, ValueError): pass                        # no library of its own (yet)
    return out
GAMES = games()
SYSTEMS = sorted({"MAME" if db.startswith("MAME") else db for db, _ in GAMES})
def look_up(system):
    for t in TYPES: index(system, t)
    return system
# every system's file lists first, several at a time (the first time they are downloaded: the slow part)
with cf.ThreadPoolExecutor(6) as ex:
    for n, system in enumerate(ex.map(look_up, SYSTEMS), 1):
        print(f"Looking up box art: {n} of {len(SYSTEMS)} systems ({system})", flush=True)
save(MISSING_FILE, sorted(LISTS_MISSING))            # this run's answer: [] when every list came
if SERVER["fails"] and not SERVER["ok"] and not QUIET:
    print("(the art server didn't send its lists: they came from the libretro-thumbnails repositories on GitHub)")
jobs = []; queued = set(); stats = {}
for db, label in GAMES:
    it = {"label": label}
    system = "MAME" if db.startswith("MAME") else db
    st = stats.setdefault(system, {"have": 0, "exact": 0, "fuzzy": 0, "none": 0, "bytes": 0})
    for t in TYPES:
        idx = index(system, t)
        if f"_k_{system}_{t}" not in globals():
            km = {}
            for n in idx: km.setdefault(key(n), []).append(n)
            globals()[f"_k_{system}_{t}"] = km
        km = globals()[f"_k_{system}_{t}"]
        rel = f"{system}/{t}/{sanitize(it['label'])}.png"
        local = f"{THUMBNAILS}/{rel}"                          # new pictures go to Insert Coin's own art folder
        if os.path.exists(local) or os.path.exists(f"{RA_THUMBNAILS}/{rel}"): st["have"] += 1; continue
        src = sanitize(it["label"])
        if src in idx: st["exact"] += 1
        elif km.get(key(it["label"])): src = sorted(km[key(it["label"])], key=lambda n: rank(n, it["label"]))[0]; st["fuzzy"] += 1
        else: st["none"] += 1; continue
        if local in queued: continue
        queued.add(local); st["bytes"] += idx[src]; jobs.append((picture_url(system, t, src), local))
for k, v in (() if QUIET else stats.items()): print(f"{k:50} have {v['have']:5}  exact {v['exact']:5}  fuzzy {v['fuzzy']:5}  not-on-server {v['none']:5}  ~{v['bytes']/1e6:.0f} MB")
if not QUIET: print("TOTAL downloads:", len(jobs), f"~{sum(v['bytes'] for v in stats.values())/1e6:.0f} MB")
if DRY: sys.exit()
def dl(j):
    url, local = j
    try:
        data = get(url); os.makedirs(os.path.dirname(local), exist_ok=True)
        if not data.startswith(b"\x89PNG") and len(data) < 400 and data.strip().endswith(b".png") and "githubusercontent" in url:
            target = data.decode("utf-8", "replace").strip()           # a link in the repository: the same picture
            data = get(urllib.parse.urljoin(url, urllib.parse.quote(target)))
        if not data.startswith((b"\x89PNG", b"\xff\xd8\xff")): return "notpng"   # a few repository pictures are JPEGs
        tmp = local + ".part"
        with open(tmp, "wb") as f: f.write(data)
        os.replace(tmp, local); return "ok"
    except Exception as e: return "err"
res = {}
tty = sys.stdout.isatty()
with cf.ThreadPoolExecutor(6) as ex:
    for i, r in enumerate(ex.map(dl, jobs), 1):
        res[r] = res.get(r, 0) + 1
        if tty: print(f"\r  {i:,} of {len(jobs):,} pictures...", end="", flush=True)
        elif i % 500 == 0: print(f"  {i:,} of {len(jobs):,} pictures", flush=True)   # a log: a line now and then
if tty and jobs: print("\r" + " " * 40 + "\r", end="")
def pictures(n): return f"{n:,} picture" + ("" if n == 1 else "s")
lines = [f"Downloaded {pictures(res.get('ok', 0))}." if jobs else "Nothing to download: every game the server has pictures for has them."]
if res.get("notpng"): lines.append(f"{pictures(res['notpng'])} couldn't be used (the server sent something that isn't a picture).")
if res.get("err"): lines.append(f"{pictures(res['err'])} couldn't be downloaded (no answer or an error); they're tried again next time.")
print(" ".join(lines))
