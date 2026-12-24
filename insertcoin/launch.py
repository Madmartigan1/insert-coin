"""Starting games: RetroArch, the built-in player, or a browser."""
import os, pygame, signal, subprocess, sys, time, urllib.parse
from pygame._sdl2 import controller as sdlc
from paths import APPDIR, CORES_DIR, HERE, LOGDIR
from insertcoin.bios import needs_missing, neogeo_bios_missing
from insertcoin import mugen, mugenpad, procs, window
from insertcoin.coreinstall import own_core
from insertcoin.snes import chip_core
from insertcoin.logs import log
from insertcoin.cores import CORES, core_file, core_short, is_builtin, safe_options
from insertcoin.coreopts import use_safe_options
from insertcoin.settings import retroarch_installed
from insertcoin.controllers import controller_style, sdl_controller_update
from insertcoin.names import split_archive
from insertcoin.web import (FLASH_PAGE, NEED_BROWSER, RUFFLE, WebGame, browser_command, close_browser, close_stale_browsers,
                             find_browser, is_firefox, serve_folder)
from insertcoin.flashinput import FLASH_DEVTOOLS_INPUT, FlashPad, PageInput

LAUNCH_CFG = """# Written by Insert Coin: controller shortcuts while a game runs
# Select + Start opens RetroArch's menu (Quick Menu > Resume / Close Content), like the built-in player's pause
# menu; Close Content then returns to Insert Coin (only for games started from the command line, i.e. by us).
input_quit_gamepad_combo = "0"
input_menu_toggle_gamepad_combo = "4"
quit_on_close_content = "2"
quit_press_twice = "false"
video_fullscreen = "true"
"""
# Added for `--windowed` (testing): a window, and nothing of this saved into retroarch.cfg
LAUNCH_CFG_WINDOWED = """video_fullscreen = "false"
config_save_on_exit = "false"
"""


REPO = "github.com/Madmartigan1/insert-coin"
SAFE_KEPT = "This game crashed with the usual graphics, so Insert Coin switched it to the safe ones (a bit slower)"
SAFE_WAIT = 10        # seconds: a crash sooner than this happened as the game started
CRASHED = ("The game stopped with an error - Insert Coin can't fix that from here; insert-coin --log shows the details\n"
           f"Up for a challenge? Insert Coin is open source: help fix it at {REPO}")


def keep_previous(log_file):
    """The last game's log becomes "-previous", if it can: there may be none yet, and Windows won't rename one that a
    game still running has open (left over when Insert Coin was ended in Task Manager; up to 1.2.3 that was a crash)."""
    try: os.replace(log_file, log_file.replace("-last.log", "-previous.log"))
    except OSError: pass


def after_game(took, quit_by_user, files_missing, g, failed=False):
    """What to tell the player when a game ended badly, or None: a BIOS it needs is missing, it closed straight
    away, FinalBurn Neo reported files missing (a Neo Geo game may lack the BIOS too), or (failed: the player
    exited with an error or crashed) it stopped with an error later on, which used to end with no word at all."""
    if took < 3 and not quit_by_user:
        bios = needs_missing(g.core, g.path)
        if bios: return f"This game needs {bios.title} ({bios.file}) - see insert-coin --bios"
        return "The game closed straight away - it may need a different core"
    if files_missing:
        return ("Files are missing for this game; so is the Neo Geo BIOS (see insert-coin --bios)"
                if neogeo_bios_missing() else "FinalBurn Neo says some of this game's files are missing")
    if failed and not quit_by_user: return CRASHED
    return None


class Launcher:

    def launch(self, g):
        if isinstance(g, WebGame): return self.launch_browser(g)
        if isinstance(g, mugen.MugenGame): return self.launch_mugen(g)
        if not g.core:
            self.err("No core is set for this game yet - assign one in RetroArch"); return
        if not os.path.exists(split_archive(g.path)[0]):
            self.err("ROM file not found"); return
        engine = (self.settings.get("engine") or not retroarch_installed()) and is_builtin(g.core)
        if not engine and not retroarch_installed():
            self.err("This game's core isn't one the built-in player runs, and RetroArch isn't installed"); return
        who = "Built-in player" if engine else "RetroArch"
        self.sfx.play("coin"); self.draw(); self.splash(g, engine)
        self.sfx.finish(); self.sfx.close()                          # hand the audio device to the game
        os.makedirs(APPDIR, exist_ok=True); os.makedirs(LOGDIR, exist_ok=True)
        with open(f"{APPDIR}/launch.cfg", "w") as f:
            f.write(LAUNCH_CFG.replace('video_fullscreen = "true"\n', "") + LAUNCH_CFG_WINDOWED if self.windowed else LAUNCH_CFG)
        window.let_next_window_in()                                   # Windows: the game's window may take the front
        pygame.display.quit(); self.release_pads()
        kind = "engine" if engine else "retroarch"
        t0 = time.time(); ralog = f"{LOGDIR}/{kind}-last.log"; rc = None; safe_kept = False
        run_core, chip_note = own_core(g.core), ""
        if engine:                                                   # a chip game Mesen-S would get stuck on: Snes9x
            instead, _, chip_note = chip_core(g.core, g.path)
            if instead: run_core = own_core(instead)
        log.info("Launch (%s): %s | %s%s%s | %s", who, g.label, core_file(run_core),
                 " (Insert Coin's copy)" if engine and run_core.startswith(CORES_DIR + "/") else "",
                 f" ({chip_note})" if chip_note else "", g.path)
        try:
            keep_previous(ralog)
            if engine:
                rc = self.run_engine(run_core, g, ralog)
                if procs.crashed(rc) and time.time() - t0 < SAFE_WAIT and safe_options(run_core):
                    rc, t0, safe_kept = self.retry_safe(run_core, g, ralog, rc, t0)
                if rc and time.time() - t0 < 10 and not retroarch_installed():
                    log.warning("Built-in player could not start it (exit %s); RetroArch isn't installed to try instead", rc)
                elif rc and time.time() - t0 < 10:                   # didn't start: let RetroArch try it instead
                    log.warning("Built-in player could not start it (exit %s), trying RetroArch", rc)
                    try:
                        errs = [ln.rstrip() for ln in open(ralog, errors="replace") if "[ERROR]" in ln]
                        for ln in errs[-5:]: log.warning("  engine: %s", ln)
                    except Exception: pass
                    engine, who, kind = False, "RetroArch", "retroarch"
                    ralog = f"{LOGDIR}/retroarch-last.log"; t0 = time.time()
                    keep_previous(ralog)
            if not engine:
                rc = subprocess.run(["retroarch", "--verbose", f"--log-file={ralog}", "-L", g.core, g.path,
                                     f"--appendconfig={APPDIR}/launch.cfg"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        except Exception as e:
            self.err(f"Could not start {who}: {e}")
        took = time.time() - t0
        how = ("ended normally" if rc == 0 else f"was killed by {procs.crash_text(rc)} (crash)" if procs.crashed(rc)
               else f"exited with code {rc}" if rc is not None else "did not start")
        (log.info if rc == 0 else log.warning)("%s %s after %d min %02d s (log: %s)", who, how, took // 60, took % 60, ralog)
        if rc:                                                       # keep the clues next to the event
            try:
                errs = [ln.rstrip() for ln in open(ralog, errors="replace") if "[ERROR]" in ln or "[WARN]" in ln]
                for ln in errs[-15:]: log.warning("  %s: %s", kind, ln)
            except Exception: pass
        if engine and rc == 0 and took >= 3:
            try: self.lib.add_history(g)
            except Exception as e: log.warning("Could not update Recently Played: %s", e)
        elif not engine and rc is not None and took >= 3:
            try: self.lib.played_in_retroarch(g)
            except Exception as e: log.warning("Could not update Recently Played: %s", e)
        if rc is not None and took >= 3:
            try: self.lib.note_launch(g, t0)                        # so browser games sort into Recently Played
            except Exception as e: log.warning("Could not note the launch: %s", e)
        self.back_from_game()
        quit_by_user, files_missing = False, False
        if engine:
            try:
                with open(ralog, errors="replace") as f: text = f.read()
                quit_by_user = "Quit chosen from the game menu" in text
                files_missing = "[FBNeo]" in text and "is required" in text   # FinalBurn Neo: the set lacks files
            except OSError: pass
        msg = after_game(took, quit_by_user, files_missing, g, failed=bool(rc)) or (SAFE_KEPT if safe_kept else None)
        if msg: self.err(msg, 10.0 if "\n" in msg else 2.0)            # two lines take longer to read

    def run_engine(self, run_core, g, ralog):
        with open(ralog, "w") as out:
            return subprocess.run([sys.executable, f"{HERE}/engine.py", run_core, g.path, "--title", g.title]
                                  + (["--system", g.db] if g.db else []) + (["--windowed"] if self.windowed else []),
                                  stdout=out, stderr=subprocess.STDOUT).returncode

    def retry_safe(self, run_core, g, ralog, rc, t0):
        """The core crashed as the game started: once more with the core's safe settings for this game only (N64:
        software graphics). Kept if it gets past the start, else undone. Returns (exit code, start time, kept)."""
        pairs = safe_options(run_core)
        inner = split_archive(g.path)[1]
        game = os.path.splitext(os.path.basename(inner or g.path))[0]
        undo = use_safe_options(CORES[core_file(run_core)].name, game, pairs)
        if not undo: return rc, t0, False                           # it had them already: they don't help
        what = ", ".join(f"{k} = {v}" for k, v in pairs)
        log.warning("Built-in player crashed as the game started (%s); trying again with %s", procs.crash_text(rc), what)
        os.replace(ralog, ralog.replace("-last.log", "-previous.log"))
        t0 = time.time(); rc = self.run_engine(run_core, g, ralog)
        if procs.crashed(rc) and time.time() - t0 < SAFE_WAIT:
            undo(); log.warning("It crashed with %s too: back to the usual settings", what)
            return rc, t0, False
        log.info("Kept for this game: %s (undo: insert-coin --options %s %s --game \"%s\")", what,
                 core_short(run_core), " ".join(f"{k}=" for k, _ in pairs), game)
        return rc, t0, True

    def back_from_game(self):
        """The game has ended: screen, controllers (they may have changed), sound, and the lists back."""
        pygame.display.init(); self.open_display(); self.rescan_pads(); self.sfx.open()     # (open_display: to the front)
        self.img.cache.clear(); self.prev_bg = None
        pygame.event.clear(); self.hold.clear()
        self.lists_back()

    def lists_back(self):
        """Favorites and Recently Played again after a game, staying on the same system and game."""
        sid, gid = self.sys["id"], self.cur_gi()
        self.lib.refresh_specials()
        self.si = next((i for i, s in enumerate(self.lib.systems) if s["id"] == sid), 0); self.gi[sid] = gid

    def launch_browser(self, g):
        """A browser game: serve its folder on 127.0.0.1 (a random port, nothing reachable from outside), open the
        start page full-screen in its own browser profile, and watch the controllers for Select + Start, which
        closes the browser and comes back here. The page itself reads the pad through the Gamepad API."""
        if not os.path.isfile(g.path): self.err("Game file not found"); return
        br = find_browser()
        if not br: self.err(NEED_BROWSER); return
        if g.flash and not os.path.isfile(f"{RUFFLE}/ruffle.js"):
            self.err("Flash games need Ruffle - see the README (Browser and Flash games)"); return
        self.sfx.play("coin"); self.draw(); self.splash(g, web=True)
        self.sfx.finish(); self.sfx.close()
        os.makedirs(LOGDIR, exist_ok=True)
        ralog = f"{LOGDIR}/browser-last.log"
        close_stale_browsers()                                      # first: one left open still has the log open
        keep_previous(ralog)
        server = rc = job = None; quit_by_user = False; t0 = time.time()
        try:
            flashpad = None                                         # Chrome-family browsers: genuine input via DevTools
            if FLASH_DEVTOOLS_INPUT and g.flash and not is_firefox(br) and not procs.WINDOWS:   # (fds 3/4: Linux)
                flashpad = FlashPad(PageInput(), g.buttons)
            server = serve_folder(g.folder, (g.start, g.title, g.buttons, flashpad is not None) if g.flash else None)
            url = f"http://127.0.0.1:{server.server_address[1]}/" + (FLASH_PAGE if g.flash else urllib.parse.quote(g.start))
            cmd = browser_command(br, url, self.windowed) + (["--remote-debugging-pipe"] if flashpad else [])
            log.info("Launch (browser, %s): %s | %s", os.path.basename(br), g.label, g.path)
            self.leave_screen_to_browser()
            with open(ralog, "w") as out:
                if flashpad:                                        # the pipe goes to the browser as fds 3 and 4
                    proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
                                            close_fds=False, preexec_fn=flashpad.xin.child_fds)
                    flashpad.xin.connected()
                else:
                    proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, **procs.on_its_own(),
                                            **procs.ends_with_me())
                    job = procs.tie_to_me(proc)             # this browser only: it never outlives Insert Coin
                quit_by_user = self.watch_quit_combo(proc, flashpad, server.quit_asked)
                how = "Esc" if server.quit_asked.is_set() else "Select + Start"
                if quit_by_user: log.info("%s: closing the browser", how)
                if quit_by_user and procs.WINDOWS:
                    close_browser(proc.pid)
                elif quit_by_user:
                    for sig, wait in ((signal.SIGTERM, 4), (signal.SIGKILL, 2)):
                        try: os.killpg(proc.pid, sig)
                        except ProcessLookupError: break
                        try: proc.wait(wait); break
                        except subprocess.TimeoutExpired: pass
                rc = proc.wait()
        except Exception as e:
            self.err(f"Could not start the browser: {e}"); log.exception("Browser game failed")
        finally:
            if server: server.shutdown(); server.server_close()
            procs.untie(job)
            if flashpad:
                log.info("Flash input sent: %s", ", ".join(f"{k} x{n}" for k, n in sorted(flashpad.xin.stats.items())) or "nothing")
                flashpad.xin.close()
        took = time.time() - t0
        log.info("Browser game ended after %d min %02d s (%s, exit %s)", took // 60, took % 60,
                 how if quit_by_user else "browser closed", rc)
        if rc is not None and took >= 3:
            try: self.lib.note_launch(g, t0)
            except Exception as e: log.warning("Could not update Recently Played: %s", e)
        if self.screen_hidden: self.screen_back_from_browser()
        elif not pygame.display.get_init(): self.back_from_game()
        else: self.sfx.open()
        if rc is not None and took < 3 and not quit_by_user: self.err("The browser closed straight away - see browser-last.log")

    def launch_mugen(self, g):
        """A MUGEN game (Windows): start its own program, and watch the controllers for Select + Start, which closes it
        and comes back here. The game reads the pad and the keyboard itself, Esc included."""
        if not os.path.isfile(g.path): self.err("Game file not found"); return
        self.sfx.play("coin"); self.draw(); self.splash(g, web=True)
        self.sfx.finish(); self.sfx.close()
        os.makedirs(LOGDIR, exist_ok=True)
        ralog = f"{LOGDIR}/mugen-last.log"; keep_previous(ralog)
        rc = job = None; quit_by_user = False; t0 = time.time()
        try:
            log.info("Launch (%s): %s | %s", g.engine, g.label, g.path)
            log.info("Player 1's buttons: %s", mugenpad.set_up(g))
            self.leave_screen_to_browser()
            with open(ralog, "w") as out:
                proc = subprocess.Popen(**mugen.command(g), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                        **procs.on_its_own(), **procs.ends_with_me())
                job = procs.tie_to_me(proc)                         # this game only: it never outlives Insert Coin
                quit_by_user = self.watch_quit_combo(proc)
                if quit_by_user:
                    log.info("Select + Start: closing the game"); t = time.time()
                    close_browser(proc.pid)                         # its window is asked to close; forced only if it stays
                    log.info("The game closed in %.1f s", time.time() - t)
                rc = proc.wait()
        except Exception as e:
            self.err(f"Could not start the game: {e}"); log.exception("MUGEN game failed")
        finally: procs.untie(job)
        took = time.time() - t0
        log.info("MUGEN game ended after %d min %02d s (%s, exit %s)", took // 60, took % 60,
                 "Select + Start" if quit_by_user else "closed in the game", rc)
        if rc is not None and took >= 3:
            try: self.lib.note_launch(g, t0)
            except Exception as e: log.warning("Could not update Recently Played: %s", e)
        if self.screen_hidden: self.screen_back_from_browser()
        elif not pygame.display.get_init(): self.back_from_game()
        else: self.sfx.open()
        if rc is not None and took < 3 and not quit_by_user:
            self.err("The game closed straight away - try starting it from its own folder")

    screen_hidden = False

    def leave_screen_to_browser(self):
        """The browser takes the screen. Linux: Insert Coin closes its window, and reads the controllers through SDL
        directly meanwhile. Windows: SDL there only sees the controllers through a window's messages, so the window
        is hidden instead and its messages kept flowing (watch_quit_combo); closed, Select + Start was never seen,
        and every press made in the browser cost a window object that was never given back."""
        if not procs.WINDOWS: pygame.display.quit(); return
        from pygame._sdl2.video import Window
        background_pads(True); window.let_next_window_in()          # the browser may take the front
        Window.from_display_module().hide(); self.screen_hidden = True

    def screen_back_from_browser(self):
        from pygame._sdl2.video import Window
        background_pads(False)
        w = Window.from_display_module(); w.show(); w.focus()
        self.screen_hidden = False
        self.rescan_pads(); self.sfx.open(); pygame.event.clear(); self.hold.clear()
        self.lists_back()

    def watch_quit_combo(self, proc, flash=None, asked=None):
        """While the browser runs (Insert Coin has no window then, so no events): read the controllers directly,
        and return True when Select + Start (Back + Start, Share + Options...) is held on any of them.
        asked: an Event the Flash page sets for Esc, which returns True as well.
        flash: a FlashPad that turns the pad into keys and a mouse, used only while the game's window is active."""
        update = pygame.event.clear if self.screen_hidden else sdl_controller_update()   # hidden window: its messages
        pads = [(c, self.pad_style.get(c.as_joystick().get_instance_id(), "xbox")) for c in self.pads.values()]
        n = sdlc.get_count(); last_check = time.time(); ready = False; ready_at = 0
        BACK, START = pygame.CONTROLLER_BUTTON_BACK, pygame.CONTROLLER_BUTTON_START
        try:
            while proc.poll() is None:
                time.sleep(0.016 if flash else 0.03)
                if asked and asked.is_set(): return True
                if not update: continue
                update()
                if time.time() - last_check > 2:                    # a pad plugged in while the game runs
                    last_check = time.time()
                    if sdlc.get_count() != n:
                        n = sdlc.get_count(); pads = []
                        for i in range(n):
                            try:
                                if sdlc.is_controller(i):
                                    c = sdlc.Controller(i); j = c.as_joystick()
                                    pads.append((c, controller_style(c.name, j.get_guid())))
                            except Exception: pass
                for c, _ in pads:
                    try:
                        if c.get_button(BACK) and c.get_button(START): return True
                    except Exception: pass
                if flash:
                    if time.time() - ready_at > (3 if ready else 0.5):  # find the page; then re-check its size
                        ready_at = time.time()
                        was = ready
                        try: ready = flash.xin.measure() if ready else flash.xin.attach()
                        except Exception: ready = False
                        if ready and not was: log.info("Flash: pad controls ready")
                    if ready: flash.tick(pads)
            return False
        finally:
            if flash: flash.release()


def background_pads(on):
    """Windows: let SDL read the controllers while another program's window is in front (the browser's)."""
    try:
        from insertcoin import padinfo
        import ctypes as C
        lib = padinfo.sdl(); lib.SDL_SetHint.argtypes = [C.c_char_p, C.c_char_p]
        lib.SDL_SetHint(b"SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", b"1" if on else b"0")
    except Exception as e: log.warning("Could not set the controllers to background reading: %s", e)
