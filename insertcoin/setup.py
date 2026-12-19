"""First-run setup (1.0 step 3): everything a new computer needs, in one go. The pad screens (firstrun.py) and
`insert-coin --setup` in a terminal both use these functions, so they always do the same thing.

1. find the folders that hold game files (the home folder, plugged-in drives and disks under /mnt; on Windows the
   other drive letters), for the player
   to choose from, or let them choose one by hand;
2. get the game databases (--databases), the emulator cores (--cores) and the BIOS folder (--bios, plus any BIOS
   files found in the chosen folders);
3. scan the chosen folders and add the games the databases recognise by checksum (on an empty library);
4. the rest runs in the background (`--finish-setup`): test-starting the games that need it, and box art if the
   player said yes. Its progress is written to setup-status.json, which the app shows and reloads from. The games
   that pass go into the library every few minutes, so they appear while it runs. Only one runs at a time, and one
   cut short (the computer restarted, or the player logged out) carries on at Insert Coin's next start.

Every step can be run again: what is already there is kept."""
import json, os, shutil, subprocess, sys, threading, time
from paths import APPDIR, HERE, HOME, LIBRARY, LOGDIR, slash
from insertcoin import procs
from insertcoin.logs import log

STATUS = f"{LOGDIR}/setup-status.json"          # the background run: phase, progress, result
BACKGROUND_LOG = f"{LOGDIR}/setup-background.log"
MIN_FILES = 5                                   # fewer game files than this in a folder (and below it): not suggested
# the home folder's own everyday folders: never suggested whole when their game files are spread over several of their
# subfolders (on Windows the Documents folder held a games folder beside other emulators' folders: 'Documents' was
# suggested, and choosing it would take in everything else in there too)
EVERYDAY = {"documents", "my documents", "downloads", "desktop", "music", "pictures", "videos"}
SKIP = {"snap", "node_modules", "__pycache__", "site-packages", "venv", "proc", "lost+found"}
ART_MB_PER_PICTURE = 0.13                       # thumbnails.libretro.com pictures average ~130 KB
RESUME_TIMES = 3                                # a run cut short is carried on at most this often in a row
HIDDEN = 0x2 | 0x4                              # Windows: FILE_ATTRIBUTE_HIDDEN | SYSTEM (AppData, for one)


# ---------------------------------------------------------------- 1. where the games are
def game_exts():
    from insertcoin.scanner import DISC_FILES, EXT_SYSTEM, TEXT_TOO
    roms = {e for e, sy in EXT_SYSTEM.items() if sy and e not in TEXT_TOO}         # a system's own file type
    return roms | DISC_FILES, {".zip", ".7z"}                                     # and disc rips (.cue, .chd, .m3u)


def drives():
    """Plugged-in drives (/media/<user>, /run/media/<user>) and disks mounted by hand under /mnt, if readable.
    Windows: the other drive letters on this computer's own disks and plugged-in drives (the system drive's games are
    in the home folder; network drives and CD/DVD drives are left out)."""
    if procs.WINDOWS: return windows_drives()
    user = os.path.basename(HOME)
    out = []
    for base in (f"/media/{user}", f"/run/media/{user}", "/mnt"):
        try: out += sorted(slash(e.path) for e in os.scandir(base) if e.is_dir() and os.access(e.path, os.R_OK | os.X_OK))
        except OSError: pass
    return out


def windows_drives(kind=None, system_too=False):
    import ctypes
    kind = kind or ctypes.windll.kernel32.GetDriveTypeW
    system = os.environ.get("SystemRoot", "C:\\Windows")[:2].upper()                   # "C:"
    out = []
    for d in os.listdrives() if hasattr(os, "listdrives") else []:
        if d[:2].upper() == system and not system_too: continue
        if kind(d) in (2, 3) and os.path.isdir(d): out.append(d.replace("\\", "/"))   # 2 removable, 3 fixed
    return out


def onedrive_folders():
    """Windows: the OneDrive folders. Left out of the search: files there may live only in the cloud, and reading one
    to tell which game it is would download it (the player's choice: games stay on the computer's own disk)."""
    if not procs.WINDOWS: return set()
    out = {os.environ.get(v) for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")}
    try: out |= {e.path for e in os.scandir(HOME) if e.name == "OneDrive" or e.name.startswith("OneDrive - ")}
    except OSError: pass
    return {os.path.normcase(os.path.abspath(p)) for p in out if p}


ONEDRIVE_NOTE = ("Games in OneDrive aren't looked at: move them to a folder outside OneDrive "
                 "(for example C:\\Games) and look again.")


def in_onedrive(path):
    """Windows: is this folder in OneDrive (or OneDrive itself)?"""
    p = os.path.normcase(os.path.abspath(os.path.expanduser(path)))
    return any(p == o or p.startswith(o.rstrip("\\/") + os.sep) for o in onedrive_folders())


def has_onedrive():
    return any(os.path.isdir(o) for o in onedrive_folders())


def left_out(parent, name, onedrive=None):
    """A folder the search skips: hidden (a leading dot; on Windows also the hidden and system marks), tool folders,
    and on Windows OneDrive."""
    if name.startswith(".") or name in SKIP: return True
    if not procs.WINDOWS: return False
    path = os.path.join(parent, name)
    if os.path.normcase(os.path.abspath(path)) in (onedrive_folders() if onedrive is None else onedrive): return True
    try: return bool(os.stat(path, follow_symlinks=False).st_file_attributes & HIDDEN)
    except (OSError, AttributeError): return False


def subfolders(path):
    """The folders in a folder, for choosing one by hand: hidden ones left out, sorted by name."""
    try:
        od = onedrive_folders()
        return sorted((e.name for e in os.scandir(path) if e.is_dir() and not left_out(path, e.name, od)), key=str.lower)
    except OSError: return []


def count_game_files(folder, progress=None):
    """Game files in a folder and below it, by the same rules as find_game_folders."""
    roms, archives = game_exts(); exts = roms | archives
    n = seen = 0; visited = set(); od = onedrive_folders()
    for d, dirs, files in os.walk(folder, followlinks=True):
        real = os.path.realpath(d)
        if real in visited: dirs[:] = []; continue
        visited.add(real)
        dirs[:] = [x for x in dirs if not left_out(d, x, od)]
        seen += 1
        if progress and seen % 500 == 0: progress(seen)
        n += sum(os.path.splitext(f)[1].lower() in exts for f in files)
    return n


def find_game_folders(roots=None, progress=None):
    """[(folder, game files, likely)] to suggest, most files first. In each place looked (the home folder, each drive)
    a folder holding game files is followed down while one subfolder holds nearly all of them, so the suggestion is
    'Documents/My Games', not 'Documents'. likely = has files of a system's own type, or many archives (a folder of only a
    few zips may be anything)."""
    roms, archives = game_exts()
    totals, direct, typed = {}, {}, {}                      # folder -> game files below it / in it / of a system's type
    seen, visited, od = 0, set(), onedrive_folders()
    roots = [slash(r) for r in roots or [HOME] + drives()]
    for root in roots:
        for d, dirs, files in os.walk(root, followlinks=True):        # a linked games folder (another drive) too
            d = slash(d)
            real = os.path.realpath(d)
            if real in visited: dirs[:] = []; continue                 # each folder once (no link loops)
            visited.add(real)
            dirs[:] = [x for x in dirs if not left_out(d, x, od)]
            seen += 1
            if progress and seen % 500 == 0: progress(seen)
            n = t = 0
            for f in files:
                e = os.path.splitext(f)[1].lower()
                if e in roms: n += 1; t += 1
                elif e in archives: n += 1
            if not n: continue
            direct[d], typed[d] = n, t
            p = d
            while True:
                totals[p] = totals.get(p, 0) + n
                if p == root or p == os.path.dirname(p): break             # (the top: / or C:/)
                p = os.path.dirname(p)
    kids = {}
    for p in totals:
        parent = os.path.dirname(p)
        if parent != p and parent in totals: kids.setdefault(parent, []).append(p)
    def typed_below(p): return sum(typed.get(q, 0) for q in totals if q == p or q.startswith(p + "/"))
    out = []
    for root in roots:
        if root not in totals: continue
        def down(c):                                        # down while one subfolder holds nearly everything
            while c != root:
                best = max(kids.get(c, []), key=lambda k: totals[k], default=None)
                if not best or totals[best] < 0.9 * totals[c] or direct.get(c, 0) > 0.1 * totals[c]: break
                c = best
            return c
        def entry(c):
            n = totals[c] if c != root else direct[root]
            return c, n, typed_below(c) > 0 or n >= 50
        def add(c): out.append(entry(c))
        starts = ([root] if direct.get(root, 0) >= MIN_FILES else []) + \
                 [k for k in kids.get(root, []) if totals[k] >= MIN_FILES]
        for c in starts:
            c = down(c)
            subs = [k for k in kids.get(c, []) if totals[k] >= MIN_FILES]
            games = [entry(down(k)) for k in subs]          # its game folders one by one, not the whole of it
            games = [g for g in games if g[2]]              # (a few files of a game type among papers: not a games folder)
            if os.path.dirname(c) == root and os.path.basename(c).lower() in EVERYDAY and games:
                out.extend(games)
            else: add(c)
    return sorted(set(out), key=lambda x: -x[1])


# ---------------------------------------------------------------- 2. what the games need
def get_databases(progress=None):
    """(ok, note). Kept if Insert Coin already has them (run --databases to update)."""
    from insertcoin import databases
    if os.path.isfile(databases.MANIFEST): return True, "already there"
    try:
        info = databases.install(progress=lambda got, total: progress and progress(
            f"{got / 2**20:.0f} of {total / 2**20:.0f} MB" if total else f"{got / 2**20:.0f} MB"))
    except Exception as e:
        log.warning("Setup: game databases: %s", e)
        return False, f"couldn't download them: {e}"
    return True, f"{info['files']} downloaded"


def get_cores(progress=None):
    from insertcoin import coreinstall
    from insertcoin.cores import CORES
    results = coreinstall.install(progress=lambda n, t, f: progress and progress(f"{n} of {t}: {CORES[f].name}"))
    failed = [CORES[f].name for f, what, _ in results if what == "failed"]
    ready = len(results) - len(failed)
    return not failed, f"{ready} ready" + (f"; not installed: {', '.join(failed)}" if failed else "")


def find_bios(folders, progress=None):
    """Copy BIOS files found in the game folders into Insert Coin's BIOS folder: only files the table knows (by
    name), only good ones (by checksum, or a complete Neo Geo BIOS), never replacing one. Returns their names."""
    from insertcoin import bios
    wanted = {}
    for b in bios.TABLE: wanted.setdefault(os.path.basename(b.file).lower(), []).append(b)
    copied = []
    for root in folders:
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            for f in files:
                for b in wanted.get(f.lower(), []):
                    dest = f"{bios.OWN_SYSTEM}/{b.file}"
                    if os.path.exists(dest) or bios.judge(b, os.path.join(d, f))[0] != "ok": continue
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    shutil.copy2(os.path.join(d, f), dest); copied.append(b.file)
                    if progress: progress(f"found {b.file}")
    return copied


def get_bios(folders, progress=None):
    from insertcoin import bios
    copied, _ = bios.set_up_own()                               # RetroArch's BIOS folder, if there is one
    found = find_bios(folders, progress)
    needed = [b for b, status, _, _ in bios.check(bios.OWN_SYSTEM) if b.needed and status != "ok"]
    have = sum(len(fs) for _r, _d, fs in os.walk(bios.OWN_SYSTEM))
    new = copied + len(found)
    note = f"{have:,} file{'s' if have != 1 else ''} in the BIOS folder" + \
           (f" ({new} new" + (f", {len(found)} found with your games" if found else "") + ")" if new else "")
    if needed: note += "; missing: " + ", ".join(f"{os.path.basename(b.file)} ({b.system})" for b in needed) + \
                       " (only some games need them)"
    return True, note


# ---------------------------------------------------------------- 3. the games
def library_is_empty():
    try:
        with open(LIBRARY) as f: doc = json.load(f)
        return not any(s.get("games") for s in doc.get("systems", []))
    except (OSError, ValueError): return True


def find_games(folders, progress=None):
    from insertcoin.scanner import scan
    report = scan(roots=folders, progress=lambda n: progress and progress(f"{n:,} files"))
    return report


def to_test(report):
    """How many games are left to test-start: those found that aren't in the library yet, apart from those that
    failed an earlier test start with nothing changed since (they would only fail again), plus the library's own
    games a run checks again (to_recheck). Without the latter an upgrade's Find games saw nothing to do, so .smd
    games a 1.1 setup had trusted stayed black (found on 1.2.0-rc.1)."""
    from insertcoin.adding import untested
    try: return untested(report) + to_recheck()
    except (OSError, ValueError, AttributeError, TypeError): return 0


def to_recheck():
    """How many games already in the library the next run tests again (adding.stands says which)."""
    from insertcoin.adding import rechecks
    try: return rechecks()
    except (OSError, ValueError, AttributeError, TypeError): return 0


def add_recognised(report, progress=None, fresh=False):
    """Add the console games the databases recognise by checksum, without test starts (an empty library only, or
    fresh = a library this same setup has just made; otherwise everything is test-started in the background).
    Returns how many were added."""
    from insertcoin import adding
    from paths import RA
    if not fresh and not library_is_empty(): return 0
    if not os.path.exists(LIBRARY) and os.path.isdir(f"{RA}/playlists"): return 0     # it starts as RetroArch's games
    keep = adding.recognised(report)
    only = {"systems": {sy: dict(s, new=[x for x in s["new"] if x["path"] in keep], by_type=[])
                        for sy, s in report["systems"].items()}}
    result = adding.add_found(only, progress=lambda n, t: progress and progress(f"{n:,} of {t:,}"), trust=fresh)
    return sum(result["added"].values())


def use_own_library():
    """The games are in Insert Coin's own library: show that one from now on."""
    from insertcoin.settings import load_settings, save_settings
    s = load_settings()
    if s.get("library") != "insertcoin": s["library"] = "insertcoin"; save_settings(s)


# ---------------------------------------------------------------- box art
def art_estimate(progress=None):
    """(pictures to download, MB) from a dry run of sync_thumbnails.py (it asks the art server what it has).
    progress gets its "Looking up box art: 3 of 15 systems (...)" lines as they come."""
    p = subprocess.Popen([sys.executable, f"{HERE}/sync_thumbnails.py", "--dry"], stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True)
    lines, total = [], None
    try:
        for ln in p.stdout:
            ln = ln.rstrip("\n"); lines.append(ln)
            if ln.startswith("Looking up box art:") and progress: progress(ln[len("Looking up box art:"):].strip())
            if ln.startswith("TOTAL downloads:"):
                total = int(ln.split(":")[1].split()[0]), int(ln.rsplit("~", 1)[1].split()[0])
        p.wait(timeout=60)
    finally:
        if p.poll() is None: p.kill()
    if total: return total
    raise RuntimeError("\n".join(lines).strip()[-200:] or "no answer from the art server")


def get_art(out=None):
    """Download the missing pictures (sync_thumbnails.py). Returns its exit code."""
    return subprocess.run([sys.executable, f"{HERE}/sync_thumbnails.py", "--quiet"], stdout=out, stderr=subprocess.STDOUT).returncode


def art_lists_missing():
    """The systems whose box-art lists the last download couldn't get (GitHub errors), as players know them."""
    from paths import THUMB_SYNC_CACHE
    from insertcoin.systems import FRIENDLY
    try:
        with open(f"{THUMB_SYNC_CACHE}/lists-missing.json", encoding="utf-8") as f: names = json.load(f)
    except (OSError, ValueError): return []
    return [FRIENDLY.get(n, (n,))[0] for n in names if isinstance(n, str)]


def amount(pics, mb):
    """'1 picture, under 1 MB' / '37 pictures, about 3 MB'."""
    return f"{pics:,} picture{'' if pics == 1 else 's'}, " + (f"about {mb:,} MB" if mb >= 1 else "under 1 MB")


def ask_art(ask=input):
    """In the terminal: how much box art is missing, and download it if the player says yes."""
    try:
        print("Asking the box-art server what it has for your games (the first time takes a minute or two)...")
        line = __import__("insertcoin.app", fromlist=["Progress"]).Progress()
        try: pics, mb = art_estimate(lambda t: line.show(f"  {t}..."))
        finally: line.clear()
    except Exception as e:
        print(f"Box art: couldn't reach the art server ({e}). Try again later: insert-coin --art"); return
    if not pics: print("Every game that has box art on the server already has it."); return
    try: yes = ask(f"Download box art: {amount(pics, mb)}? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError: yes = False; print("\nNothing downloaded (no answer). Run insert-coin --art in a terminal to choose.")
    if yes: get_art()


def ask_autostart(ask=input):
    """In the terminal: start Insert Coin when you log in? (asked only while it's off)"""
    from insertcoin import desktop
    if desktop.autostart_on() or desktop.switched_off_in_windows(): return    # on, or switched off in Windows itself
    try: yes = ask("\nStart Insert Coin when you log in (like a console)? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError: yes = False; print()
    if yes:
        try: desktop.set_autostart(True); print("It will. Change it with: insert-coin --autostart off")
        except OSError as e: print(f"Couldn't switch it on: {e}")
    else: print("Not switched on. Change it any time with: insert-coin --autostart on")


def terminal_art(ask=input):
    """insert-coin --art: download the box art that's missing (for example after saying no during the setup)."""
    print("Insert Coin box art\n"); ask_art(ask); return 0


# ---------------------------------------------------------------- 4. the background run
def write_status(**kw):
    os.makedirs(LOGDIR, exist_ok=True)
    tmp = STATUS + ".tmp"
    with open(tmp, "w") as f: json.dump(kw, f)
    os.replace(tmp, STATUS)


def read_status():
    try:
        with open(STATUS) as f: return json.load(f)
    except (OSError, ValueError): return None


def boot_id():
    """This boot of the computer (after a restart, a process number from before means nothing)."""
    return procs.boot_id()


def running(st):
    """Is the background run this status describes still going?"""
    if not st or st.get("phase") == "done": return False
    if st.get("boot") and boot_id() and st["boot"] != boot_id(): return False      # written before a restart
    if procs.WINDOWS: return procs.alive(st.get("pid"), st.get("started"))     # (os.kill(pid, 0) is a Ctrl+C there)
    try: os.kill(int(st.get("pid", 0)), 0); return True
    except (OSError, ValueError, TypeError): return False


def doing(st):
    """What a running background run is doing, in a few words."""
    if st.get("phase") == "tests" and st.get("total"): return f"Test-starting new games: {st.get('n', 0):,} of {st['total']:,}"
    return "Downloading box art" if st.get("phase") == "art" else "Getting new games ready"


def busy():
    """None, or what the background run that is going is doing (only one runs at a time: two would test the
    same games and write the library and the pictures over each other)."""
    st = read_status()
    return doing(st) if running(st) else None


def busy_message():
    return (f"Insert Coin is busy getting games ready in the background ({busy()}).\n"
            "Try again when it's done: Insert Coin shows its progress at the top right.")


def resume():
    """Carry on a background run that was cut short (the computer restarted, the player logged out, or it
    stopped). Called when Insert Coin starts. Returns what to tell the player, or None."""
    st = read_status()
    if not st or st.get("phase") == "done" or running(st) or st.get("resumes", 0) >= RESUME_TIMES: return None
    art = bool(st.get("art"))
    folders = [f for f in st.get("folders") or [] if os.path.isdir(f)]   # 1.0.0-rc.1/rc.2 didn't keep the folders
    if not folders and not art: return None
    if st.get("phase") == "art": folders = []                            # the test starts were done and saved
    start_background(folders, art=art, resumes=st.get("resumes", 0) + 1)
    log.info("Setup: carrying on a background run that was cut short (%s)", st.get("phase"))
    return "Carrying on getting your games ready" if folders else "Carrying on with the box art download"


def start_background(folders, art=False, resumes=0):
    """Start the background run (test starts, then box art) as its own process, so it carries on if Insert Coin
    is closed. Returns its process id. resumes = how often in a row it has been carried on after being cut short."""
    os.makedirs(LOGDIR, exist_ok=True)
    out = open(BACKGROUND_LOG, "w")
    env = dict(os.environ, INSERT_COIN_SETUP_ART="1" if art else "", INSERT_COIN_SETUP_RESUMES=str(resumes))
    from insertcoin.desktop import appimage
    # from the AppImage: start it again (its files are only there while an AppImage process runs, and this one may close)
    me = [appimage()] if appimage() else [sys.executable, f"{HERE}/insert_coin.py"]
    p = subprocess.Popen([*me, "--finish-setup", *folders], stdout=out,
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, **procs.on_its_own())
    write_status(pid=p.pid, phase="starting", n=0, total=0, art=art, started=time.time(), folders=list(folders),
                 boot=boot_id(), resumes=resumes)
    if folders: log.info("Setup: background run started (pid %d): %s%s", p.pid, ", ".join(folders), ", with box art" if art else "")
    else: log.info("Setup: box art download started (pid %d)", p.pid)          # B menu > Download box art
    return p.pid


def finish(folders, art=False, out=None):
    """The background run: test-start the games that need it and add those that start, and (art) download box art
    alongside, then once more for the games added. Writes its progress to setup-status.json."""
    from insertcoin import adding
    from insertcoin.scanner import scan
    try: resumes = int(os.environ.get("INSERT_COIN_SETUP_RESUMES") or 0)
    except ValueError: resumes = 0
    base = dict(pid=os.getpid(), art=art, started=time.time(), folders=list(folders), boot=boot_id(), resumes=resumes)
    now = {"phase": "tests" if folders else "art", "n": 0, "total": 0, "added": 0}
    write_status(**base, **now)
    art_job = None
    if art:                                  # network while the test starts use the processors
        art_job = threading.Thread(target=get_art, args=(out,), daemon=True); art_job.start()
    last = [0.0]
    def progress(n, t):
        now.update(n=n, total=t)
        if time.time() - last[0] > 1 or n == t: last[0] = time.time(); write_status(**base, **now)
    def saved(n):                                                   # games in the library so far: the app shows them
        now.update(added=n); write_status(**base, **now)
    result = {"added": {}, "not_added": []}                         # no folders: box art only (the B menu)
    if folders:
        report = scan(roots=folders)                                # cached: only the folder listing
        result = adding.add_found(report, progress=progress, saved=saved)
    added = sum(result["added"].values())
    if art_job:
        write_status(**base, phase="art", n=0, total=0, added=added)
        art_job.join(); get_art(out)                                # and the pictures for the games just added
    missing = art_lists_missing() if art_job else []
    write_status(**base, phase="done", added=added, not_added=len(result["not_added"]), finished=time.time(),
                 **({"art_missing": missing} if missing else {}))
    if missing: log.warning("Setup: box art for %s couldn't be had (its picture list didn't come)", ", ".join(missing))
    if folders: log.info("Setup: background run done: %d added, %d not added", added, len(result["not_added"]))
    else: log.info("Setup: box art download done")
    return result


# ---------------------------------------------------------------- the terminal route: insert-coin --setup
STEPS = (("databases", "Game databases"), ("cores", "Emulator cores"), ("bios", "BIOS files"),
         ("scan", "Finding your games"), ("add", "Adding the games the databases recognise"))


def inside(folder, other):
    """Is folder the same as other, or inside it? (Windows: letter case doesn't count.)"""
    a, b = slash(folder).rstrip("/"), slash(other).rstrip("/")
    if procs.WINDOWS: a, b = a.lower(), b.lower()
    return a == b or a.startswith(b + "/")


def choose_folders(found, answer):
    """The folders a typed answer picks from the numbered list: numbers ("1 3"), folder paths, or nothing (the
    ones marked likely). Returns (folders, problem)."""
    words = answer.split() if answer.strip() else []
    if not words: return [f for f, _, likely in found if likely], None
    typed = [answer.strip()] if os.path.isdir(os.path.expanduser(answer.strip())) else words
    if any(in_onedrive(w) for w in typed if not w.isdigit()): return [], ONEDRIVE_NOTE
    if os.path.isdir(os.path.expanduser(answer.strip())): return [slash(os.path.abspath(os.path.expanduser(answer.strip())))], None
    out = []
    for w in words:
        if w.isdigit() and 1 <= int(w) <= len(found): out.append(found[int(w) - 1][0])
        elif os.path.isdir(os.path.expanduser(w)): out.append(slash(os.path.abspath(os.path.expanduser(w))))
        else: return [], f"not a number from the list or a folder: {w}"
    return list(dict.fromkeys(out)), None


def terminal(folders, ask=input, interactive=None):
    """insert-coin --setup [FOLDER...]: the same setup in the terminal. Everything runs here, test starts too."""
    from insertcoin.app import Progress
    from insertcoin import adding
    from insertcoin.scanner import summary
    interactive = sys.stdin.isatty() if interactive is None else interactive
    line = Progress()
    print("Insert Coin setup\n")
    if not folders:
        print("Looking for folders with game files (your home folder and drives)...")
        found = find_game_folders(progress=lambda n: line.show(f"  {n:,} folders..."))
        line.clear()
        if not found:
            if procs.WINDOWS:
                print("No game files were found. Put your games in a folder (for example C:\\Games) and run\n"
                      "  insert-coin --setup C:\\Games")
                if has_onedrive(): print(ONEDRIVE_NOTE)
            else:
                print("No game files were found. Put your games in a folder (for example ~/Games) and run\n"
                      "  insert-coin --setup ~/Games")
            return 2
        for k, (f, n, likely) in enumerate(found, 1):
            print(f"  {'*' if likely else ' '} {k}. {f.replace(HOME, '~', 1)}  ({n:,} game files)")
        while True:
            try: answer = ask("\nWhich folders hold your games? Numbers (e.g. 1 3) or a folder; Enter for the ones "
                              "marked *: ") if interactive else ""
            except EOFError: print("\nNothing chosen."); return 2
            folders, problem = choose_folders(found, answer)
            if problem: print(problem); continue
            if folders: break
            print("Nothing chosen."); 
            if not interactive: return 2
    print("\nUsing: " + ", ".join(f.replace(HOME, "~", 1) for f in folders) + "\n")
    steps = {"databases": lambda p: get_databases(p), "cores": lambda p: get_cores(p), "bios": lambda p: get_bios(folders, p)}
    for key, title in STEPS[:3]:
        ok, note = steps[key](lambda t: line.show(f"  {title}: {t}"))
        line.clear(); print(f"{'ok' if ok else '!!'}  {title}: {note}")
    report = find_games(folders, lambda t: line.show(f"  Finding your games: {t}"))
    line.clear(); print(f"ok  Finding your games\n\n{summary(report)}\n")
    from insertcoin.adding import tried_note
    note = tried_note(report)
    if note: print(note + "\n")
    quick = add_recognised(report, lambda t: line.show(f"  Adding: {t}"))
    line.clear()
    if quick: print(f"ok  {quick:,} games the databases recognise were added straight away")
    use_own_library()
    n, again = to_test(report), to_recheck()
    if n:
        print(f"\nTest-starting {n:,} game{'' if n == 1 else 's'}" + (f" ({again:,} of them already in your library, checked again)" if again else "")
              + " (60 seconds of game time each, no window or sound)...")
        result = adding.add_found(report, progress=lambda a, t: line.show(f"  {a:,} of {t:,}..."))
        line.clear(); print(adding.summary(result))
    if interactive: print(); ask_art(ask)
    if interactive: ask_autostart(ask)
    print("\nDone. Start Insert Coin to play.")
    return 0
