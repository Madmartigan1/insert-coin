"""The game library: the systems and their games, Favorites and Recently Played, plus browser playlists.

Games come from a source - RetroArch's playlists, favorites and history (insertcoin/retroarch.py) - and the
library groups them: one entry per game, versions under X, the special lists, browser games after the systems.
Nothing here reads RetroArch's files directly."""
import collections, json, os, re, time
from paths import APPDIR, CONFDIR
from insertcoin.systems import FRIENDLY, ORDER
from insertcoin.names import REGION_RANK, ROMAN, rom_stem, tags, title_key
from insertcoin.games import Game, OutsideGame
from insertcoin import mugen

# words in (brackets) that search leaves out: regions, countries and languages
NOT_TAG_WORDS = set("""usa us u ue ju jp world europe eu e japan j jp asia korea k china taiwan hong kong brazil b
    germany g france f spain s italy i netherlands sweden australia canada uk scandinavia russia en fr de es it ja ko
    zh nl sv no da fi pl ru""".split())
from insertcoin.retroarch import RetroArch, read_json
from insertcoin.web import load_web_playlists


def save_names(dirs=()):
    """Names of every battery save (the source's and Insert Coin's), to prefer the copy of a game you've played."""
    names = set()
    for d in (*dirs, f"{APPDIR}/saves"):
        for root, _, files in os.walk(d):
            names.update(os.path.splitext(f)[0].lower() for f in files)
    return names


def dedupe(games, saves):
    """One entry per game. RetroArch names every copy of the same game identically, so copies kept in several
    folders (a main folder, a "top 100", ...) show once. The copy shown is the one with a save, else the one
    in the shallowest folder (usually the main collection), so its save keeps working."""
    best = {}
    for g in games:
        score = (rom_stem(g.path).lower() not in saves, g.path.count("/"), len(g.path))
        if g.label not in best or score < best[g.label][0]: best[g.label] = (score, g)
    return [g for _, g in best.values()]

def version_score(g, saves):
    """Lower is better: the copy you've played, then the USA / World release, then Europe, then Japan;
    translations, hacks, alternates, betas and protos after the clean dumps."""
    tagtext = " ".join(tags(g.label)).lower()
    region = next((r for pat, r in REGION_RANK if re.search(pat, tagtext)), 3)
    odd = bool(re.search(r"\[(tr|t[+-]|h|b|p|a|o)|pt-br|\balt\b|beta|proto|hack|sample|demo|\(t\)", g.label.lower()))
    return (rom_stem(g.path).lower() not in saves, odd, region, g.path.count("/"), len(g.label))

def group_versions(games, saves):
    """One entry per game title; the best version leads and carries the rest in .versions (shown with X)."""
    groups = collections.OrderedDict()
    for g in games: groups.setdefault((g.system, title_key(g.title)), []).append(g)
    # a name without its subtitle ("Star Pilot 2") joins the one game it starts ("Star Pilot II - Return of the Comet")
    by_short = collections.defaultdict(list)
    for (sysid, key), vs in groups.items():
        if " - " in vs[0].title: by_short[(sysid, title_key(vs[0].title.split(" - ")[0]))].append((sysid, key))
    for k in list(groups):
        if k in by_short and len(by_short[k]) == 1 and by_short[k][0] != k and " - " not in groups[k][0].title:
            groups[by_short[k][0]] += groups.pop(k)
    out = []
    for vs in groups.values():
        vs.sort(key=lambda g: version_score(g, saves))
        lead = vs[0]; lead.versions = vs if len(vs) > 1 else None; out.append(lead)
    return out


COMPANY_FROM = 4          # letters typed before a company's name counts ("nin" is still only a game name)


def year_range(word):
    """(first, last) year a search word stands for: "1991" -> (1991, 1991), "1990s" -> (1990, 1999); else None."""
    m = re.fullmatch(r"(19[5-9]\d|20[0-3]\d)", word)
    if m: return int(word), int(word)
    m = re.fullmatch(r"(19[5-9]|20[0-3])0s", word)
    return (int(m[1]) * 10, int(m[1]) * 10 + 9) if m else None


class Library:
    def __init__(self, one_per_game=True, source=None):
        self.one_per_game = one_per_game                            # False: every ROM in the playlists, as RetroArch lists them
        self.source = source or RetroArch()                         # where the games, favorites and history come from
        self.hidden = 0                                             # duplicate copies not shown
        self.systems = []          # list of dicts: id, name, maker, color, games, special
        self.query, self.results, self._index, self._by_tag = "", [], None, set()   # the last search and its games
        self.load()

    def load(self):
        self.systems = []
        pls = self.source.playlists()
        self.db_of = {e.path: e.db for _, entries in pls for e in entries}   # a file's playlist, for lists that lack it
        saves = save_names((self.source.SAVES,)); self.hidden = 0
        for name, entries in sorted(pls, key=lambda kv: (ORDER.get(kv[0], 99), kv[0])):
            games = [Game(*e) for e in entries]
            if not games: continue                                  # tidy: hide empty systems
            if self.one_per_game:
                n = len(games); games = dedupe(games, saves); self.hidden += n - len(games)
                games = group_versions(games, saves)
            games.sort(key=lambda g: g.key)
            fn, maker, col = FRIENDLY.get(name, (name.split(" - ")[-1], name.split(" - ")[0], (90, 100, 130)))
            self.systems.append({"id": name, "name": fn, "maker": maker, "color": col, "games": games, "special": None})
        web = mugen.load_playlists() + load_web_playlists()         # MUGEN and browser games: after the systems
        self.systems += web
        self.web_index = {g.path: g for s in web for g in s["games"]}
        self.refresh_specials()

    # Browser and MUGEN games can't go into RetroArch's favorites / history (it can't open them), so Insert Coin keeps its
    # own: favorites, when each was played, and a short log of every launch, to slot them into Recently Played.
    STATE = "played.json"

    def _state(self):
        d = read_json(f"{CONFDIR}/{self.STATE}") or {}
        for k in ("favorites", "recent", "launches"): d.setdefault(k, [])
        return d

    def _save_state(self, d):
        os.makedirs(CONFDIR, exist_ok=True)
        tmp = f"{CONFDIR}/{self.STATE}.tmp"
        with open(tmp, "w", encoding="utf-8") as f: json.dump(d, f, indent=1)
        os.replace(tmp, f"{CONFDIR}/{self.STATE}")

    def note_launch(self, g, t=None):
        """Every game started from Insert Coin, newest last (kept to 300). Browser games also go into 'recent'."""
        d = self._state(); t = t or time.time(); web = isinstance(g, OutsideGame)
        d["launches"] = (d["launches"] + [{"path": g.path, "web": web, "t": round(t)}])[-300:]
        if web: d["recent"] = ([{"path": g.path, "t": round(t)}] + [r for r in d["recent"] if r.get("path") != g.path])[:60]
        self._save_state(d)

    def _web_recent(self, rec, d):
        """Merge browser games into RetroArch's Recently Played: each goes in front of the games launched before
        it, counting the games started from Insert Coin since then (RetroArch's history has no times)."""
        launches = d["launches"]; ranked = [((i, 0), g) for i, g in enumerate(rec)]
        for r in d["recent"]:
            g = self.web_index.get(r.get("path"))
            if not g: continue
            newer = {x["path"] for x in launches if not x.get("web") and x.get("t", 0) > r.get("t", 0)}
            ranked.append(((min(len(newer), len(rec)) - 0.5, -r.get("t", 0)), g))
        return [g for _, g in sorted(ranked, key=lambda x: x[0])]

    def with_db(self, e):
        """RetroArch records games it ran itself without their playlist (so without box art): look it up by file."""
        return e if e.db else e._replace(db=self.db_of.get(e.path, ""))

    def refresh_specials(self):
        self.systems = [s for s in self.systems if not s["special"]]
        hist = [Game(*self.with_db(e)) for e in self.source.history()]
        fav = [Game(*self.with_db(e)) for e in self.source.favorites()]
        fav = dedupe(fav, set()) if self.one_per_game else fav
        st = self._state() if self.web_index else None
        if st: fav += [self.web_index[p] for p in st["favorites"] if p in self.web_index]
        fav = sorted(fav, key=lambda g: g.key)
        seen, rec = set(), []
        for g in hist:
            k = (g.db, g.label) if self.one_per_game else g.path
            if k not in seen: seen.add(k); rec.append(g)
        if st: rec = self._web_recent(rec, st)
        specials = []
        if any(not s["special"] for s in self.systems): specials.append(self.search_tile())
        if fav: specials.append({"id": "favorites", "name": "Favorites", "maker": "Your picks", "color": (230, 180, 40), "games": fav, "special": "fav"})
        if rec: specials.append({"id": "recent", "name": "Recently Played", "maker": "Pick up where you left off", "color": (60, 170, 200), "games": rec[:60], "special": "recent"})
        self.systems = specials + self.systems
        self.fav_paths, self.fav_keys = self.source.favorite_marks()
        self.web_favs = set(st["favorites"]) if st else set()

    # -- search: every game with the typed words in its name, from every system
    info_of = None          # g -> (year, publisher, developer) from RetroArch's databases, or None; set by the app

    def tag_words(g):
        """The words in a game's (brackets) that tell its versions apart, for search: "(Red Comet Hack)",
        "(Beta)", "(Proto)". Regions and languages are left out, or "world" would find half the library."""
        return {w for t in tags(g.label) for w in re.findall(r"[a-z0-9]+", t.lower())} - NOT_TAG_WORDS
    tag_words = staticmethod(tag_words)

    def by_tag(self, g):
        """Found through a word in its brackets: shown under its full name (in the results pane)."""
        return id(g) in self._by_tag

    def search(self, query):
        """Games whose name has every typed word at the start of one of its words ("nin gai" finds "Ninja Gaiden";
        Roman numerals and numbers match each other, "2" finds "II"), A-Z, from every system and browser playlist.
        A year ("1991") also finds the games released that year and a decade ("1990s") those of the ten years;
        the start of a word of the developer's or publisher's name, from COMPANY_FROM letters ("capc"), or the
        whole word ("snk"), finds their games. Every word must match
        one way or another, so "capcom 1991 street" narrows it down. A word can also match a word in the brackets
        ("red comet" finds "Star Pilot (Red Comet Hack)"): then that version itself is found, even when it is one of
        the versions under a game's X button."""
        words = re.findall(r"[a-z0-9]+", query.lower())
        if not words: return []
        years = {q: year_range(q) for q in words}
        if self._index is None:
            self._index, self._info = [], {}
            for s in self.systems:
                if s["special"]: continue
                for g in s["games"]:
                    raw = re.findall(r"[a-z0-9]+", g.title.lower())
                    every = [(v, self.tag_words(v)) for v in (g.versions or [g])]
                    self._index.append((g, raw, {ROMAN.get(w, w) for w in raw}, every))

        def info(g):                                   # (year or None, {words of the developer and publisher})
            got = self._info.get(id(g))
            if got is None:
                m = self.info_of(g) if self.info_of else None
                if not m: return None, set()                     # not known, or not loaded yet: ask again next time
                y = str(m[0] or "")[:4]
                got = self._info[id(g)] = (int(y) if y.isdigit() else None,
                                           set(re.findall(r"[a-z0-9]+", " ".join(str(x or "") for x in m[1:]).lower())))
            return got

        def hit(q, g, raw, num):
            if any(w.startswith(q) for w in raw) or ROMAN.get(q, q) in num: return True
            y, makers = info(g)
            if q in makers or (len(q) >= COMPANY_FROM and any(w.startswith(q) for w in makers)): return True
            span = years[q]
            return bool(span) and y is not None and span[0] <= y <= span[1]
        found, self._by_tag = [], set()
        for g, raw, num, every in self._index:
            if all(hit(q, g, raw, num) for q in words): found.append(g); continue
            for v, tw in every:                                      # not by the name alone: words in brackets too
                if all(hit(q, g, raw, num) or any(t.startswith(q) for t in tw) for q in words):
                    found.append(v); self._by_tag.add(id(v))
        return sorted(found, key=lambda g: (g.key, ORDER.get(g.system, 99)))

    def set_search(self, query):
        """Search, and keep the result on the home screen's Search tile; returns the games found."""
        self.query, self.results = query.strip(), self.search(query)
        self.systems = [self.search_tile() if s["id"] == "search" else s for s in self.systems]
        return self.results

    def search_tile(self):
        maker = f"\u201c{self.query}\u201d" if self.query else "Find any game by name"
        return {"id": "search", "name": f"Search: {self.query}" if self.query else "Search", "maker": maker,
                "color": (120, 110, 210), "games": self.results, "special": "search"}

    def is_fav(self, g):
        """A favorite, whichever copy of the game was starred."""
        if isinstance(g, OutsideGame): return g.path in self.web_favs
        return g.path in self.fav_paths or ((g.db or ""), g.label) in self.fav_keys

    def toggle_favorite(self, g):
        if isinstance(g, OutsideGame):
            d = self._state(); added = g.path not in d["favorites"]
            d["favorites"] = [p for p in d["favorites"] if p != g.path] + ([g.path] if added else [])
            self._save_state(d); self.web_favs = set(d["favorites"])
            return added
        added = not self.is_fav(g)
        self.source.set_favorite(g, added)
        self.fav_paths, self.fav_keys = self.source.favorite_marks()
        return added

    def add_history(self, g):
        """Put a game at the top of Recently Played (the built-in player's job; RetroArch does it itself)."""
        self.source.add_history(g)

    def played_in_retroarch(self, g):
        """RetroArch ran a game (and added it to its own history): a source with its own history adds it there."""
        if hasattr(self.source, "played_in_retroarch"): self.source.played_in_retroarch(g)
