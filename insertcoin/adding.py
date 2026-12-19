"""Adding the games the scanner found (step 4b): each one is test-started first, and only games that start are
added to Insert Coin's own library (library.json). RetroArch's playlists are not changed.

A test start runs the game in the built-in player with no window, sound, saves or controllers, for 60 seconds of
game time (a few seconds of real time), pressing Start, A and B along the way. It passes if any frame it looks at
shows something: games without box art, or with a dark title screen, still count. It fails only if the game
can't be loaded, the player stops with an error, or the screen stays black the whole time (twice: some cores
fill the console's memory with random values at power-on, and a few games start only some of the time).

FBNeo is a special case: it "starts" an arcade set with files missing and shows its own error screen, so a
set it says files are required for fails too. Games added by an earlier run are tested again when these rules
change, and taken out of the library again if they now fail (their files stay where they are).

A library built from scratch (no games in it yet, e.g. on a computer without RetroArch) takes the console games
the databases recognise by their checksum straight in, without a test start: they are known, good dumps. Arcade
sets (a set may lack files) and games known only by their file type are still test-started.

Games that fail are never deleted: they are listed, with the reason, in scan-not-added.json. Games whose core
the built-in player can't run are listed there as "not tested" (none since 0.8, when N64 joined). Results are kept by file
size and time (and the cores tried), so running it again only tests what is new or changed. With retry, the
games left out for a black screen are started again, up to RETRY_STARTS times each, and added if one start
shows something."""
import copy, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from paths import APPDIR, CACHE, CORES_DIR, HERE, LIBRARY, RA, SYSTEM
from insertcoin import procs
from insertcoin.coreinstall import own_core
from insertcoin.cores import DEFAULT_CORE, core_file, core_short, is_builtin, file as core_named
from insertcoin.logs import log
from insertcoin.names import split_archive
from insertcoin.ownlib import import_retroarch, new_library, save
from insertcoin.retroarch import read_json

VERSION = 1
RULES = 2               # how test starts are judged; results judged by older rules are tested again (2: FBNeo's missing files)
NOT_ADDED = f"{APPDIR}/scan-not-added.json"
RESULTS = f"{CACHE}/test-starts.json"                                   # path -> size, time, core, result
FRAMES = 3600                                                           # 60 seconds of game time
PRESSES = ("start@300-306", "a@900-906", "b@1500-1506", "start@2100-2106", "a@2700-2706", "b@3300-3306")
TIMEOUT = 180                                                           # seconds of real time for one test start
RETRY_STARTS = 6                                                        # starts per core for a black-screen game, with retry
CHECKPOINT = 120                                                        # seconds: games that passed so far are saved this often
# arcade sets: the playlist's own core first, then the other arcade cores (a set may only run in one of them)
ARCADE_CORES = {"MAME 2003-Plus": (core_named("mame2003_plus"), core_named("mame2003"), core_named("fbneo"),
                                   core_named("fbalpha2012_cps3")),
                "FBNeo - Arcade Games": (core_named("fbneo"), core_named("mame2003_plus"), core_named("mame2003"),
                                         core_named("fbalpha2012_cps3"))}   # CPS-3: older CPS-3 sets FBNeo can't load
# consoles: a second core tried when the playlist's own can't start a game (BlastEm can't read some interleaved
# .smd files; PicoDrive can, and plays Mega Drive games too; some Super Nintendo betas start only in Snes9x)
SECOND_CORES = {"Sega - Mega Drive - Genesis": (core_named("picodrive"),),
                "Nintendo - Super Nintendo Entertainment System": (core_named("snes9x"),)}


UNFIXABLE = ("could not be loaded", "missing ROM files")   # reasons only better copies of the files can change

def candidates(report):
    """The games worth adding, from a scan report: the new ones and those known by file type (not copies, BIOS
    files or unknown files). [(system, path, label)]"""
    out = []
    for sy, s in sorted(report["systems"].items()):
        for x in s["new"] + s["by_type"]:
            archive, inner = split_archive(x["path"])
            label = x.get("name") or os.path.splitext(os.path.basename(inner or archive))[0]
            out.append((sy, x["path"], label))
    return out


def core_folder(f=None):
    """Where cores are looked for: RetroArch's folder where it has the core (or any, with no file named), else
    Insert Coin's own (a computer without RetroArch)."""
    ra = f"{RA}/cores"
    return ra if (os.path.exists(f"{ra}/{f}") if f else os.path.isdir(ra)) else CORES_DIR


def cores_to_try(system, defaults):
    """The cores a game of this playlist is tried with, in order: full paths."""
    d = defaults.get(system) or (f"{core_folder(DEFAULT_CORE[system])}/{DEFAULT_CORE[system]}" if system in DEFAULT_CORE else None)
    files = ARCADE_CORES.get(system) or (((core_file(d),) if d else ()) + SECOND_CORES.get(system, ()))
    folder = os.path.dirname(d) if d else core_folder()
    return [f"{folder}/{f}" if os.path.exists(f"{folder}/{f}") or not d else f"{core_folder(f)}/{f}" for f in files]


def same_tries(result, now):
    """Is a test result still good for the cores tried now? The same list, or (for a game that started) the same
    cores up to the one that started it, so a core added at the end doesn't test every game again."""
    if result.get("tries") == now: return True
    core, before = result.get("core"), result.get("tries") or []
    if not result.get("passed") or core not in now or core not in before: return False
    i = now.index(core)
    return before[:i + 1] == now[:i + 1]


FBNEO = core_named("fbneo")
_fbneo_sets = None


def fbneo_sets():
    """The set names FBNeo's database knows (RetroArch's copy and Insert Coin's). FBNeo loads a set only by a name it
    knows; for any other it draws its own 'Romset is unknown' screen, which a test start would take for a game."""
    global _fbneo_sets
    if _fbneo_sets is None:
        from insertcoin.databases import rdb_paths
        from insertcoin.meta import _rdb_load
        _fbneo_sets = {(r.get("rom_name") or "").lower()[:-4] for p in rdb_paths("FBNeo - Arcade Games")
                       for r in _rdb_load(p) if (r.get("rom_name") or "").lower().endswith(".zip")}
    return _fbneo_sets


def fbneo_unknown(path):
    """An arcade zip whose set name FBNeo doesn't know (only when its database is there to ask)."""
    archive, inner = split_archive(path)
    if inner or not archive.lower().endswith(".zip"): return False
    known = fbneo_sets()
    return bool(known) and os.path.splitext(os.path.basename(archive))[0].lower() not in known


def false_pass(result, path):
    """A start that 'passed' on FBNeo's own error screen (a set FBNeo doesn't know): to be tested again."""
    return bool(result.get("passed") and core_file(result.get("core") or "") == FBNEO and fbneo_unknown(path))


def recognised(report):
    """Console games the databases know by their checksum (not arcade sets): paths. Interleaved .smd files are left
    out: a good checksum doesn't say the usual core can read the file (BlastEm shows some only as a black screen,
    then stops with an error), so they are test-started like any other game, and PicoDrive tried when needed."""
    return {x["path"] for sy, s in report["systems"].items() if sy not in ARCADE_CORES for x in s["new"]
            if x.get("name") and not needs_testing(x["path"])}


def needs_testing(path):
    """A file that always gets a test start, even when the databases know it: an interleaved .smd file."""
    outer, inner = split_archive(path)
    return (inner or outer).lower().endswith(".smd")


def test_start(core, rom, env):
    """Start one game in the built-in player's test mode. Returns (passed, why)."""
    cmd = [sys.executable, f"{HERE}/engine.py", core, rom, "--probe", "--frames", str(FRAMES)]
    for p in PRESSES: cmd += ["--press", p]
    try: r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=TIMEOUT,
                            encoding="utf-8", errors="replace")    # cores may print in Windows' own code page
    except subprocess.TimeoutExpired: return False, f"did not finish within {TIMEOUT} s"
    out = r.stdout + r.stderr
    lit = next((ln for ln in out.splitlines() if "Probe: " in ln), "")
    if procs.crashed(r.returncode): return False, f"crashed ({procs.crash_text(r.returncode)})"
    # FBNeo still "starts" a set with files missing: it shows its own error screen, and logs "... is required"
    if any("[FBNeo]" in ln and "is required" in ln for ln in out.splitlines()):
        return False, "missing ROM files: FBNeo says some of the set's files are required"
    if r.returncode or not lit:
        err = next((ln for ln in out.splitlines() if ln.startswith("[ERROR]")), "") or out.strip()[-200:]
        return False, ("could not be loaded: " if "load" in err.lower() or "not found" in err.lower() else
                       "stopped with an error: ") + err.replace("[ERROR] ", "")[:200]
    n = int(lit.split("Probe: ", 1)[1].split()[0])
    return (True, "started") if n else (False, "black screen for 60 seconds")


def sandbox():
    """A throwaway place for the test starts: own save, BIOS (a copy) and settings folders."""
    tmp = tempfile.mkdtemp(prefix="insert-coin-test-starts-")
    shutil.copytree(SYSTEM, f"{tmp}/system", symlinks=True) if os.path.isdir(SYSTEM) else os.makedirs(f"{tmp}/system")
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", INSERT_COIN_SAVES=f"{tmp}/saves",
               INSERT_COIN_SYSTEM=f"{tmp}/system", INSERT_COIN_CONFIG=f"{tmp}/config")
    return tmp, env


def stamp(path):
    """A file's size and time: a test result stands while they stay the same."""
    try: st = os.stat(split_archive(path)[0]); return [st.st_size, int(st.st_mtime)]
    except OSError: return None


UNFILLED = re.compile(r"%[-+ #0-9.]*l{0,2}[sdiuxXc]")   # a core's message whose values weren't filled in (before 1.0.1)


def still_good(k, sy, path, defaults):
    """Does an earlier test result stand? Same file, same cores tried, same rules, and a readable reason (results
    from before 1.0.1 may give it as the core's raw '%s' text: those are tested again to get the real one)."""
    return bool(k and k.get("file") == stamp(path) and same_tries(k, cores_to_try(sy, defaults)) and k.get("rules") == RULES
                and not false_pass(k, path) and not UNFILLED.search(k.get("why") or ""))


def judged(report):
    """The report's games that aren't in the library: [(system, path, earlier result that still stands or None)]."""
    doc = read_json(LIBRARY) if os.path.exists(LIBRARY) else None
    systems = doc.get("systems", []) if isinstance(doc, dict) else []
    have = {g["path"] for s in systems for g in s.get("games", [])}
    defaults = {s["name"]: s.get("default_core") for s in systems}
    old = read_json(RESULTS) or {}
    known = old.get("games", {}) if old.get("version") == VERSION else {}
    return [(sy, path, known[path] if still_good(known.get(path), sy, path, defaults) else None)
            for sy, path, _ in candidates(report) if path not in have]


def stands(k, path):
    """For a game an earlier run put in the library: does its result still stand? Same file, same rules, not one of
    FBNeo's false passes, and not a file that went in untested but always needs a test start (an .smd file a first
    setup trusted before 1.2: some of those stay black in the usual core)."""
    return bool(k and k.get("file") == stamp(path) and k.get("rules") == RULES and not false_pass(k, path)
                and not (k.get("trusted") and needs_testing(path)))


def rechecks():
    """How many games already in the library a run would test-start again (see stands): only those a run added."""
    doc = read_json(LIBRARY) if os.path.exists(LIBRARY) else None
    if not isinstance(doc, dict): return 0
    old = read_json(RESULTS) or {}
    known = old.get("games", {}) if old.get("version") == VERSION else {}
    return sum(1 for s in doc.get("systems", []) for g in s.get("games", [])
               if g.get("added") and not stands(known.get(g["path"]), g["path"]))


def untested(report):
    """How many of the report's games a run would really test-start now: those not in the library whose earlier
    result doesn't stand. A game that failed before, with nothing changed since, isn't counted."""
    return sum(1 for _sy, _p, k in judged(report) if k is None)


def tried_before(report):
    """{system: n}: the report's new games that failed a test start before, with nothing changed since (so the
    scan's 'new' and 'by type' columns don't look like games still waiting to be added)."""
    out = {}
    for sy, _p, k in judged(report):
        if k is not None and not k.get("passed"): out[sy] = out.get(sy, 0) + 1
    return out


def tried_note(report):
    """A line for the scan summary about the games tried before, or ''."""
    try: t = tried_before(report)
    except (OSError, ValueError, AttributeError, TypeError): return ""
    if not t: return ""
    from insertcoin.systems import FRIENDLY
    n = sum(t.values())
    each = ", ".join(f"{FRIENDLY.get(sy, (sy,))[0]} {k:,}" for sy, k in sorted(t.items(), key=lambda x: -x[1]))
    return (f"{n:,} of the new games were test-started before and didn't start: {each}.\n"
            f"Nothing about them has changed, so they aren't tried again. Why each one didn't start:\n  {NOT_ADDED}")


def add_found(report, starter=test_start, workers=None, progress=None, retry=False, trust=False, saved=None):
    """Test-start every candidate in the report, add those that start to library.json, list the rest. With retry,
    games left out earlier for a black screen get up to RETRY_STARTS starts per core. trust = recognised console
    games go straight in even though the library has games (the setup that made it is adding another folder).
    Every CHECKPOINT seconds the games that passed so far go into library.json (and the results into the cache),
    so a long run shows its games as it goes and one cut short (a restart) carries on from there; saved(n) is
    then told how many have been added so far.
    Returns a summary: {"added": {system: n}, "not_added": [...], "tested": n, "retried": n, "backup": path or None}."""
    t0 = time.time()
    if not os.path.exists(LIBRARY):
        import_retroarch() if os.path.isdir(f"{RA}/playlists") else new_library()
    doc = read_json(LIBRARY)
    if not isinstance(doc, dict) or not isinstance(doc.get("systems"), list):
        raise ValueError(f"{LIBRARY} couldn't be read: nothing was added")
    # a library built from scratch: recognised console games go straight in (see the top of this file)
    trusted = recognised(report) if trust or not any(s.get("games") for s in doc["systems"]) else set()
    defaults = {s["name"]: s.get("default_core") for s in doc["systems"]}
    have = {g["path"] for s in doc["systems"] for g in s.get("games", [])}
    todo = [c for c in candidates(report) if c[1] not in have]
    earlier = [(s["name"], g["path"], g["label"]) for s in doc["systems"] for g in s.get("games", []) if g.get("added")]

    old = read_json(RESULTS) or {}
    known = old.get("games", {}) if old.get("version") == VERSION else {}

    def was_black(k):                                # left out because a core showed only a black screen
        return not k["passed"] and (k.get("black") or k.get("why", "").startswith("black"))
    results, jobs, retried = {}, [], set()
    for sy, path, label in todo:
        if still_good(known.get(path), sy, path, defaults) and not (retry and was_black(known[path])): results[path] = known[path]
        else:
            jobs.append((sy, path, label))
            if retry and still_good(known.get(path), sy, path, defaults): retried.add(path)
    recheck = [g for g in earlier if not stands(known.get(g[1]), g[1])]   # added by an earlier run: see stands
    jobs += recheck

    tmp, env = sandbox() if jobs else (None, None)
    def run(job):
        sy, path, label = job
        tries = cores_to_try(sy, defaults)
        if path in trusted and tries:
            return path, {"file": stamp(path), "tries": tries, "rules": RULES, "passed": True, "core": tries[0],
                          "why": "recognised by its checksum (not test-started)", "trusted": True}
        if not tries or not is_builtin(tries[0]):
            return path, {"file": stamp(path), "tries": tries, "rules": RULES, "passed": False, "core": tries[0] if tries else None,
                          "why": "not tested: the built-in player can't run this system's core yet"}
        why, first, tried, black = "no core for this system", None, [], False
        starts = RETRY_STARTS if path in retried else 2       # some cores start with random memory: black isn't final
        for core in tries:
            if not os.path.exists(own_core(core)): why = f"core not installed: {core_file(core)}"; continue
            if core_file(core) == FBNEO and fbneo_unknown(path):
                why = "not a set FBNeo knows"; tried.append("fbneo"); first = first or why; continue
            ok, why = starter(own_core(core), path, env)
            for _ in range(starts - 1):
                if ok or not why.startswith("black"): break
                black = True
                ok, why = starter(own_core(core), path, env)
            if ok: return path, {"file": stamp(path), "tries": tries, "rules": RULES, "passed": True, "core": core}
            black = black or why.startswith("black")
            tried.append(core_short(core))
            first = first or why                              # the reason its own core gave is the one that matters
        if first and len(tried) > 1: why = f"{first} (also tried: {', '.join(tried[1:])})"
        return path, {"file": stamp(path), "tries": tries, "rules": RULES, "passed": False, "core": tries[0], "why": why,
                      "black": black}
    def build(done):
        """The library with the results so far: (library, added, taken_out, not_added). Always built from the
        library as it was read, so it can be built again when more results are in."""
        new = copy.deepcopy(doc)
        added, not_added, taken_out, moved = {}, [], {}, {}
        by_name = {s["name"]: s for s in new["systems"]}
        for sy, path, label in recheck:              # added earlier, but don't pass now: out of the library again
            res = done.get(path)
            if not res: continue
            s = by_name[sy]
            if res["passed"]:                        # still in, with the core that started it (it may have changed)
                for g in s["games"]:
                    if g["path"] == path and g.get("added"):
                        core = None if res["core"] == s.get("default_core") else res["core"]
                        if g.get("core") != core: g["core"] = core; moved[sy] = moved.get(sy, 0) + 1
                continue
            s["games"] = [g for g in s["games"] if not (g["path"] == path and g.get("added"))]
            not_added.append({"system": sy, "path": path, "name": label, "core": res.get("core"), "why": res["why"]})
            taken_out[sy] = taken_out.get(sy, 0) + 1
        for sy, path, label in todo:
            res = done.get(path)
            if not res: continue                     # not tested yet (a checkpoint)
            if not res["passed"]:
                not_added.append({"system": sy, "path": path, "name": label, "core": res.get("core"), "why": res["why"]})
                continue
            s = by_name.get(sy)
            if s is None:
                s = by_name[sy] = {"name": sy, "default_core": (cores_to_try(sy, defaults) or [None])[0], "games": []}
                new["systems"].append(s)
            core = res["core"]
            s["games"].append({"label": label, "path": path,
                               "core": None if core == s.get("default_core") else core, "db": f"{sy}.lpl",
                               "added": time.strftime("scan %Y-%m-%d")})
            added[sy] = added.get(sy, 0) + 1
        return new, added, taken_out, not_added, moved

    backup = None
    def commit(done):
        """Save the results so far: the cache, and the library if anything changed. -> (added, taken_out, not_added,
        moved)"""
        nonlocal backup
        known.update(done)
        save(RESULTS, {"version": VERSION, "games": known})
        new, added, taken_out, not_added, moved = build(done)
        if added or taken_out or moved:
            if not backup:                           # once, of the library as it was before this run
                backup = f"{LIBRARY}.pre-scan-{time.strftime('%Y-%m-%d-%H%M%S')}"
                shutil.copy2(LIBRARY, backup)
            save(LIBRARY, new)
        return added, taken_out, not_added, moved

    last = time.time()
    try:
        with ThreadPoolExecutor(workers or max(1, (os.cpu_count() or 2) - 1)) as pool:
            for n, job in enumerate(as_completed([pool.submit(run, j) for j in jobs]), 1):
                path, res = job.result()
                results[path] = res
                if progress: progress(n, len(jobs))
                if n < len(jobs) and time.time() - last >= CHECKPOINT:
                    last = time.time()
                    so_far = commit(results)[0]
                    log.info("Scan: tested %d of %d so far; %d added to the library so far", n, len(jobs), sum(so_far.values()))
                    if saved: saved(sum(so_far.values()))
    finally:
        if tmp: shutil.rmtree(tmp, ignore_errors=True)
    added, taken_out, not_added, moved = commit(results)
    save(NOT_ADDED, {"version": VERSION, "updated": round(time.time()),
                     "about": "Games the scanner found that were not added, and why. Nothing here was deleted.",
                     "games": not_added})
    log.info("Scan: tested %d new games (%d now, %.0f s); added %d; taken out %d; another core %d; not added %d%s",
             len(todo), len(jobs), time.time() - t0, sum(added.values()), sum(taken_out.values()), sum(moved.values()),
             len(not_added),
             f"; backup {backup}" if backup else "")
    trusted_n = sum(1 for _, p, _ in todo if results[p].get("trusted"))
    return {"added": added, "taken_out": taken_out, "moved": moved, "not_added": not_added, "tested": len(todo) + len(recheck) - trusted_n,
            "started_now": len([j for j in jobs if j[1] not in trusted]), "retried": len(retried), "backup": backup,
            "recognised": trusted_n}


def summary(result):
    from insertcoin.systems import FRIENDLY
    name = lambda sy: FRIENDLY.get(sy, (sy,))[0]
    n = result['tested']
    now = result["started_now"]
    lines = [f"Test-started {n:,} game{'' if n == 1 else 's'}" +
             (f" ({now:,} now, the rest from earlier runs)." if now != n else ".")]
    if result.get("recognised"):
        lines.append(f"{result['recognised']:,} console games recognised by their checksum went straight in (a new library).")
    if result.get("retried"):
        lines.append(f"{result['retried']:,} of them had shown a black screen before and got up to {RETRY_STARTS} starts each.")
    if result["added"]:
        lines += ["", "Added to Insert Coin's library (B menu > Library: Insert Coin):"]
        lines += [f"  {name(sy)}: {n:,}" for sy, n in sorted(result["added"].items(), key=lambda x: name(x[0]))]
    else:
        lines += ["", "Nothing was added."]
    if result.get("taken_out"):
        lines += ["", "Taken out again (added by an earlier run, but they don't pass today's test start):"]
        lines += [f"  {name(sy)}: {n:,}" for sy, n in sorted(result["taken_out"].items(), key=lambda x: name(x[0]))]
    if result.get("moved"):
        lines += ["", "Now open with another emulator (theirs couldn't show them; the one that can was tested):"]
        lines += [f"  {name(sy)}: {n:,}" for sy, n in sorted(result["moved"].items(), key=lambda x: name(x[0]))]
    if result["backup"]: lines.append(f"The library before this: {result['backup']}")
    why = {}
    for g in result["not_added"]:
        k = g["why"].split(" (also tried")[0].split(":")[0]; why[k] = why.get(k, 0) + 1
    if result["not_added"]:
        lines += ["", f"Not added: {len(result['not_added']):,} (" + ", ".join(f"{w}: {n}" for w, n in sorted(why.items())) + ")",
                  f"Their list, with the reasons: {NOT_ADDED}"]
        if any(w in why for w in UNFIXABLE):
            lines.append("Insert Coin can't fix games that could not be loaded or have missing ROM files: their files are\n"
                         "damaged, incomplete or made for another version of the emulator. Complete, up-to-date copies would start.")
    if os.path.isdir(f"{RA}/playlists"): lines.append("RetroArch's playlists were not changed.")
    return "\n".join(lines)
