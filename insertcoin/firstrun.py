"""First-run setup on the pad (1.0 step 3): the screens. The work itself is in setup.py, shared with
`insert-coin --setup`, and runs in a thread so the screen keeps moving.

  B menu "Download box art": artcheck -> art (only that question) -> back home, the download in the background
  welcome -> looking -> folders (or nofolders) -> working -> art (if the art server has pictures)
          -> login (start on login? only on the first setup, while it's off) -> done
                                       ^-------------------------- B on done (a folder forgotten) -----'
                          folders / nofolders -> browse (choose a folder by hand) -> folders

It opens by itself whenever the library has no games, and from the B menu ("Find games"). After it, the games
that need a test start (and the box art, if wanted) carry on in the background; the home screen shows how far
that has got, and the library is read again when it is done."""
import os, threading, time, pygame
from paths import HOME, slash
from insertcoin import desktop, procs, setup
from insertcoin.draw import H, W, rrect, text
from insertcoin.logs import log
from insertcoin.ownlib import library_mark

ROWS = 8                                             # folders shown at once


def short(path):
    """A folder as the player knows it: ~/Games on Linux, C:\\Users\\Ann\\Games on Windows."""
    return path.replace("/", "\\") if procs.WINDOWS else path.replace(HOME, "~", 1)


ART_REFRESH = 60          # seconds: during a background run with box art, pictures missing so far are looked for again

class FirstRun:
    def start_firstrun(self, from_menu=False):
        self.fr = {"page": "welcome", "from_menu": from_menu, "found": [], "pick": set(), "sel": 0, "seen": 0,
                   "steps": [], "line": "", "quick": 0, "tests": 0, "art": None, "folders": []}
        self.screen_mode = "firstrun"

    # -- the work (threads; the screen only reads self.fr)
    def _look(self):
        fr = self.fr
        def counted(n): fr["seen"] = n
        try: found = setup.find_game_folders(progress=counted)
        except Exception as e: log.exception("Setup: looking for game folders"); found = []
        fr["found"], fr["pick"], fr["sel"] = found, {k for k, (_, _, likely) in enumerate(found) if likely}, 0
        fr["page"] = "folders" if found else "nofolders"
        fr["onedrive"] = not found and setup.has_onedrive()
        log.info("Setup: %d folder%s with game files found", len(found), "" if len(found) == 1 else "s")

    def _count(self):
        """The folder chosen by hand: how many game files it holds; it joins the list, ticked."""
        fr = self.fr; folder = fr["bdir"]
        def counted(n): fr["seen"] = n
        try: n = setup.count_game_files(folder, progress=counted)
        except Exception: log.exception("Setup: counting game files"); n = 0
        if not n:
            fr["page"] = "browse"; self.err(f"No game files in {short(folder)}"); return
        known = [k for k, (f, _, _) in enumerate(fr["found"]) if f == folder]
        if known: k = known[0]
        else: fr["found"].append((folder, n, True)); k = len(fr["found"]) - 1
        # a ticked folder this one is in (or that is in this one) is unticked: chosen by hand, it is the one meant
        # (rc.1: 'Documents' stayed ticked beside the games folder inside it, and everything in Documents was scanned)
        gone = [j for j in fr["pick"] if j != k and (setup.inside(folder, fr["found"][j][0]) or setup.inside(fr["found"][j][0], folder))]
        fr["pick"].difference_update(gone); fr["pick"].add(k); fr["sel"] = k; fr["page"] = "folders"
        log.info("Setup: folder chosen by hand: %s (%d game files)%s", folder, n,
                 "; unticked " + ", ".join(fr["found"][j][0] for j in gone) if gone else "")

    # -- only one background run at a time
    def still_busy(self):
        """True (and says so) while a background run is going: a second one would test the same games and write
        the library and the pictures over the first one's."""
        doing = setup.busy()
        if doing: self.screen_mode = "systems"; self.say(f"Still busy: {doing}. Try again when it's done", 5.0)
        return bool(doing)

    def start_find_games(self):
        if not self.still_busy(): self.start_firstrun(from_menu=True)

    def resume_background(self):
        try: note = setup.resume()
        except Exception: log.exception("Setup: carrying on the background run"); note = None
        if note: self.say(note, 5.0)

    # -- box art on its own (B menu)
    def start_art_check(self):
        if self.still_busy(): return
        self.start_firstrun(from_menu=True)
        self.fr.update(page="artcheck", art_only=True); self._thread(self._art_check)

    def _art_check(self):
        fr = self.fr
        try: fr["art"] = setup.art_estimate(lambda t: fr.__setitem__("line", f"Looking up {t}"))
        except Exception as e:
            log.warning("Box art: %s", e); self.screen_mode = "systems"; self.err(f"Couldn't reach the art server: {e}"); return
        if fr["art"][0]: fr["page"] = "art"
        else: self.screen_mode = "systems"; self.say("All the box art the server has for your games is already here")

    # -- choosing a folder by hand
    def open_browser(self):
        fr = self.fr
        fr["bfrom"] = fr["page"]; fr["page"] = "browse"
        self.browse_to(fr.get("bdir") or HOME)

    def browse_to(self, folder, sel_name=None):
        """folder "" = the list of drives (Windows: above C:\\, D:\\...)."""
        fr = self.fr; folder = slash(folder)
        fr["bdir"], fr["blist"] = folder, setup.windows_drives(system_too=True) if folder == "" else setup.subfolders(folder)
        rows = self.browse_rows()
        fr["bsel"] = next((k for k, (kind, name) in enumerate(rows) if name == sel_name), 0)

    def browse_rows(self):
        """[(kind, name)]: use this folder, up one folder (not at the top), then the folders in it."""
        fr = self.fr
        if fr["bdir"] == "": return [("dir", d) for d in fr["blist"]]
        return [("use", None)] + ([("up", None)] if fr["bdir"] != "/" else []) + [("dir", d) for d in fr["blist"]]

    def browse_up(self):
        fr = self.fr
        if fr["bdir"] in ("/", ""): return
        if procs.WINDOWS and os.path.dirname(fr["bdir"]) == fr["bdir"]:          # a drive's top: the drives
            self.browse_to("", sel_name=fr["bdir"]); self.sfx.play("back"); return
        self.browse_to(os.path.dirname(fr["bdir"]), sel_name=os.path.basename(fr["bdir"])); self.sfx.play("back")

    def _work(self):
        fr, folders = self.fr, self.fr["folders"]
        fr["steps"] = [[key, title, "waiting", ""] for key, title in setup.STEPS] + [["art", "Box art", "waiting", ""]]
        def step(key, fn):
            row = next(r for r in fr["steps"] if r[0] == key); row[2] = "running"; fr["line"] = ""
            try: ok, note = fn(lambda t: fr.__setitem__("line", t))
            except Exception as e: log.exception("Setup step %s", key); ok, note = False, str(e)
            row[2], row[3] = ("done" if ok else "failed"), note; fr["line"] = ""
            return ok, note
        step("databases", setup.get_databases)
        step("cores", setup.get_cores)
        step("bios", lambda p: setup.get_bios(folders, p))
        report = {}
        def scan(p):
            report.update(setup.find_games(folders, p))
            n = sum(s["listed"] + len(s["new"]) + len(s["by_type"]) for s in report["systems"].values())
            return True, f"{n:,} games in {len(report['systems'])} systems"
        step("scan", scan)
        def add(p):
            fr["fresh"] = fr.get("fresh") or setup.library_is_empty()      # this setup makes the library
            fr["quick"] = setup.add_recognised(report, p, fresh=fr["fresh"]) if report else 0
            fr["added"] = fr.get("added", 0) + fr["quick"]
            fr["tests"] = setup.to_test(report) if report else 0
            fr["again"] = min(fr["tests"], setup.to_recheck()) if report else 0
            setup.use_own_library()
            return True, f"{fr['quick']:,} added" + (f"; {fr['tests']:,} to test-start" if fr["tests"] else "") + (
                f" ({fr['again']:,} already in your library, checked again)" if fr["again"] else "")
        step("add", add)
        def art(p):
            p("asking the art server what it has (the first time takes a minute or two)")
            fr["art"] = setup.art_estimate(lambda t: p(f"looking up {t}"))
            pics, mb = fr["art"]
            return True, f"{setup.amount(pics, mb)} to download" if pics else "nothing to download"
        step("art", art)
        fr["page"] = "art" if fr["art"] and fr["art"][0] else self.after_art()

    def _thread(self, target):
        threading.Thread(target=target, daemon=True).start()

    # -- input
    def firstrun_press(self, act):
        fr = self.fr; page = fr["page"]
        if act == "start": act = "go"
        if page in ("welcome", "nofolders"):
            if page == "nofolders" and act in ("a", "go"): self.sfx.play("select"); self.open_browser()
            elif act in ("a", "go") or (page == "nofolders" and act == "y"):
                fr["page"] = "looking"; self.sfx.play("select"); self._thread(self._look)
            elif act == "b": self.leave_firstrun()
        elif page == "browse":
            rows = self.browse_rows(); sel = fr["bsel"]
            if act in ("up", "down"):
                new = max(0, min(len(rows) - 1, sel + (1 if act == "down" else -1)))
                if new != sel: fr["bsel"] = new; self.sfx.play("move")
            elif act in ("lb", "rb"):
                fr["bsel"] = max(0, min(len(rows) - 1, sel + (ROWS if act == "rb" else -ROWS))); self.sfx.play("move")
            elif act == "left": self.browse_up()
            elif act in ("a", "go", "right"):
                kind, name = rows[sel]
                if kind == "use" and act != "right":
                    fr["page"] = "looking"; fr["seen"] = 0; self.sfx.play("select"); self._thread(self._count)
                elif kind == "up": self.browse_up()
                elif kind == "dir": self.browse_to(os.path.join(fr["bdir"], name)); self.sfx.play("select")
            elif act == "b": fr["page"] = fr.get("bfrom", "folders"); self.sfx.play("back")
        elif page == "folders":
            n = len(fr["found"])                         # rows: the folders, Choose another folder (n), Continue (n + 1)
            if act in ("up", "down"):
                new = max(0, min(n + 1, fr["sel"] + (1 if act == "down" else -1)))
                if new != fr["sel"]: fr["sel"] = new; self.sfx.play("move")
            elif act == "a" and fr["sel"] < n:
                fr["pick"] ^= {fr["sel"]}; self.sfx.play("select")
            elif act == "a" and fr["sel"] == n:
                self.sfx.play("select"); self.open_browser()
            elif act in ("a", "go"):
                if not fr["pick"]: self.err("Tick at least one folder (A)"); return
                fr["folders"] = [fr["found"][k][0] for k in sorted(fr["pick"])]
                log.info("Setup: folders chosen: %s", ", ".join(fr["folders"]))
                fr["page"] = "working"; self.sfx.play("select"); self._thread(self._work)
            elif act == "b": fr["page"] = "welcome"; self.sfx.play("back")
        elif page == "art" and fr.get("art_only"):
            if act in ("a", "go"):
                try:
                    setup.start_background([], art=True)
                    self.say("Box art is downloading in the background")
                except Exception as e: log.exception("Box art: background run"); self.err(f"Couldn't start the download: {e}")
                self.screen_mode = "systems"; self.sfx.play("select")
            elif act == "b": self.leave_firstrun()
        elif page == "art":
            if act in ("a", "go", "b"):
                fr["want_art"] = act != "b"; fr["page"] = self.after_art(); self.sfx.play("select" if act != "b" else "back")
        elif page == "login":
            if act in ("a", "go", "b"):
                if act != "b":
                    try: desktop.set_autostart(True); log.info("Setup: start on login switched on")
                    except OSError as e: self.err(f"Couldn't switch it on: {e}")
                fr["asked_login"] = True; fr["page"] = "done"; self.sfx.play("select" if act != "b" else "back")
        elif page == "done":
            if act in ("a", "go"): self.finish_firstrun()
            elif act == "b":                                     # a folder forgotten: back to the list
                fr["page"], fr["sel"] = "folders", len(fr["found"]); self.sfx.play("back")

    def after_art(self):
        """The start-on-login question comes once, on the first setup (not from the menu), while it's off."""
        fr = self.fr
        ask = (not fr["from_menu"] and not fr.get("asked_login") and not desktop.autostart_on()
               and not desktop.switched_off_in_windows())                  # switched off in Windows: the player's choice
        return "login" if ask else "done"

    def leave_firstrun(self):
        if self.fr["from_menu"] or self.lib.systems: self.screen_mode = "systems"; self.sfx.play("back")
        else: self.running = False; log.info("Exit (setup not done)")

    def finish_firstrun(self):
        fr = self.fr
        if (fr["tests"] or fr.get("want_art")) and setup.busy():
            log.info("Setup: a background run is already going; not starting another")
        elif fr["tests"] or fr.get("want_art"):
            try: setup.start_background(fr["folders"], art=bool(fr.get("want_art")))
            except Exception as e: log.exception("Setup: background run"); self.err(f"Couldn't start the background run: {e}")
        self.reload_library()
        self.screen_mode = "systems"; self.sfx.play("select")

    def reload_library(self, quiet=False):
        """Read the library again (after setup, or when the background run has added games: quiet, logged there)."""
        from insertcoin.settings import load_settings
        from insertcoin.meta import Meta
        sid = self.sys["id"] if self.lib.systems else None
        self.settings = load_settings()
        self.lib = self.make_library(quiet); self.gi = {}
        self.meta = Meta({s["id"] for s in self.lib.systems if not s["special"]})
        self.si = next((i for i, s in enumerate(self.lib.systems) if s["id"] == sid),
                       next((i for i, s in enumerate(self.lib.systems) if not s["special"]), 0))
        self.spos = float(self.si)

    # -- the background run, seen from the app
    def poll_background(self):
        now = time.time()
        if now < getattr(self, "_bg_next", 0): return
        self._bg_next = now + 2
        try: self.watch_background()
        finally: self.watch_library()

    def watch_library(self):
        """Games added (or taken out) by something else, such as `insert-coin --scan --add` in a terminal: the library
        file changed since it was read. Read again on the home screen, never while the player is in a list."""
        mark = getattr(self, "lib_mark", None)
        if mark is None or self.screen_mode != "systems" or library_mark() == mark: return
        from insertcoin.ownlib import LibraryError, OwnLibrary
        try: OwnLibrary()                                            # readable? (else keep what's shown; try again later)
        except LibraryError:
            if getattr(self, "_lib_bad", None) != library_mark():
                self._lib_bad = library_mark(); log.warning("Library: the file changed but can't be read; kept the one shown")
            return
        before = self.lib_count
        self.reload_library(quiet=True)
        more = self.lib_count - before
        log.info("Library: changed outside Insert Coin; read again (%+d game%s)", more, "" if abs(more) == 1 else "s")
        if more > 0: self.say(f"{more:,} more game{'' if more == 1 else 's'} added", 4.0)
        elif more < 0: self.say(f"{-more:,} game{'' if more == -1 else 's'} taken out of the library", 4.0)

    def watch_background(self):
        now = time.time()
        st = setup.read_status()
        self.bg = st if setup.running(st) else None
        if not st: return
        if self.bg and st.get("art") and now >= getattr(self, "_art_next", 0):   # box art arrives during the run:
            self._art_next = now + ART_REFRESH; self.img.forget_missing()       # look again for pictures not there before
        if getattr(self, "_bg_run", ()) != st.get("started"):            # a run not seen before: what's in the library already
            told = st.get("phase") in ("tests", "art") or st.get("seen")  # running, or finished and told about at an earlier
            self._bg_run, self._bg_shown = st.get("started"), (st.get("added", 0) if told else 0)   # start (else: below)
        done = st.get("phase") == "done" and not st.get("seen")
        if done: setup.write_status(**dict(st, seen=True)); self.img.forget_missing()     # pictures that arrived meanwhile
        more = st.get("added", 0) - self._bg_shown                       # games saved to the library since the last look
        if more > 0 and (done or self.screen_mode == "systems"):         # not while the player is in a list
            self._bg_shown = st["added"]; self.reload_library(quiet=True)
            log.info("Background run: %d more game%s added to the library (%d in this run so far)",
                     more, "" if more == 1 else "s", st["added"])
            self.say(f"{more:,} more game{'' if more == 1 else 's'} added (they passed their test start)" +
                     ("" if done or st.get("phase") == "art" else "; more to come"), 5.0)
        elif done and st.get("art") and st.get("art_missing"):         # a system's picture list didn't come
            names = st["art_missing"]
            self.say(f"Box art downloaded, except for {', '.join(names[:-1]) + ' and ' if len(names) > 1 else ''}{names[-1]}: "
                     "its picture list didn't come\nB menu > Download box art tries again", 10.0)
        elif done and st.get("art"): self.say("Box art downloaded", 4.0)

    def draw_background_note(self):
        st = getattr(self, "bg", None)
        if not st or self.screen_mode not in ("systems", "games"): return
        msg = (f"Test-starting new games: {st['n']:,} of {st['total']:,}" if st.get("phase") == "tests" and st.get("total")
               else "Downloading box art" if st.get("phase") == "art" else "Getting new games ready")
        f = self.fonts(22); w = f.size(msg)[0] + 40
        r = pygame.Rect(W - 70 - w, 96, w, 40)
        box = pygame.Surface(r.size, pygame.SRCALPHA); rrect(box, (0, 0, 0, 150), box.get_rect(), 20); self.screen.blit(box, r)
        text(self.screen, f, msg, r.center, (220, 224, 235), anchor="center", shadow=False)

    # -- drawing
    def draw_firstrun(self):
        fr = self.fr; page = fr["page"]
        self.draw_background((60, 70, 100))
        back = "Back" if fr["from_menu"] or self.lib.systems else "Exit"
        mid = lambda s, y, size=34, col=(220, 224, 235), bold=False: text(
            self.screen, self.fonts(size, bold), s, (W / 2, y), col, anchor="midtop", maxw=1700)
        if page == "welcome":
            self.draw_header("Welcome to Insert Coin", "Set up")
            mid("Let's find your games and get everything they need.", 330, 44, (255, 255, 255), True)
            mid("Insert Coin looks for game files in your home folder and on plugged-in drives;", 440)
            mid("you choose which folders to use. Then it gets the game databases, the emulators", 494)
            mid("and BIOS files, and builds your library.", 548)
            self.draw_hints([("a", "Start"), ("b", back)])
        elif page == "artcheck":
            self.draw_header("Box art", "Download box art")
            mid("Asking the art server what it has for your games…", 420, 44, (255, 255, 255), True)
            if fr.get("line"): mid(fr["line"], 500, 30, (190, 195, 210))
        elif page == "looking":
            self.draw_header("Finding your games", "Set up")
            mid("Looking for game files…", 420, 44, (255, 255, 255), True)
            mid(f"{fr['seen']:,} folders looked through", 500, 30, (190, 195, 210))
        elif page == "nofolders":
            self.draw_header("Finding your games", "Set up")
            mid("No game files were found in your home folder or on your drives.", 380, 44, (255, 255, 255), True)
            mid("Choose the folder your games are in, or copy them into your home folder", 470)
            mid("(for example into a folder called Games) and look again.", 524)
            if fr.get("onedrive"): mid(setup.ONEDRIVE_NOTE, 600, 26, (190, 195, 210))
            self.draw_hints([("a", "Choose a folder"), ("y", "Look again"), ("b", back)])
        elif page == "folders":
            self.draw_header("Where are your games?", "Set up: tick the folders to use")
            n = len(fr["found"]); top = max(0, min(fr["sel"] - ROWS // 2, n + 2 - ROWS))
            for k in range(top, min(n + 2, top + ROWS)):
                y = 200 + (k - top) * 92; on = fr["sel"] == k
                r = pygame.Rect(260, y, W - 520, 78)
                rrect(self.screen, (230, 232, 240) if on else (45, 48, 64), r, 18)
                ink = (20, 22, 30) if on else (235, 238, 245)
                if k >= n:
                    label = "Choose another folder…" if k == n else "Continue"
                    text(self.screen, self.fonts(32, k > n), label, r.center, ink, anchor="center", shadow=False); continue
                folder, files, _ = fr["found"][k]
                box = pygame.Rect(r.x + 26, r.y + 21, 36, 36)
                pygame.draw.rect(self.screen, ink, box, 3, border_radius=6)
                if k in fr["pick"]:
                    pygame.draw.lines(self.screen, (60, 170, 90), False, [(box.x + 7, box.y + 18), (box.x + 15, box.y + 27), (box.x + 30, box.y + 8)], 5)
                text(self.screen, self.fonts(30, True), short(folder), (r.x + 86, r.y + 20), ink, maxw=r.w - 420, shadow=False)
                text(self.screen, self.fonts(26), f"{files:,} game files", (r.right - 30, r.y + 24), ink, anchor="topright", shadow=False)
            self.draw_hints([("a", "Continue" if fr["sel"] > n else "Choose" if fr["sel"] == n else "Tick"), ("b", "Back")])
        elif page == "browse":
            self.draw_header("Choose the folder your games are in", f"In {short(fr['bdir'])}" if fr["bdir"] else "Drives")
            rows = self.browse_rows(); sel = fr["bsel"]; top = max(0, min(sel - ROWS // 2, len(rows) - ROWS))
            for k in range(top, min(len(rows), top + ROWS)):
                kind, name = rows[k]; on = sel == k
                r = pygame.Rect(260, 200 + (k - top) * 92, W - 520, 78)
                rrect(self.screen, (230, 232, 240) if on else (45, 48, 64), r, 18)
                ink = (20, 22, 30) if on else (235, 238, 245)
                if kind == "use":
                    text(self.screen, self.fonts(32, True), "Use this folder", r.center, ink, anchor="center", shadow=False)
                elif kind == "up":
                    text(self.screen, self.fonts(30), "‹  Up one folder", (r.x + 40, r.y + 20), ink, shadow=False)
                else:
                    text(self.screen, self.fonts(30, True), short(name) if fr["bdir"] == "" else name, (r.x + 40, r.y + 20), ink,
                         maxw=r.w - 120, shadow=False)
                    text(self.screen, self.fonts(30), "›", (r.right - 40, r.y + 20), ink, anchor="topright", shadow=False)
            if not fr["blist"]:
                mid("No folders in here.", 200 + len(rows) * 92 + 40, 30, (190, 195, 210))
            kind = rows[sel][0]
            self.draw_hints([("a", {"use": "Use this folder", "up": "Up", "dir": "Open"}[kind]), ("b", "Back")])
        elif page == "working":
            self.draw_header("Getting everything ready", "Set up: this takes a few minutes")
            for k, (key, title, status, note) in enumerate(fr["steps"]):
                y = 230 + k * 100
                mark = {"waiting": "·", "running": "…", "done": "✓", "failed": "!"}[status]
                col = {"waiting": (150, 155, 175), "running": (255, 255, 255), "done": (120, 210, 140), "failed": (255, 170, 120)}[status]
                text(self.screen, self.fonts(36, True), mark, (330, y), col, anchor="midtop")
                text(self.screen, self.fonts(34, True), title, (380, y), col)
                sub = fr["line"] if status == "running" and fr["line"] else note
                if sub: text(self.screen, self.fonts(26), sub, (382, y + 46), (190, 195, 210), maxw=1300)
        elif page == "art":
            pics, mb = fr["art"]
            self.draw_header("Box art", "Download box art" if fr.get("art_only") else "Set up")
            mid("Download box art for your games?", 380, 44, (255, 255, 255), True)
            mid(f"{setup.amount(pics, mb)}. They download in the background while you play.", 470)
            self.draw_hints([("a", "Download"), ("b", "Not now")])
        elif page == "login":
            self.draw_header("Start on login", "Set up")
            mid("Start Insert Coin when you log in?", 380, 44, (255, 255, 255), True)
            mid("Like a console: turn the computer on and your games are there.", 470)
            mid("Change it later with insert-coin --autostart on or off.", 524, 28, (190, 195, 210))
            self.draw_hints([("a", "Yes"), ("b", "No")])
        elif page == "done":
            self.draw_header("Ready", "Set up")
            games = fr.get("added", fr["quick"])
            mid("You're ready to play!", 330, 48, (255, 255, 255), True)
            mid(f"{games:,} games are in your library." if games else "Your library is ready.", 440)
            if fr["tests"]:
                again = fr.get("again", 0)
                mid(f"{fr['tests']:,} games are being test-started in the background" + (
                    f" ({again:,} of them to check again);" if again else ";"), 520)
                mid("they appear as they pass, and you can play meanwhile.", 574)
            if fr.get("want_art"): mid("Box art downloads in the background too.", 654)
            self.draw_hints([("a", "Let's play"), ("b", "Back")])
