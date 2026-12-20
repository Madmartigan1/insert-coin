"""insert-coin --backup / --restore: the player's own things in one .zip file, to keep safe or take to another computer.

In it: battery saves, save states (and Continue points), the library, Favorites, Recently Played, disc lists, every
setting (player numbers, controller set-ups, button layouts, emulator options, picture looks) and the BIOS folder.
Not in it: box art, emulator cores, game databases and the games themselves, which the setup gets again.

backup.json in the zip lists every file with its size, time and sha256, and the home folder it came from: paths
inside the library, lists and disc files that start with that folder are moved to this computer's home folder on
restore. Restore never replaces a file that is newer here without asking, and keeps a copy of every file it replaces.
"""
import hashlib, json, os, shutil, sys, time, zipfile

import paths
from insertcoin import __version__, procs
from insertcoin.logs import tilde, typed_path

VERSION = 1
MANIFEST = "backup.json"
SKIP_SUFFIXES = (".tmp", ".part", ".pyc")
SKIP_PARTS = ("__pycache__",)
REWRITE = (".json", ".m3u")                  # text files that may hold paths in the home folder
SLACK = 2                                    # seconds: times this close count as the same (zip keeps 2 s steps)


def places():
    """(name in the zip, path here): folders and single files that make up a backup."""
    return [("config", paths.CONFDIR), ("saves", paths.SAVES), ("states", paths.STATES),
            ("system", f"{paths.APPDIR}/system"), ("discs", f"{paths.APPDIR}/discs"),
            ("library.json", paths.LIBRARY), ("favorites.json", paths.FAVORITES), ("history.json", paths.HISTORY)]


def wanted(name):
    return not (name.endswith(SKIP_SUFFIXES) or ".pre-" in name or any(p in name.split("/") for p in SKIP_PARTS))


def files():
    """[(name in the zip, path here)] for every file a backup takes."""
    out = []
    for arc, path in places():
        if os.path.isfile(path):
            out.append((arc, path)); continue
        if not os.path.isdir(path): continue
        for root, dirs, names in os.walk(path):
            dirs.sort()
            for n in sorted(names):
                full = os.path.join(root, n)
                rel = arc + "/" + os.path.relpath(full, path).replace(os.sep, "/")
                if wanted(rel) and os.path.isfile(full): out.append((rel, full))
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""): h.update(block)
    return h.hexdigest()


def default_name(folder=None):
    folder = folder or paths.HOME
    base = f"{folder}/insert-coin-backup-{time.strftime('%Y-%m-%d')}"
    name, n = base + ".zip", 2
    while os.path.exists(name): name, n = f"{base}-{n}.zip", n + 1
    return name


def files_text(n):
    """'1 file', '2 files', '1,204 files'."""
    return f"{n:,} file{'' if n == 1 else 's'}"


def size_text(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} KB"


def make(target=None, out=sys.stdout):
    """Writes the backup. Returns the exit code."""
    if target and os.path.isdir(typed_path(target)): target = default_name(typed_path(target))
    target = os.path.abspath(typed_path(target)) if target else default_name()
    if not target.endswith(".zip"): target += ".zip"
    todo = files()
    if not todo:
        print("There's nothing to back up yet: no saves, states, settings or library.", file=out); return 1
    total = sum(os.path.getsize(p) for _, p in todo)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    free = shutil.disk_usage(os.path.dirname(target)).free
    if total > free * 0.9:
        print(f"Not enough free space: the backup needs up to {size_text(total)} and {size_text(free)} is free.", file=out)
        return 1
    print(f"Backing up {files_text(len(todo))} ({size_text(total)})...", file=out, flush=True)
    listing, part = {}, target + ".part"
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for arc, path in todo:
                st = os.stat(path)
                listing[arc] = {"size": st.st_size, "time": st.st_mtime, "sha256": sha256(path)}
                z.write(path, arc)
            z.writestr(MANIFEST, json.dumps({"version": VERSION, "insert_coin": __version__, "made": time.time(),
                                             "home": paths.HOME, "files": listing}, indent=1))
        problem = check(part)
        if problem: raise ValueError(problem)
        os.replace(part, target)
    except Exception as e:
        try: os.remove(part)
        except OSError: pass
        print(f"The backup couldn't be made: {e}", file=out); return 1
    kinds = sorted({arc.split("/")[0].removesuffix(".json") for arc in listing})
    print(f"Done: {tilde(target)} ({size_text(os.path.getsize(target))}).\n"
          f"In it: {', '.join(kinds)}. Every file was read back and checked.\n"
          f"Put it back with: insert-coin --restore {shown(target)}", file=out)
    return 0




def check(zpath):
    """None if every file in the backup reads back as it was listed, else what's wrong."""
    try:
        with zipfile.ZipFile(zpath) as z:
            man = json.loads(z.read(MANIFEST))
            if man.get("version") != VERSION or not isinstance(man.get("files"), dict): return "it isn't an Insert Coin backup"
            for arc, info in man["files"].items():
                if hashlib.sha256(z.read(arc)).hexdigest() != info["sha256"]: return f"{arc} doesn't read back right"
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
        return f"it can't be read ({e})"
    return None


def destination(arc):
    """Where a file in the zip goes on this computer, or None for a name a backup never holds."""
    if ".." in arc.split("/") or arc.startswith("/"): return None
    for name, path in places():
        if arc == name: return path
        if arc.startswith(name + "/") and name not in ("library.json", "favorites.json", "history.json"):
            return os.path.join(path, *arc[len(name) + 1:].split("/"))
    return None


def moved(data, arc, old_home):
    """The file's bytes with paths in the old home folder moved to this one (library, lists, disc files)."""
    if old_home == paths.HOME or not old_home or not arc.endswith(REWRITE): return data
    try: text = data.decode("utf-8")
    except UnicodeDecodeError: return data
    return text.replace(old_home + "/", paths.HOME + "/").encode("utf-8")


def running_elsewhere():
    """Is Insert Coin open (or the setup's background run going)? Its settings in memory would be written back."""
    for _, args in procs.command_lines(skip=(os.getpid(), os.getppid())):    # (the parent: a launcher of this one)
        if any(a.endswith("insert_coin.py") for a in args):
            opts = [a for a in args if a.startswith("--")]
            if all(o in ("--windowed", "--finish-setup") for o in opts): return True
    return False


def shown(path):
    """A path to type after an option: on Windows in quotes (a user name may hold a space; cmd still fills in
    %USERPROFILE% inside them, and Insert Coin does it in PowerShell)."""
    return f'"{tilde(path)}"' if procs.WINDOWS else tilde(path)


def restore(zpath, out=sys.stdout, ask=input):
    """Puts a backup back. Returns the exit code."""
    zpath = os.path.abspath(typed_path(zpath))
    if not os.path.isfile(zpath): print(f"No such file: {zpath}", file=out); return 2
    if running_elsewhere():
        print("Close Insert Coin first (and wait for a setup that's still going): it would write its own settings "
              "back over the restored ones.", file=out); return 1
    problem = check(zpath)
    if problem: print(f"This backup can't be used: {problem}. Nothing was changed.", file=out); return 1
    with zipfile.ZipFile(zpath) as z:
        man = json.loads(z.read(MANIFEST))
        old_home = man.get("home") or ""
        plan, newer, same = [], [], 0
        for arc, info in man["files"].items():
            dest = destination(arc)
            if not dest: continue
            data = moved(z.read(arc), arc, old_home)
            if os.path.isfile(dest):
                with open(dest, "rb") as f: here = f.read()
                if here == data: same += 1; continue
                if os.path.getmtime(dest) > info["time"] + SLACK: newer.append((arc, dest, data, info)); continue
            plan.append((arc, dest, data, info))
    made = time.strftime("%Y-%m-%d %H:%M", time.localtime(man.get("made", 0)))
    print(f"Backup from {made} (Insert Coin {man.get('insert_coin', '?')}): {files_text(len(man['files']))}.", file=out)
    if newer:
        print(f"{files_text(len(newer))} on this computer {'is' if len(newer) == 1 else 'are'} "
              "newer than the backup's copy:", file=out)
        for arc, *_ in newer[:10]: print(f"  {arc}", file=out)
        if len(newer) > 10: print(f"  ...and {len(newer) - 10:,} more", file=out)
        try: yes = ask("Replace them with the backup's older copies too? [y/N] ").strip().lower() in ("y", "yes")
        except EOFError: yes = False
        if yes: plan += newer
        else: print("Kept the newer ones.", file=out)
    keep = f"{paths.APPDIR}/replaced-by-restore-{time.strftime('%Y-%m-%d-%H%M%S')}"
    kept = 0
    for arc, dest, data, info in plan:
        if os.path.isfile(dest):                                      # a copy of what it replaces, just in case
            os.makedirs(os.path.dirname(os.path.join(keep, arc)), exist_ok=True)
            shutil.copy2(dest, os.path.join(keep, arc)); kept += 1
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest + ".part", "wb") as f: f.write(data)
        os.replace(dest + ".part", dest)
        os.utime(dest, (info["time"], info["time"]))
    print(f"Restored {files_text(len(plan))}" + (f"; {same:,} {'was' if same == 1 else 'were'} already the same" if same else "") + ".",
          file=out)
    if kept: print(f"The {files_text(kept)} it replaced {'is' if kept == 1 else 'are'} kept in {tilde(keep)}", file=out)
    if plan and old_home and old_home != paths.HOME:
        print(f"Paths in {old_home} now point to {paths.HOME}.", file=out)
    lost = missing_games()
    if lost:
        print(f"{lost:,} game{'' if lost == 1 else 's'} in the library {'is' if lost == 1 else 'are'} not on this computer "
              "(or in another folder): insert-coin --setup finds the folders with your games.", file=out)
    return 0


def missing_games():
    """How many of the library's games point to files that aren't here."""
    try:
        with open(paths.LIBRARY) as f: doc = json.load(f)
        games = [g["path"] for s in doc["systems"] for g in s["games"]]
    except (OSError, ValueError, KeyError, TypeError): return 0
    from insertcoin.names import split_archive
    return sum(1 for p in games if not os.path.exists(split_archive(p)[0]))
