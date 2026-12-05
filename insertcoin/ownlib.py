"""Insert Coin's own game library: library.json, first filled from RetroArch's playlists.

It gives the library (library.py) the same records as the RetroArch source (retroarch.py), so either can be
used: B menu -> "Library". Each game is kept as RetroArch had it - name, file, its own core if it named one,
playlist - with each playlist's default core, and the core is chosen when the library is read, exactly as
RetroArch's playlists are read.

Favorites and Recently Played are its own too (favorites.json, history.json), copied from RetroArch's the first
time. Until RetroArch is no longer needed the two are kept in step both ways: with "Library: Insert Coin" every
change is also written to RetroArch's lists, and with "Library: RetroArch" to Insert Coin's (once they exist), so
either library shows the same favorites and games."""
import json, os, time
from paths import CORES_DIR, FAVORITES, HISTORY, LIBRARY, RA
from insertcoin.logs import log
from insertcoin.names import split_archive
from insertcoin.retroarch import Entry, RetroArch, read_json

VERSION = 1


def raw_entry(it, playlist_db):
    """A RetroArch playlist item as stored here: what it says, before any core is chosen."""
    c = it.get("core_path") or ""
    return {"label": it.get("label") or os.path.splitext(os.path.basename(split_archive(it["path"])[0]))[0],
            "path": it["path"], "core": c if c not in ("", "DETECT") else None, "db": it.get("db_name") or playlist_db}


def installed_core(path):
    """The core to use for a stored core path: that file if it is there, else Insert Coin's own copy of the same core
    (a library made where RetroArch was, used where it isn't), else None."""
    if not path: return None
    if os.path.exists(path): return path
    mine = f"{CORES_DIR}/{os.path.basename(path)}"
    return mine if os.path.exists(mine) else None


def new_library():
    """An empty library.json, for a computer without RetroArch's playlists to start from."""
    save(LIBRARY, {"version": VERSION, "created": round(time.time()), "systems": []})
    log.info("Library: started an empty library in %s", LIBRARY)


def save(path, doc):
    """Written whole, then moved into place."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh: json.dump(doc, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def import_list(ra_path, path):
    """Copy one of RetroArch's lists (favorites or history) into Insert Coin's own, as stored; returns the count."""
    items = [raw_entry(it, it.get("db_name") or "") for it in (read_json(ra_path) or {}).get("items", []) if it.get("path")]
    save(path, {"version": VERSION, "imported_from": "retroarch", "items": items})
    log.info("Library: imported %d items from %s into %s", len(items), ra_path, path)
    return len(items)


def readable_list(path):
    """An own list (favorites.json / history.json) if it is there and readable, else None."""
    d = read_json(path)
    return d if isinstance(d, dict) and d.get("version") == VERSION and isinstance(d.get("items"), list) else None


def item(g):
    return {"label": g.label, "path": g.path, "core": g.core or None, "db": g.db or ""}


def star(doc, g, on):
    """Star or unstar a game in a favorites list. Unstarring removes every copy with its path or its (db, label)."""
    items = doc["items"]
    same = lambda it: it.get("path") == g.path or ((it.get("db") or ""), it.get("label")) == ((g.db or ""), g.label)
    if not on: items[:] = [it for it in items if not same(it)]
    elif not any(it.get("path") == g.path for it in items): items.append(item(g))


def put_first(doc, g):
    """Put a game at the top of a history list (kept to 200)."""
    doc["items"] = ([item(g)] + [it for it in doc["items"] if it.get("path") != g.path])[:200]


def import_retroarch(ra=None):
    """Read every RetroArch playlist into library.json; returns the number of games."""
    ra = ra or RetroArch()
    systems = []
    for f in sorted(os.listdir(ra.PLAYLISTS) if os.path.isdir(ra.PLAYLISTS) else []):
        if not f.endswith(".lpl"): continue
        d = read_json(f"{ra.PLAYLISTS}/{f}")
        if not d: continue
        systems.append({"name": f[:-4], "default_core": d.get("default_core_path") or None,
                        "games": [raw_entry(it, f) for it in d.get("items", []) if it.get("path")]})
    save(LIBRARY, {"version": VERSION, "imported_from": "retroarch", "imported": round(time.time()), "systems": systems})
    n = sum(len(s["games"]) for s in systems)
    log.info("Library: imported %d games in %d playlists from RetroArch into %s", n, len(systems), LIBRARY)
    return n


class OwnLibrary:
    """The source behind "Library: Insert Coin". Raises LibraryError if library.json can't be used."""
    SAVES = RetroArch.SAVES                                         # games still save where RetroArch keeps saves

    def __init__(self):
        self.ra = RetroArch()                                       # RetroArch's lists, kept up to date during 0.5
        self.doc = read_json(LIBRARY)
        if not isinstance(self.doc, dict) or self.doc.get("version") != VERSION or not isinstance(self.doc.get("systems"), list):
            raise LibraryError(f"{LIBRARY} is missing or can't be read")
        for sy in self.doc["systems"]:                              # each playlist's default core, for the lists below
            self.ra.defaults[sy["name"] + ".lpl"] = installed_core(sy.get("default_core"))
        self.favorites(); self.history()                            # copied from RetroArch's the first time; must be readable

    def playlists(self):
        """[(name, [Entry, ...])], as RetroArch.playlists() gives them: an entry's own core only if installed."""
        out = []
        for s in self.doc["systems"]:
            default = installed_core(s.get("default_core"))
            self.ra.defaults[s["name"] + ".lpl"] = default             # favorites and history use them too
            out.append((s["name"], [Entry(g["label"], g["path"], installed_core(g.get("core")) or default,
                                          g["db"]) for g in s["games"]]))
        return out

    # -- favorites and history: Insert Coin's own lists, also written to RetroArch's while it is still around
    def _list(self, path, ra_path):
        """One of the own lists, copied from RetroArch's the first time; raises LibraryError if it can't be read."""
        if not os.path.exists(path): import_list(ra_path, path)
        d = readable_list(path)
        if d is None: raise LibraryError(f"{path} can't be read")
        return d

    def _entries(self, items):
        """Items whose file is still there, with their core chosen as RetroArch would."""
        out = []
        for g in items:
            if not g.get("path") or not os.path.exists(split_archive(g["path"])[0]): continue
            out.append(Entry(g["label"], g["path"], installed_core(g.get("core")) or self.ra.defaults.get(g.get("db") or ""),
                             g.get("db") or ""))
        return out

    def _mirror(self, what, fn):
        """Write a change to RetroArch's list too; Insert Coin's own list already has it if this fails. Nothing is
        written where RetroArch isn't installed."""
        if not os.path.isdir(RA): return
        try: fn()
        except Exception as e: log.warning("Could not update RetroArch's %s: %s", what, e)

    def favorites(self):
        self.fav = self._list(FAVORITES, RetroArch.FAVORITES)
        return self._entries(self.fav["items"])

    def favorite_marks(self):
        """(paths, (db, label) pairs) of every favorite, found or not: a favorite is any copy with either."""
        items = self.fav["items"]
        return {g.get("path") for g in items}, {(g.get("db") or "", g.get("label")) for g in items}

    def set_favorite(self, g, on):
        """Star or unstar a game. Unstarring removes every copy with its path or its (db, label)."""
        star(self.fav, g, on)
        save(FAVORITES, self.fav)
        def ra():
            self.ra.favorites()                                     # RetroArch's list as it is now, then the change
            self.ra.set_favorite(g, on)
        self._mirror("favorites", ra)

    def history(self):
        return self._entries(self._list(HISTORY, RetroArch.HISTORY)["items"])

    def _add_own_history(self, g):
        d = self._list(HISTORY, RetroArch.HISTORY)
        put_first(d, g)
        save(HISTORY, d)

    def add_history(self, g):
        """Put a game at the top of Recently Played (kept to 200), here and in RetroArch's."""
        self._add_own_history(g)
        self._mirror("history", lambda: self.ra.add_history(g))

    def played_in_retroarch(self, g):
        """RetroArch ran the game and put it in its own history: only Insert Coin's needs it."""
        self._add_own_history(g)


class LibraryError(Exception):
    pass


class RetroArchKeepingOwn(RetroArch):
    """The source behind "Library: RetroArch": RetroArch's playlists and lists, exactly as before. Stars and games
    played are also written to Insert Coin's own lists if they exist and can be read (never created or repaired
    here), so they still match when the library is switched back to Insert Coin."""
    def _own(self, path, change):
        try:
            d = readable_list(path)
            if d is None: return
            change(d); save(path, d)
        except Exception as e: log.warning("Could not update %s: %s", path, e)

    def set_favorite(self, g, on):
        super().set_favorite(g, on)
        self._own(FAVORITES, lambda d: star(d, g, on))

    def add_history(self, g):
        super().add_history(g)
        self._own(HISTORY, lambda d: put_first(d, g))

    def played_in_retroarch(self, g):
        """RetroArch already put the game in its own history; only Insert Coin's needs it."""
        self._own(HISTORY, lambda d: put_first(d, g))


def library_mark():
    """What the library file looks like on disk now (changed by a terminal --scan --add, say), or None if absent."""
    try: st = os.stat(LIBRARY); return (st.st_mtime_ns, st.st_size)
    except OSError: return None


def library_count(source):
    """How many games Insert Coin's own library lists (0 for RetroArch's playlists)."""
    doc = getattr(source, "doc", None)
    return sum(len(s.get("games", ())) for s in doc["systems"]) if isinstance(doc, dict) else 0


def open_source(kind):
    """The source for the "library" setting: ("insertcoin" or "retroarch", source, a note for the user or None).
    The note is "imported" the first time (the app words it, counting the games it shows) or a fallback message.
    Insert Coin's own library is imported from RetroArch the first time; if it can't be used, RetroArch is."""
    if kind != "insertcoin": return "retroarch", RetroArchKeepingOwn(), None
    note = None
    try:
        if not os.path.exists(LIBRARY):
            if os.path.isdir(RetroArch.PLAYLISTS): import_retroarch(); note = "imported"
            else: new_library()                                    # no RetroArch: games come from a scan (--scan --add)
        return "insertcoin", OwnLibrary(), note
    except Exception as e:
        log.warning("Insert Coin's own library can't be used (%s): using RetroArch's playlists", e)
        return "retroarch", RetroArchKeepingOwn(), "Insert Coin's library couldn't be read - showing RetroArch's playlists"
