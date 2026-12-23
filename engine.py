#!/usr/bin/env python3
"""Insert Coin's own game player (experimental): runs a libretro core directly, without RetroArch.

libretro is the small, MIT-licensed interface that emulator cores (Mesen, FBNeo, MAME 2003-Plus, ...)
speak. This file is the "frontend" side of it: it loads a core, gives it the game, shows its picture,
plays its sound, feeds it the controllers and keeps its save files.

    engine.py CORE ROM [--title NAME] [--system PLAYLIST] [--windowed] [--frames N --shot FILE.png]

ROM may be a plain file, a zip, or RetroArch-style "archive.zip#file.nes".
In a game: Select + Start (or Esc) pauses and opens a small menu: Resume / Save state / Load state /
Controls (arcade games) / Disc (games on several discs) / Quit game. Save states: 4 slots per game, each with a picture and the date.
Picture (sharp / smoothed / scanlines) is chosen there too, for every game of that system (--system,
the playlist name; the core's name without it). Quitting keeps a Continue point (after ~10 s of play); the next start asks Continue / Start over / Not now.
Controls changes which button does what, for this game only (saved per game). The keyboard is
also passed to the core, so e.g. Tab opens MAME's own menu in arcade games.

Testing: --press NAME@FIRST-LAST holds a button during those frames (a RetroPad name such as
"start" or "b", or a keyboard key such as "tab"); repeat it for more presses.
--probe runs the game as fast as it can, with no sound, saves or controllers, looks at every 30th frame and
ends with "Probe: N of M frames lit" (how Insert Coin checks that a newly found game starts).

Cores that draw in software (NES, SNES, Mega Drive, Game Boy, arcade, Neo Geo...) hand over each frame in
memory. Cores that draw with OpenGL on the graphics card (Mupen64Plus-Next for the N64) get a window-less
OpenGL context; their frames are copied back and then shown the same way (see insertcoin/glvideo.py).
"""
import contextlib, ctypes as C, hashlib, os, re, sys, time, json, shutil, struct, tempfile, threading, unicodedata, zipfile

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame
from pygame._sdl2 import controller as sdlc
from pygame._sdl2 import audio as sdla

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:     # also when loaded with runpy (docs/make_screenshots.py)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import RA, APPDIR, SAVES, STATES, SYSTEM, CONFDIR, PICTURE, native
from insertcoin.cores import has_face_turbo, has_states, has_turbo, is_arcade, needs_ascii_path, state_warmup, stick_is_dpad
from insertcoin import raremap
from insertcoin.systems import FRIENDLY
from insertcoin import glvideo
from insertcoin import idlepads, padinfo, players, window
from insertcoin import coreopts
from insertcoin import sevenzip as seven_zip
W, H = 1920, 1080

def split_archive(path):
    """RetroArch's 'archive.zip#file.nes' -> ('archive.zip', 'file.nes'). Only a '#' straight after .zip / .7z
    counts: folder names may contain '#' themselves (e.g. '# Translations #')."""
    m = re.search(r"(?i)\.(zip|7z)#", path)
    return (path[:m.end() - 1], path[m.end():]) if m else (path, "")

def archive_names(path):
    """The files inside a .zip or .7z. Zips Python can't read (e.g. 'Corrupt extra field', written by some old
    zip tools; the files themselves are fine) are read with 7-Zip, like the scanner does."""
    if path.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(path) as z: return z.namelist()
        except zipfile.BadZipFile: pass
    out = sevenzip("l", "-slt", "-ba", path).decode(errors="replace")
    return [ln[7:] for ln in out.splitlines() if ln.startswith("Path = ")]

def archive_read(path, inner):
    if path.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(path) as z: return z.read(inner)
        except zipfile.BadZipFile: pass
    return sevenzip("e", "-so", path, inner)

def sevenzip(*args):
    """.7z archives are opened with the 7-Zip program (insertcoin.sevenzip finds it)."""
    cmd = seven_zip.command(*args)
    if not cmd: raise SystemExit(f"[ERROR] This game's archive needs 7-Zip to open: install it ({seven_zip.HOW})")
    import subprocess
    r = subprocess.run(cmd, capture_output=True, **seven_zip.HIDDEN)
    if r.returncode: raise SystemExit(f"[ERROR] 7-Zip could not read {os.path.basename(args[-2] if args[0] == 'e' else args[-1])}")
    return r.stdout

def log(level, msg): print(f"[{level}] {msg}", flush=True)

# ---------------------------------------------------------------- libretro definitions
class SystemInfo(C.Structure):
    _fields_ = [("library_name", C.c_char_p), ("library_version", C.c_char_p), ("valid_extensions", C.c_char_p),
                ("need_fullpath", C.c_bool), ("block_extract", C.c_bool)]

class Geometry(C.Structure):
    _fields_ = [("base_width", C.c_uint), ("base_height", C.c_uint), ("max_width", C.c_uint),
                ("max_height", C.c_uint), ("aspect_ratio", C.c_float)]

class Timing(C.Structure):
    _fields_ = [("fps", C.c_double), ("sample_rate", C.c_double)]

class AVInfo(C.Structure):
    _fields_ = [("geometry", Geometry), ("timing", Timing)]

class GameInfo(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]

class Variable(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_char_p)]

# core options, versions 1 and 2 (libretro.h): labelled values, help texts, categories
class OptValue(C.Structure):
    _fields_ = [("value", C.c_char_p), ("label", C.c_char_p)]

OPT_VALUES_MAX = 128

class OptDefV1(C.Structure):
    _fields_ = [("key", C.c_char_p), ("desc", C.c_char_p), ("info", C.c_char_p),
                ("values", OptValue * OPT_VALUES_MAX), ("default_value", C.c_char_p)]

class OptCategory(C.Structure):
    _fields_ = [("key", C.c_char_p), ("desc", C.c_char_p), ("info", C.c_char_p)]

class OptDefV2(C.Structure):
    _fields_ = [("key", C.c_char_p), ("desc", C.c_char_p), ("desc_categorized", C.c_char_p), ("info", C.c_char_p),
                ("info_categorized", C.c_char_p), ("category_key", C.c_char_p),
                ("values", OptValue * OPT_VALUES_MAX), ("default_value", C.c_char_p)]

class OptionsV2(C.Structure):
    _fields_ = [("categories", C.POINTER(OptCategory)), ("definitions", C.POINTER(OptDefV2))]

class OptionsIntl(C.Structure):                              # _INTL: the English list, and one in the user's language
    _fields_ = [("us", C.c_void_p), ("local", C.c_void_p)]

class OptDisplay(C.Structure):
    _fields_ = [("key", C.c_char_p), ("visible", C.c_bool)]

OPT_UPDATE_T = C.CFUNCTYPE(C.c_bool)                          # the core's "options changed, update what's shown"


def _s(b): return (b or b"").decode(errors="replace").strip()


def read_option_values(arr):
    out = []
    for v in arr:
        if not v.value: break
        out.append((_s(v.value), _s(v.label) or _s(v.value)))
    return out


def read_options_v1(ptr):
    """SET_CORE_OPTIONS: an array of definitions ending with a NULL key."""
    arr = C.cast(ptr, C.POINTER(OptDefV1)); out = []; i = 0
    while arr[i].key:
        d = arr[i]; vals = read_option_values(d.values)
        out.append(coreopts.Option(_s(d.key), _s(d.desc) or _s(d.key), _s(d.info), "", vals,
                                   _s(d.default_value) or (vals[0][0] if vals else "")))
        i += 1
    return out


def read_options_v2(ptr):
    """SET_CORE_OPTIONS_V2: categories + definitions, both arrays ending with a NULL key."""
    o = C.cast(ptr, C.POINTER(OptionsV2))[0]; cats = {}; out = []; i = 0
    while o.categories and o.categories[i].key:
        c = o.categories[i]; cats[_s(c.key)] = (_s(c.desc), _s(c.info)); i += 1
    i = 0
    while o.definitions and o.definitions[i].key:
        d = o.definitions[i]; vals = read_option_values(d.values); cat = _s(d.category_key)
        grouped = cat in cats
        out.append(coreopts.Option(_s(d.key), (grouped and _s(d.desc_categorized)) or _s(d.desc) or _s(d.key),
                                   (grouped and _s(d.info_categorized)) or _s(d.info), cat, vals,
                                   _s(d.default_value) or (vals[0][0] if vals else "")))
        i += 1
    return out, cats


class InputDescriptor(C.Structure):
    _fields_ = [("port", C.c_uint), ("device", C.c_uint), ("index", C.c_uint), ("id", C.c_uint),
                ("description", C.c_char_p)]

class Message(C.Structure):
    _fields_ = [("msg", C.c_char_p), ("frames", C.c_uint)]

class MessageExt(C.Structure):
    _fields_ = [("msg", C.c_char_p), ("duration", C.c_uint), ("priority", C.c_uint), ("level", C.c_int),
                ("target", C.c_int), ("type", C.c_int), ("progress", C.c_int8)]

# Disc control (libretro.h, retro_disk_control_callback / _ext_callback): how a core lets the frontend open the
# disc tray and put another disc of the game in, like the lid of a PlayStation.
_DC = dict(set_eject_state=C.CFUNCTYPE(C.c_bool, C.c_bool), get_eject_state=C.CFUNCTYPE(C.c_bool),
           get_image_index=C.CFUNCTYPE(C.c_uint), set_image_index=C.CFUNCTYPE(C.c_bool, C.c_uint),
           get_num_images=C.CFUNCTYPE(C.c_uint), replace_image_index=C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p),
           add_image_index=C.CFUNCTYPE(C.c_bool))
_DC_EXT = dict(set_initial_image=C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_char_p),
               get_image_path=C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_char_p, C.c_size_t),
               get_image_label=C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_char_p, C.c_size_t))

class DiskControl(C.Structure):
    _fields_ = list(_DC.items())

class DiskControlExt(C.Structure):
    _fields_ = list(_DC.items()) + list(_DC_EXT.items())

ENV_T = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO_T = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
SAMPLE_T = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH_T = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL_T = C.CFUNCTYPE(None)
STATE_T = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)
LOG_ARGS = 8                                            # printf arguments a core's log line can fill in
# retro_log_printf_t is printf-style: (level, fmt, ...). On x86-64 (Linux's System V calling convention, and
# Windows' too) the first variadic integer/pointer arguments travel in the same registers, and later ones in the
# same stack slots, as fixed arguments would; so a callback declared with extra pointer-sized arguments receives
# them. Only those the format names are used (see format_core_log); floating-point ones travel elsewhere and are
# shown as "…". Unused slots hold leftovers and are never read.
LOG_T = C.CFUNCTYPE(None, C.c_int, C.c_char_p, *([C.c_void_p] * LOG_ARGS))
LOG_SPEC = re.compile(rb"%([-+ #0]*)(\*|\d+)?(?:\.(\*|\d+))?(hh|h|ll|l|z|j|t|L|q)?([diouxXcsp%feEgGaA])")


def format_core_log(fmt, args):
    """A core's printf-style log line with its arguments filled in (%s, %d, %i, %u, %x, %X, %o, %c, %p and their
    width/length forms). Text arguments longer than 1,000 bytes are cut; floating-point arguments show as "…"."""
    out, k = [], 0
    def take():
        nonlocal k
        v = args[k] if k < len(args) else None; k += 1; return v or 0
    pos = 0
    for m in LOG_SPEC.finditer(fmt):
        out.append(fmt[pos:m.start()]); pos = m.end()
        flags, width, prec, size, conv = m.groups()
        if conv == b"%": out.append(b"%"); continue
        if width == b"*": width = str(C.c_int(take() & 0xFFFFFFFF).value).encode()
        if prec == b"*": prec = str(C.c_int(take() & 0xFFFFFFFF).value).encode()
        if conv in b"feEgGaA": out.append("…".encode()); continue      # in floating-point registers: not available
        v = take()
        if conv == b"s":
            s = (C.c_char_p(v).value or b"")[:1000] if v else b"(null)"     # up to its own end: never past it
            if prec is not None and prec.isdigit(): s = s[:int(prec)]
            if width and width.lstrip(b"-").isdigit():
                s = s.ljust(int(width)) if b"-" in (flags or b"") else s.rjust(int(width))
            out.append(s); continue
        if conv == b"c": v = v & 0xFF
        elif conv == b"p": conv = b"x"; flags = (flags or b"") + b"#"
        elif size not in (b"l", b"ll", b"z", b"j", b"t", b"q"):            # an int: 32 bits
            v &= 0xFFFFFFFF
            if conv in b"di": v = C.c_int(v).value
        elif conv in b"di": v = C.c_longlong(v).value
        spec = "%" + (flags or b"").decode() + (width or b"").decode() + ("." + prec.decode() if prec else "") + conv.decode()
        out.append((spec % v).encode())
    out.append(fmt[pos:])
    return b"".join(out)

DEVICE_JOYPAD, DEVICE_KEYBOARD, DEVICE_ANALOG = 1, 3, 5
ID_MASK = 256                                            # "all buttons as a bitmask" (GET_INPUT_BITMASKS)
MEMORY_SAVE_RAM = 0
# RetroPad ids: B Y SELECT START UP DOWN LEFT RIGHT A X L R L2 R2 L3 R3
B_, Y_, SELECT, START, UP, DOWN, LEFT, RIGHT, A_, X_, L_, R_, L2, R2, L3, R3 = range(16)
RETROPAD_NAMES = {"b": B_, "y": Y_, "select": SELECT, "start": START, "up": UP, "down": DOWN, "left": LEFT,
                  "right": RIGHT, "a": A_, "x": X_, "l": L_, "r": R_, "l2": L2, "r2": R2, "l3": L3, "r3": R3}
# the buttons a game can have, in the order the Controls screen lists them (the d-pad isn't remappable)
REMAPPABLE = [B_, A_, Y_, X_, L_, R_, L2, R2, L3, R3, SELECT, START]
GENERIC_NAMES = {B_: "B", A_: "A", Y_: "Y", X_: "X", L_: "L", R_: "R", L2: "L2", R2: "R2", L3: "L3", R3: "R3",
                 SELECT: "Select", START: "Start"}
# what each RetroPad button is called on the controller in your hand (they sit by position: B bottom, A right,
# Y left, X top)
PAD_LABELS = {
    "xbox": {B_: "A", A_: "B", Y_: "X", X_: "Y", L_: "LB", R_: "RB", L2: "LT", R2: "RT", L3: "LS", R3: "RS",
             SELECT: "Back", START: "Start"},
    "playstation": {B_: "\u2715", A_: "\u25cb", Y_: "\u25a1", X_: "\u25b3", L_: "L1", R_: "R1", L2: "L2", R2: "R2",
                    L3: "L3", R3: "R3", SELECT: "Select", START: "Start"},
    "nintendo": {B_: "B", A_: "A", Y_: "Y", X_: "X", L_: "L", R_: "R", L2: "ZL", R2: "ZR", L3: "LS", R3: "RS",
                 SELECT: "\u2212", START: "+"},
    "keyboard": {B_: "Z", A_: "X", Y_: "A", X_: "S", L_: "Q", R_: "W", L2: "-", R2: "-", L3: "-", R3: "-",
                 SELECT: "R-Shift", START: "Enter"},
}
PAD_LABELS["snes"] = {**PAD_LABELS["nintendo"], SELECT: "Select", START: "Start"}
PAD_LABELS["generic"] = PAD_LABELS["xbox"]


TURBO_ON, TURBO_OFF = 2, 2                               # frames: 15 presses a second at 60 frames a second


def turbo_bits(bits, frame, six_button=False, face=False):
    """Turbo buttons: while LB is held the bottom button (RetroPad B) is pressed and released over and over, and RB
    does the same for the right button (RetroPad A); with face, the left face button (RetroPad Y) is a turbo bottom
    button too and the top one (RetroPad X) a turbo right button. The turbo buttons themselves aren't passed on.
    In the PC Engine's 6-button mode they are buttons III-VI, so they're left alone."""
    left, right = 1 << L_ | (1 << Y_ if face else 0), 1 << R_ | (1 << X_ if face else 0)
    if six_button or not bits & (left | right): return bits
    on = frame % (TURBO_ON + TURBO_OFF) < TURBO_ON
    out = bits & ~(left | right)
    if on and bits & left: out |= 1 << B_
    if on and bits & right: out |= 1 << A_
    return out


def retro_keymap():
    """libretro key codes (SDL 1.2 numbering) -> pygame keys, for passing the keyboard to the core."""
    k = {c: c for c in list(range(32, 127)) + [8, 9, 13, 127]}   # printable keys, Backspace, Tab, Return, Delete
    k.pop(27, None)                                               # Esc belongs to Insert Coin (the pause menu)
    for i in range(10): k[256 + i] = getattr(pygame, f"K_KP{i}", None) or getattr(pygame, f"K_KP_{i}")
    k.update({266: pygame.K_KP_PERIOD, 267: pygame.K_KP_DIVIDE, 268: pygame.K_KP_MULTIPLY, 269: pygame.K_KP_MINUS,
              270: pygame.K_KP_PLUS, 271: pygame.K_KP_ENTER, 273: pygame.K_UP, 274: pygame.K_DOWN, 275: pygame.K_RIGHT,
              276: pygame.K_LEFT, 277: pygame.K_INSERT, 278: pygame.K_HOME, 279: pygame.K_END, 280: pygame.K_PAGEUP,
              281: pygame.K_PAGEDOWN, 303: pygame.K_RSHIFT, 304: pygame.K_LSHIFT, 305: pygame.K_RCTRL,
              306: pygame.K_LCTRL, 307: pygame.K_RALT, 308: pygame.K_LALT})
    for i in range(1, 16): k[281 + i] = getattr(pygame, f"K_F{i}")
    return k

# libretro pixel formats -> (bytes per pixel, surface depth, colour masks)
PIXFMT = {0: (2, 16, (0x7C00, 0x03E0, 0x001F, 0)),      # 0RGB1555 (the default)
          1: (4, 32, (0xFF0000, 0xFF00, 0xFF, 0)),       # XRGB8888
          2: (2, 16, (0xF800, 0x07E0, 0x001F, 0))}       # RGB565


# ---------------------------------------------------------------- sound
class AudioOut:
    """A small buffer between the core (which produces sound each frame) and the sound card. The core is
    run just fast enough to keep it filled, which also keeps the game at its own correct speed."""
    def __init__(self, rate):
        self.buf = bytearray(); self.lock = threading.Lock(); self.rate = rate; self.produced = 0; self.closing = False
        self.played = 0                                       # bytes of the game's sound the sound card took
        self.target = int(rate * 0.05) * 4                    # aim for ~50 ms of sound queued
        self.limit = self.target * 4
        self.dev = sdla.AudioDevice(None, False, int(round(rate)), sdla.AUDIO_S16, 2, 512, 0, self._feed)
        self.dev.pause(0)

    def _feed(self, dev, view):
        try:                                                  # runs on SDL's audio thread: never let it raise
            mv = memoryview(view); n = mv.nbytes
            if self.closing: mv[:] = bytes(n); return
            with self.lock:
                take = min(n, len(self.buf)); mv[:take] = self.buf[:take]; del self.buf[:take]; self.played += take
            if take < n: mv[take:] = bytes(n - take)
        except Exception:
            pass

    def push(self, data):
        with self.lock:
            self.buf += data; self.produced += len(data)
            if len(self.buf) > self.limit: del self.buf[:len(self.buf) - self.limit]

    def queued(self):
        return len(self.buf)


def sound_system():
    """Which sound system SDL plays through (pulseaudio, pipewire, alsa...), for the log."""
    try:
        lib = padinfo.sdl(); lib.SDL_GetCurrentAudioDriver.restype = C.c_char_p     # pygame-ce's own SDL
        return (lib.SDL_GetCurrentAudioDriver() or b"unknown").decode()
    except Exception: return "unknown"


# ---------------------------------------------------------------- the player
class Player:
    def __init__(self, core_path, rom, windowed=False, frames=None, shot=None, press=None, title=None, probe=False,
                 system=None):
        self.core_path, self.rom, self.frames_left, self.shot = core_path, rom, frames, shot
        self.probe = probe; self.lit = self.looked = 0                # --probe: frames looked at, and those not black
        self.lib = C.CDLL(core_path)
        self.keep = []                                        # ctypes objects the core holds pointers to
        self.opt_buf = {}; self.opt_update = None
        self.pixfmt = 0; self.rotation = 0; self.frame = None; self.surf = None
        self.running = True; self.audio = None; self.tmpdir = None
        self.paused = False; self.menu_sel = 0; self.combo_down = False
        self.mode = "pause"                                   # pause menu: "pause", "controls" or "wait" (for a button)
        self.descs = {}; self.remap = {}; self.ctl_sel = 0; self.wait_until = 0; self.style = "keyboard"
        self.fno = 0; self.turbo = self.turbo_face = False; self.six_button = set(); self.press = press or []; self.bits = [0]; self.sticks = []
        self.keymap = None; self.title = title; self.keys = (); self.held_keys = set()
        self.ran = 0; self.warming = False                     # frames the core has run; hidden start-up run (states)
        self.slot_sel = 0; self.slot_action = "save"; self.confirm_sel = 1; self.slot_pics = {}
        fp = pygame.font.match_font("ubuntu,notosans,dejavusans", bold=True)
        self.font = lambda n, _c={}: _c.setdefault(n, pygame.font.Font(fp, n))
        self.av = AVInfo()                                    # some cores report their size while loading
        self.system = system; self.scan_cache = {}
        self.ra_layout = {}; self.stick_dpad = stick_is_dpad(core_path)
        self.hw = None; self.gl = None                        # graphics-card cores (N64): see insertcoin/glvideo.py
        self.disk = None; self.disc_pick = 0                  # games on several discs: the core's disc control, if any

        flags = 0 if shot or probe else pygame.SCALED | (window.RESIZABLE if windowed else pygame.FULLSCREEN)
        if windowed and not (shot or probe): window.prepare((W, H))
        if not (shot or probe): window.set_icon()
        self.screen = pygame.display.set_mode((W, H), flags, vsync=0 if shot or probe else 1)
        if windowed and not (shot or probe): window.fit((W, H))    # not bigger than most of the screen
        pygame.display.set_caption("Insert Coin"); pygame.mouse.set_visible(False)
        if not (shot or probe): self.in_front = window.to_front()    # Windows: see insertcoin/window.py
        self.pads = []; self.lost = []; self.back = []; self.seated = False; self.open_pads()
        self.seated = True                                    # from now on players keep their seats (reseat)
        if self.pads: self.style = self.pads[0][1]

        self.info = SystemInfo(); self.lib.retro_get_system_info(C.byref(self.info))
        self.name = self.info.library_name.decode(errors="replace")
        log("INFO", f"Core: {self.name} {self.info.library_version.decode(errors='replace')}")
        self.opts = coreopts.Options(self.name, system, writable=self.interactive)
        self.cbs = [ENV_T(self.env), VIDEO_T(self.video), SAMPLE_T(self.sample), BATCH_T(self.batch),
                    POLL_T(self.poll), STATE_T(self.state)]
        self.log_cb = LOG_T(self.core_log)
        L = self.lib
        L.retro_load_game.restype = C.c_bool
        L.retro_get_memory_data.restype = C.c_void_p; L.retro_get_memory_size.restype = C.c_size_t
        L.retro_serialize_size.restype = C.c_size_t
        L.retro_serialize.restype = L.retro_unserialize.restype = C.c_bool
        L.retro_serialize.argtypes = L.retro_unserialize.argtypes = (C.c_void_p, C.c_size_t)
        # same order as RetroArch: environment first, then init, then the other callbacks (some cores need it)
        L.retro_set_environment(self.cbs[0])
        L.retro_init()
        L.retro_set_video_refresh(self.cbs[1])
        L.retro_set_audio_sample(self.cbs[2]); L.retro_set_audio_sample_batch(self.cbs[3])
        L.retro_set_input_poll(self.cbs[4]); L.retro_set_input_state(self.cbs[5])
        self.load_game()
        if self.interactive:                                  # for insert-coin --options (arcade cores list theirs only now)
            try: self.opts.save_catalogue()
            except OSError as e: log("WARN", f"Could not keep the core's option list: {e}")
        self.av = AVInfo(); L.retro_get_system_av_info(C.byref(self.av))
        g, t = self.av.geometry, self.av.timing
        if self.hw: self.start_gl()
        log("INFO", f"Video {g.base_width}x{g.base_height} aspect {g.aspect_ratio:.3f}, {t.fps:.3f} fps, sound {t.sample_rate:.0f} Hz")
        for port in range(2): L.retro_set_controller_port_device(port, DEVICE_JOYPAD)
        if not probe:
            try:
                self.audio = AudioOut(t.sample_rate)
                log("INFO", f"Sound: {sound_system()}")
            except Exception as e: log("WARN", f"No sound: {e}")
            self.load_sram()
        self.load_remap()
        self.keymap = {rk: pk for rk, pk in retro_keymap().items() if pk not in self.KEYS}   # pad keys stay pad keys
        self.clock = pygame.time.Clock()
        self.ask_sel = 0
        self.picture = self.load_picture()
        if self.interactive and self.can_save_state() and self.slot_time("continue") is not None:
            self.paused = True; self.mode = "ask"                  # "Continue where you left off?" before the game runs
            log("INFO", "Asking: continue or start over")

    @property
    def interactive(self):
        """A real game session (not a test start, a screenshot or a fixed number of frames)."""
        return not (self.probe or self.shot or self.frames_left is not None)

    # -- core options (insertcoin/coreopts.py): the player's choices per game and system, RetroArch's, the core's
    def opt_value(self, key):
        v = self.opts.value(key)
        if v is None: return None
        if key not in self.opt_buf or self.opt_buf[key].value != v.encode():
            self.opt_buf[key] = C.create_string_buffer(v.encode())
        return C.cast(self.opt_buf[key], C.c_char_p)

    # -- the environment callback: the core asks the frontend questions and tells it things
    def env(self, cmd, data):
        cmd &= 0xFFFF                                        # drop the "experimental" / "private" flags
        try:
            if cmd == 1:                                     # SET_ROTATION
                self.rotation = C.cast(data, C.POINTER(C.c_uint))[0] % 4; return True
            if cmd == 2: C.cast(data, C.POINTER(C.c_bool))[0] = False; return True     # GET_OVERSCAN
            if cmd == 3: C.cast(data, C.POINTER(C.c_bool))[0] = True; return True      # GET_CAN_DUPE
            if cmd == 6:                                     # SET_MESSAGE
                m = C.cast(data, C.POINTER(Message))[0]
                if m.msg: self.core_message(m.msg.decode(errors="replace"), m.frames / 60)
                return True
            if cmd == 7: self.running = False; return True   # SHUTDOWN
            if cmd == 8: return True                         # SET_PERFORMANCE_LEVEL
            if cmd in (9, 30, 31):                           # SYSTEM / CORE_ASSETS / SAVE directory
                d = SYSTEM if cmd != 31 else f"{SAVES}/{self.name}"
                os.makedirs(d, exist_ok=True)
                return self.give_string(data, native(d))  # (Windows cores want backslashes)
            if cmd == 10:                                    # SET_PIXEL_FORMAT
                f = C.cast(data, C.POINTER(C.c_int))[0]
                if f in PIXFMT: self.pixfmt = f; self.surf = None; return True
                return False
            if cmd == 11:                                    # SET_INPUT_DESCRIPTORS: the game's names for its buttons
                arr = C.cast(data, C.POINTER(InputDescriptor)); i = 0; d = {}
                while arr[i].description:
                    x = arr[i]
                    if x.port == 0 and x.device & 0xFF == DEVICE_JOYPAD and x.id in REMAPPABLE:
                        d.setdefault(x.id, x.description.decode(errors="replace").strip())
                    i += 1
                self.descs = d; return True
            if cmd in (34, 35, 36, 42, 44, 63, 65): return True           # info we can safely accept
            if cmd == 15:                                    # GET_VARIABLE
                v = C.cast(data, C.POINTER(Variable))[0]
                val = self.opt_value(v.key.decode()) if v.key else None
                C.cast(data, C.POINTER(Variable))[0].value = val
                return val is not None
            if cmd == 16:                                    # SET_VARIABLES: "Description; first|second|..."
                arr = C.cast(data, C.POINTER(Variable)); i = 0; out = []
                while arr[i].key:
                    out.append(coreopts.v0_option(_s(arr[i].key), _s(arr[i].value))); i += 1
                self.opts.define(out); return True
            if cmd == 17:                                    # GET_VARIABLE_UPDATE: has the player changed an option?
                C.cast(data, C.POINTER(C.c_bool))[0] = self.opts.take_changed(); return True
            if cmd == 52: C.cast(data, C.POINTER(C.c_uint))[0] = 2; return True        # GET_CORE_OPTIONS_VERSION
            if cmd in (53, 54, 67, 68):                      # SET_CORE_OPTIONS (v1 / v2, plain / _INTL)
                if not data: return False
                ptr = C.cast(data, C.POINTER(OptionsIntl))[0].us if cmd in (54, 68) else data
                if cmd in (53, 54): self.opts.define(read_options_v1(ptr))
                else: self.opts.define(*read_options_v2(ptr))
                return True
            if cmd == 55:                                    # SET_CORE_OPTIONS_DISPLAY: show or hide an option
                if data:
                    d = C.cast(data, C.POINTER(OptDisplay))[0]
                    if d.key: self.opts.set_visible(_s(d.key), d.visible)
                return True
            if cmd == 69:                                    # SET_CORE_OPTIONS_UPDATE_DISPLAY_CALLBACK
                f = C.cast(data, C.POINTER(C.c_void_p))[0] if data else None
                self.opt_update = OPT_UPDATE_T(f) if f else None; return True
            if cmd == 70:                                    # SET_VARIABLE: the core changes one of its own options
                if not data: return True
                v = C.cast(data, C.POINTER(Variable))[0]
                if not v.key or not v.value: return False
                self.opts.core_sets(_s(v.key), _s(v.value)); return True
            if cmd == 18: return True                        # SET_SUPPORT_NO_GAME
            if cmd == 19: return self.give_string(data, native(self.core_path))         # GET_LIBRETRO_PATH
            if cmd == 24: C.cast(data, C.POINTER(C.c_uint64))[0] = (1 << DEVICE_JOYPAD) | (1 << DEVICE_KEYBOARD) | (1 << DEVICE_ANALOG); return True
            if cmd == 27:                                    # GET_LOG_INTERFACE
                C.cast(data, C.POINTER(C.c_void_p))[0] = C.cast(self.log_cb, C.c_void_p).value; return True
            if cmd == 14: return self.set_hw_render(data)    # SET_HW_RENDER: the core draws on the graphics card
            if cmd == 32:                                    # SET_SYSTEM_AV_INFO
                self.av = C.cast(data, C.POINTER(AVInfo))[0]; self.grow_gl(); return True
            if cmd == 37:                                    # SET_GEOMETRY
                self.av.geometry = C.cast(data, C.POINTER(Geometry))[0]; self.grow_gl(); return True
            if cmd == 38: return self.give_string(data, "Player 1")                     # GET_USERNAME
            if cmd == 39: C.cast(data, C.POINTER(C.c_uint))[0] = 0; return True        # GET_LANGUAGE: English
            if cmd == 47:
                if data: C.cast(data, C.POINTER(C.c_int))[0] = 3                       # audio + video on
                return True
            if cmd == 49:
                if data: C.cast(data, C.POINTER(C.c_bool))[0] = False                  # not fast-forwarding
                return True
            if cmd == 50: C.cast(data, C.POINTER(C.c_float))[0] = 60.0; return True    # GET_TARGET_REFRESH_RATE
            if cmd == 51: return True                        # GET_INPUT_BITMASKS: yes
            if cmd == 57: C.cast(data, C.POINTER(C.c_uint))[0] = 1; return True        # GET_DISK_CONTROL_INTERFACE_VERSION
            if cmd in (13, 58):                              # SET_DISK_CONTROL_(EXT_)INTERFACE: games on several discs
                kind = DiskControl if cmd == 13 else DiskControlExt
                self.disk = kind.from_buffer_copy(C.cast(data, C.POINTER(kind))[0]); return True
            if cmd == 61: C.cast(data, C.POINTER(C.c_uint))[0] = 4; return True        # GET_INPUT_MAX_USERS
            if cmd == 60:                                    # SET_MESSAGE_EXT
                m = C.cast(data, C.POINTER(MessageExt))[0]
                if m.msg:
                    text = m.msg.decode(errors="replace")
                    if m.target == 2: log("INFO", "Core message: " + text)                 # "log only"
                    else: self.core_message(text, m.duration / 1000)
                return True
        except Exception as e:
            log("WARN", f"Environment call {cmd} failed: {e}")
        return False                                         # anything else: "not supported", cores cope

    # -- cores that draw on the graphics card (OpenGL): a window-less context, frames copied back (glvideo.py)
    def set_hw_render(self, data):
        hw = C.cast(data, C.POINTER(glvideo.HWRender))[0]
        kind = glvideo.HW_TYPE_NAMES.get(hw.context_type, f"type {hw.context_type}")
        if hw.context_type not in glvideo.SUPPORTED:
            log("INFO", f"The core asked for {kind}, which the built-in player doesn't offer"); return False
        if self.gl is None:
            try:
                self.gl = glvideo.GLContext(hw.version_major or (3 if hw.context_type == glvideo.HW_OPENGL_CORE else 2),
                                            hw.version_minor, core_profile=hw.context_type == glvideo.HW_OPENGL_CORE)
            except glvideo.GLError as e:
                log("WARN", f"No {kind} {hw.version_major}.{hw.version_minor} for this core: {e}"); return False
            log("INFO", f"Graphics card: {self.gl.renderer}, OpenGL {self.gl.version}")
        self.fb_cb = glvideo.FRAMEBUFFER_T(lambda: self.gl.fbo)
        self.proc_cb = glvideo.PROC_T(lambda name: self.gl.proc(name))
        hw.get_current_framebuffer = C.cast(self.fb_cb, C.c_void_p).value
        hw.get_proc_address = C.cast(self.proc_cb, C.c_void_p).value
        self.hw = glvideo.HWRender.from_buffer_copy(hw)       # our copy: the core's may not outlive the call
        log("INFO", f"The core draws with {kind} {hw.version_major}.{hw.version_minor}")
        return True

    def in_gl(self):
        """Around calls that may draw: the core's OpenGL context in use (nothing to do for other cores)."""
        return self.gl.active() if self.gl else contextlib.nullcontext()

    def start_gl(self):
        """After the game is loaded: make the framebuffer, then let the core set up its graphics."""
        g = self.av.geometry
        with self.gl.active():
            self.gl.framebuffer(max(g.max_width, g.base_width), max(g.max_height, g.base_height), self.hw.depth, self.hw.stencil)
            if self.hw.context_reset: glvideo.RESET_T(self.hw.context_reset)()

    def grow_gl(self):
        if self.gl and self.gl.fbo:
            g = self.av.geometry
            with self.gl.active(): self.gl.framebuffer(max(g.max_width, g.base_width), max(g.max_height, g.base_height))

    def stop_gl(self):
        if self.hw and self.hw.context_destroy and self.gl and self.gl.fbo:
            with self.gl.active(): glvideo.RESET_T(self.hw.context_destroy)()

    def give_string(self, data, s):
        b = C.create_string_buffer(s.encode()); self.keep.append(b)
        C.cast(data, C.POINTER(C.c_void_p))[0] = C.cast(b, C.c_void_p).value
        return True

    def core_log(self, level, fmt, *args):
        if level >= 2 and fmt:                               # warnings and errors only
            try: text = format_core_log(fmt, args)
            except Exception: text = fmt                     # never let a log line stop the game
            log("WARN" if level == 2 else "ERROR", text.decode(errors="replace").strip())

    # -- loading the game (zips handled like RetroArch: extract unless the core reads zips itself)
    def load_game(self):
        exts = [e.lower() for e in (self.info.valid_extensions or b"").decode().split("|") if e]
        path, inner = split_archive(self.rom)
        if not os.path.exists(path): raise SystemExit(f"[ERROR] ROM not found: {path}")
        data = None
        kind = path.lower().rsplit(".", 1)[-1]
        if not inner and kind in ("zip", "7z") and kind not in exts:
            inner = next((n for n in archive_names(path) if n.rsplit(".", 1)[-1].lower() in exts), "")
            if not inner: raise SystemExit(f"[ERROR] No file the core can read inside {os.path.basename(path)}")
        if inner:
            data = archive_read(path, inner)
            self.tmpdir = tempfile.mkdtemp(prefix="insert-coin-")
            path = os.path.join(self.tmpdir, os.path.basename(inner))
            with open(path, "wb") as f: f.write(data)
        elif not self.info.need_fullpath:
            data = open(path, "rb").read()
        self.game_name = os.path.splitext(os.path.basename(inner or path))[0]
        self.opts.set_game(self.game_name)                  # this game's own option choices, if any
        files = [inner or path] + (archive_names(path) if not inner and kind in ("zip", "7z") else [])
        self.turbo = has_turbo(self.core_path, files)
        self.turbo_face = self.turbo and has_face_turbo(self.core_path)
        if self.turbo: log("INFO", "Turbo: hold LB / RB" + (" or the left / top buttons" if self.turbo_face else "")
                           + " to fire the bottom / right button rapidly")
        if wants_ascii_copy(self.core_path, path): path = self.ascii_copy(path)
        gi = GameInfo(native(path).encode(), None, 0, None)
        if data is not None and not self.info.need_fullpath:
            self.romdata = C.create_string_buffer(data, len(data))
            gi.data, gi.size = C.cast(self.romdata, C.c_void_p), len(data)
        log("INFO", f"Loading {self.game_name}")
        if not self.lib.retro_load_game(C.byref(gi)):
            raise SystemExit("[ERROR] Failed to load content: the core could not start this game")

    def ascii_copy(self, path):
        """Windows, for a core that can't open a path with accents (see cores.Core.ascii_path): the game under an
        ASCII name in the player's temp folder. The name comes from the game's own (accents dropped, plus a short
        hash of it), so each game always gets the same, different name; saves and states use the real name."""
        base, ext = os.path.splitext(os.path.basename(path))
        plain = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
        plain = re.sub(r"[^A-Za-z0-9 .,()&!+'-]", "", plain).strip() or "game"
        tag = hashlib.sha1(os.path.basename(path).encode()).hexdigest()[:8]
        if not self.tmpdir: self.tmpdir = tempfile.mkdtemp(prefix="insert-coin-")
        new = os.path.join(self.tmpdir, f"{plain} {tag}{ext if ext.isascii() else ''}")
        if os.path.dirname(os.path.abspath(path)) == os.path.abspath(self.tmpdir): os.replace(path, new)   # unpacked
        else: shutil.copyfile(path, new)
        if not new.isascii(): log("WARN", f"The temp folder's path isn't plain ASCII either: {self.tmpdir}")
        return new

    # -- battery saves (.srm): ours, starting from RetroArch's copy the first time
    def sram_path(self): return f"{SAVES}/{self.name}/{self.game_name}.srm"

    def load_sram(self):
        size = self.lib.retro_get_memory_size(MEMORY_SAVE_RAM); ptr = self.lib.retro_get_memory_data(MEMORY_SAVE_RAM)
        if not size or not ptr: return
        p = self.sram_path(); ra = f"{RA}/saves/{self.name}/{self.game_name}.srm"
        if not os.path.exists(p) and os.path.exists(ra):
            os.makedirs(os.path.dirname(p), exist_ok=True); shutil.copy2(ra, p)
            log("INFO", "Imported the battery save from RetroArch")
        if os.path.exists(p):
            b = open(p, "rb").read()[:size]; C.memmove(ptr, b, len(b)); log("INFO", "Battery save loaded")

    def save_sram(self):
        if self.probe: return                                 # a test start keeps nothing
        size = self.lib.retro_get_memory_size(MEMORY_SAVE_RAM); ptr = self.lib.retro_get_memory_data(MEMORY_SAVE_RAM)
        if not size or not ptr: return
        os.makedirs(os.path.dirname(self.sram_path()), exist_ok=True)
        tmp = self.sram_path() + ".tmp"
        with open(tmp, "wb") as f: f.write(C.string_at(ptr, size))
        os.replace(tmp, self.sram_path())

    # -- save states: the whole game at one moment, in numbered slots (and "continue", kept when quitting)
    SLOTS = 4

    def state_path(self, slot):
        return f"{STATES}/{self.name}/{self.game_name}." + ("continue" if slot == "continue" else f"slot{slot}") + ".state"

    def can_save_state(self):
        return has_states(self.core_path) and self.lib.retro_serialize_size() > 0

    def step(self):
        """Run the core for one frame."""
        if self.gl:
            with self.gl.active(): self.lib.retro_run()       # the core draws in its own OpenGL context (glvideo.py)
        else: self.lib.retro_run()
        self.ran += 1

    def warm_up(self):
        """Some cores only take a state back once the game's start-up is over (MAME 2003-Plus): run the rest of it
        quickly, without picture, sound or buttons, before the state is loaded."""
        need = state_warmup(self.core_path) - self.ran
        if need <= 0: return
        log("INFO", f"Running the game's start-up first ({need} frames)")
        if not self.probe and not self.shot:
            self.screen.fill((0, 0, 0))
            t = self.font(40).render("Loading\u2026", True, (230, 232, 240)); self.screen.blit(t, t.get_rect(center=(W // 2, H // 2)))
            pygame.display.flip()
        self.warming = True
        try:
            for k in range(need):
                self.step()
                if k % 60 == 0: pygame.event.pump()              # the window stays responsive
        finally:
            self.warming = False
            if self.audio:
                with self.audio.lock: self.audio.buf.clear()

    CONTINUE_MIN = 600                                       # frames (~10 s) of play before quitting keeps a Continue point

    def keep_continue(self, played):
        """On quitting: keep this moment as the game's Continue point, offered at its next start."""
        if not self.interactive or played < self.CONTINUE_MIN or not self.can_save_state(): return False
        return self.save_state("continue")

    ASK = ("Continue", "Start over", "Not now")

    def ask_key(self, k):
        if k in ("left", "right"): self.ask_sel = max(0, min(len(self.ASK) - 1, self.ask_sel + (1 if k == "right" else -1)))
        elif k == "back" or (k == "ok" and self.ASK[self.ask_sel] == "Not now"):   # B: back to Insert Coin, nothing lost
            log("INFO", "Quit chosen from the game menu, 'Not now' at the Continue question (the game was not started)")
            self.running = False
        elif k == "ok":
            start_over = self.ASK[self.ask_sel] == "Start over"
            self.set_pause(False)
            if start_over: log("INFO", "Starting over")
            elif self.load_state("continue"): self.core_message("Continued where you left off", 2)
            else: self.core_message("Couldn't continue: starting over", 3)

    def draw_ask(self):
        self.screen.fill((0, 0, 0))
        box = pygame.Rect(0, 0, 820, 700); box.center = (W // 2, H // 2)
        pygame.draw.rect(self.screen, (28, 30, 42), box, border_radius=28)
        pygame.draw.rect(self.screen, (90, 95, 115), box, 3, border_radius=28)
        t = self.font(40).render("Continue where you left off?", True, (255, 255, 255))
        self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 30)))
        t = self.font(24).render(f"{self.title or self.game_name}"[:70], True, (160, 165, 185))
        self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 86)))
        pic = pygame.Rect(0, 0, 560, 360); pic.midtop = (W // 2, box.top + 132)
        pygame.draw.rect(self.screen, (12, 12, 18), pic, border_radius=10)
        img = self.slot_picture("continue", pic.size)
        if img: self.screen.blit(img, img.get_rect(center=pic.center))
        when = self.slot_time("continue")
        if when is not None:
            t = self.font(24).render(time.strftime("%d %b %Y  %H:%M", time.localtime(when)).lstrip("0"), True, (160, 165, 185))
            self.screen.blit(t, t.get_rect(midtop=(W // 2, pic.bottom + 12)))
        for k, label in enumerate(self.ASK):
            r = pygame.Rect(0, 0, 230, 72); r.center = (W // 2 + (k - 1) * 250, box.bottom - 110)
            on = k == self.ask_sel
            pygame.draw.rect(self.screen, (230, 232, 240) if on else (55, 58, 75), r, border_radius=20)
            t = self.font(30).render(label, True, (20, 22, 30) if on else (230, 232, 240)); self.screen.blit(t, t.get_rect(center=r.center))
        ok, back = self.menu_buttons()
        t = self.symfont(22).render(f"{ok}  Choose   \u00b7   {back}  Not now", True, (160, 165, 185))
        self.screen.blit(t, t.get_rect(midbottom=(W // 2, box.bottom - 18)))

    def slot_time(self, slot):
        """When the slot was saved (seconds since 1970), or None if it is empty."""
        try: return os.path.getmtime(self.state_path(slot))
        except OSError: return None

    def save_state(self, slot):
        """Write the game's state to a slot, with a small picture of the moment beside it. True if it worked."""
        size = self.lib.retro_serialize_size()
        if not size: log("WARN", "This core can't save states"); return False
        buf = C.create_string_buffer(size)
        with self.in_gl(): ok = self.lib.retro_serialize(buf, size)
        if not ok: log("WARN", "The core could not save the state"); return False
        p = self.state_path(slot); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".tmp", "wb") as f: f.write(buf.raw)
        os.replace(p + ".tmp", p)
        if self.frame:                                       # the picture: the game screen, at most 480 wide
            img = pygame.transform.rotate(self.frame, 90 * self.rotation) if self.rotation else self.frame
            w, h = img.get_size(); g = self.av.geometry
            aspect = g.aspect_ratio if g.aspect_ratio > 0 else w / h
            if self.rotation % 2: aspect = 1 / aspect
            pw = min(480, max(w, round(h * aspect))); ph = round(pw / aspect)
            try: pygame.image.save(pygame.transform.scale(img, (pw, ph)), p[:-6] + ".png")
            except Exception as e: log("WARN", f"No picture for the state: {e}")
        log("INFO", f"State saved: {os.path.basename(p)} ({size:,} bytes)")
        return True

    def load_state(self, slot):
        """Put the game back to a saved state. True if it worked; on failure the game goes on as it was."""
        p = self.state_path(slot)
        if not os.path.exists(p): return False
        with open(p, "rb") as f: data = f.read()
        self.warm_up()
        buf = C.create_string_buffer(data, len(data))
        with self.in_gl(): ok = self.lib.retro_unserialize(buf, len(data))
        if not ok:
            log("WARN", f"The core could not load {os.path.basename(p)}"); return False
        log("INFO", f"State loaded: {os.path.basename(p)}")
        return True

    # -- per-game button layout ("Controls" in the pause menu)
    def remap_path(self): return f"{CONFDIR}/remaps/{self.name}/{self.game_name}.json"

    def load_remap(self):
        try:
            with open(self.remap_path()) as f: m = json.load(f)["map"]
            self.remap = {int(t): int(s) for t, s in m.items() if int(t) in REMAPPABLE and int(s) in REMAPPABLE}
            if self.remap: log("INFO", f"Using this game's own button layout ({len(self.remap)} changed)")
        except (OSError, ValueError, KeyError, TypeError):
            self.remap = {}
        # a layout made in RetroArch (insertcoin/raremap.py), unless the game has its own from the Controls screen
        self.ra_layout = {}
        if not self.remap:
            p = raremap.find(f"{RA}/config/remaps", self.name, self.game_name, os.path.dirname(split_archive(self.rom)[0]))
            if p:
                self.ra_layout = raremap.read(p)
                log("INFO", f"RetroArch's button layout {os.path.basename(p)}: "
                    + (f"{sum(map(len, self.ra_layout.values()))} controls changed" if self.ra_layout else "nothing changed"))

    def save_remap(self):
        try:
            p = self.remap_path()
            if not self.remap:
                if os.path.exists(p): os.remove(p)
                return
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p + ".tmp", "w") as f: json.dump({"map": {str(t): s for t, s in self.remap.items()}}, f, indent=1)
            os.replace(p + ".tmp", p)
        except OSError as e:
            log("WARN", f"Could not save the button layout: {e}")

    def assign(self, target, source):
        """The button in your hand that used to give `source` now gives the game's `target`; whichever game button
        it gave before takes over target's old button, so no button does two things and none is lost."""
        cur = lambda t: self.remap.get(t, t)
        old = cur(target)
        other = next((t for t in REMAPPABLE if t != target and cur(t) == source), None)
        self.remap[target] = source
        if other is not None: self.remap[other] = old
        self.remap = {t: s for t, s in self.remap.items() if t != s}
        self.save_remap()
        log("INFO", f"Controls: {self.button_name(target)} on {self.pad_label(source)}")

    def apply_remap(self, bits):
        if not self.remap: return bits
        out = bits & ~sum(1 << t for t in REMAPPABLE)
        for t in REMAPPABLE:
            if bits >> self.remap.get(t, t) & 1: out |= 1 << t
        return out

    def targets(self):
        """The game's buttons: the ones the core named, or the usual set if it named none."""
        return [t for t in REMAPPABLE if t in self.descs] or [B_, A_, Y_, X_, L_, R_, SELECT, START]

    def button_name(self, t): return self.descs.get(t) or GENERIC_NAMES[t]

    def pad_label(self, rid): return PAD_LABELS.get(self.style, PAD_LABELS["xbox"]).get(rid, "?")

    # -- picture
    def video(self, data, w, h, pitch):
        if not data: return                                  # "same frame as before"
        if data == glvideo.HW_FRAME_VALID:                   # drawn on the graphics card: copy it back
            if not self.gl or not w or not h: return
            w, h, raw = self.gl.read(w, h)
            # RGBX, not RGBA: a surface with alpha would make every screen blit a slow blend
            self.frame = pygame.image.frombytes(raw, (w, h), "RGBX", bool(self.hw.bottom_left_origin))
            return
        bpp, depth, masks = PIXFMT[self.pixfmt]
        if self.surf is None or self.surf.get_size() != (pitch // bpp, h) or self.surf.get_pitch() != pitch:
            self.surf = pygame.Surface((pitch // bpp, h), 0, depth, masks)
        buf = C.string_at(data, pitch * h)
        if self.surf.get_pitch() == pitch: self.surf.get_buffer().write(buf)
        else:
            sp = self.surf.get_pitch(); px = self.surf.get_buffer()
            for y in range(h): px.write(buf[y * pitch:(y + 1) * pitch], y * sp)
        self.frame = self.surf.subsurface((0, 0, w, h))

    BRIGHT = bytes(range(48, 256))

    def look(self):
        """--probe: whether this frame shows anything (at least 1 in 2,000 colour values not near black)."""
        self.looked += 1
        if not self.frame: return
        b = pygame.image.tobytes(self.frame, "RGB")
        if len(b) - len(b.translate(None, self.BRIGHT)) >= max(1, len(b) // 2000): self.lit += 1

    def present(self):
        self.screen.fill((0, 0, 0))
        if self.frame:
            img = pygame.transform.rotate(self.frame, 90 * self.rotation) if self.rotation else self.frame
            g = self.av.geometry
            aspect = g.aspect_ratio if g.aspect_ratio > 0 else self.frame.get_width() / self.frame.get_height()
            if self.rotation % 2: aspect = 1 / aspect
            th = H; tw = round(th * aspect)
            if tw > W: tw = W; th = round(W / aspect)
            self.screen.blit(self.scaled(img, tw, th), ((W - tw) // 2, (H - th) // 2))
        if self.paused: self.draw_menu()
        self.draw_osd()                                       # on top, so "Saved in slot 2" shows over the menu
        pygame.display.flip()

    # -- picture look, per system: sharp pixels, smoothed, or scanlines like a CRT
    LOOKS = ("sharp", "smooth", "scanlines")
    LOOK_NAMES = {"sharp": "Sharp", "smooth": "Smoothed", "scanlines": "Scanlines"}

    @property
    def system_key(self): return self.system or self.name

    @property
    def system_label(self):
        name = (self.system or "").removesuffix(".lpl")         # launch.py passes the playlist file's name
        return FRIENDLY[name][0] if name in FRIENDLY else (name or self.name)

    def load_picture(self):
        try: v = json.load(open(PICTURE)).get(self.system_key)
        except (OSError, ValueError, AttributeError): v = None
        return v if v in self.LOOKS else "sharp"

    def set_picture(self, look):
        self.picture = look
        if not self.interactive: return                       # test runs change nothing on disk
        try:
            try: d = json.load(open(PICTURE))
            except (OSError, ValueError): d = {}
            if not isinstance(d, dict): d = {}
            d[self.system_key] = look
            os.makedirs(os.path.dirname(PICTURE), exist_ok=True)
            with open(PICTURE + ".tmp", "w") as f: json.dump(d, f, indent=1, sort_keys=True)
            os.replace(PICTURE + ".tmp", PICTURE)
            log("INFO", f"Picture: {look} for {self.system_key}")
        except OSError as e: log("WARN", f"Picture setting not saved: {e}")

    def scaled(self, img, tw, th):
        """The game picture at (tw, th) in the chosen look."""
        w, h = img.get_size()
        if self.picture == "smooth":                          # soft edges, like a TV's blur (bilinear)
            if img.get_bitsize() not in (24, 32): img = img.convert(32)      # (smoothscale needs 24 / 32-bit colour)
            return pygame.transform.smoothscale(img, (tw, th))
        if self.picture == "scanlines" and img.get_bitsize() != 32:
            img = img.convert(32)                             # 32-bit colour: blending is many times faster
        out = pygame.transform.scale(img, (tw, th))           # sharp pixels
        if self.picture == "scanlines":
            vertical = self.rotation % 2 == 1                 # turned arcade screens: the lines run up and down
            lines = w if vertical else h
            if lines > 300: lines //= 2                       # high-resolution modes: lines of the TV, not of the picture
            key = (tw, th, lines, vertical)
            if key not in self.scan_cache:
                ov = pygame.Surface((tw, th), 0, out); ov.fill((255, 255, 255))
                size = tw if vertical else th; step = size / lines
                dark = max(1, round(step * 0.4))
                for i in range(lines):
                    end = round((i + 1) * step)
                    band = (end - dark, 0, dark, th) if vertical else (0, end - dark, tw, dark)
                    ov.fill((140, 140, 140), band)
                self.scan_cache = {key: ov}
            out.blit(self.scan_cache[key], (0, 0), special_flags=pygame.BLEND_MULT)
        return out

    # -- sound
    def sample(self, l, r):
        if self.audio and not self.warming: self.audio.push(struct.pack("<hh", l, r))

    def batch(self, data, frames):
        if self.audio and data and not self.warming: self.audio.push(C.string_at(data, frames * 4))
        return frames

    # -- controllers: port 1 = keyboard + first pad, port 2 = second pad ...
    # self.pads holds one entry per player in port order: (controller, style), or None while that player's pad is gone.
    def open_pads(self):
        """Open each controller once and keep it (re-opening a pad SDL already has open can leave a stale copy).
        At the start the pads take the remembered player order; once the game runs, players keep their seats:
        a pad that goes leaves its player idle (and pauses the game), and one that comes back gets its seat again."""
        if self.probe: return                                 # a test start reads no controllers
        have = {}
        for c, st in (p for p in self.pads if p):
            try:
                if c.attached(): have[c.as_joystick().get_instance_id()] = (c, st)
            except Exception: pass
        pads = []
        for i in range(sdlc.get_count()):
            if not sdlc.is_controller(i): continue
            try:
                j = pygame.joystick.Joystick(i); iid = j.get_instance_id()
                if iid in have: pads.append(have[iid]); continue
                c = sdlc.Controller(i)
                style = controller_style(c.name, j.get_guid()) if controller_style else "xbox"
                pads.append((c, style))
            except Exception: pass
        pads = self.in_player_order(pads)
        if getattr(self, "seated", False): pads = self.reseat(pads)
        else: self.seat_keys = [self.pad_key(p) for p in pads]
        if [id(p[0]) if p else None for p in pads] != [id(p[0]) if p else None for p in self.pads]:
            self.pads = pads
            log("INFO", "Controllers: " + (", ".join(f"{p[0].name} ({p[1]})" if p else "(gone)" for p in pads) or "keyboard only"))

    @staticmethod
    def pad_key(p):
        """A pad's lasting id (Bluetooth address / serial), else SDL's id for this session."""
        try:
            iid = p[0].as_joystick().get_instance_id()
            return padinfo.of(iid)["id"] or f"sdl:{iid}"
        except Exception: return f"sdl:{id(p[0])}"

    def reseat(self, pads):
        """Seats during a game: pads still here stay; a pad that went leaves None; a pad that comes goes back to its
        own seat, else the first empty one, else a new seat at the end."""
        here = {id(p[0]) for p in pads}
        seats = [p if p and id(p[0]) in here else None for p in self.pads]
        gone = [n for n, p in enumerate(self.pads) if p and seats[n] is None]
        keys = list(getattr(self, "seat_keys", []))
        keys += [None] * (len(seats) - len(keys))
        seated = {id(p[0]) for p in seats if p}
        for p in pads:
            if id(p[0]) in seated: continue
            k = self.pad_key(p)
            n = next((n for n, s in enumerate(seats) if s is None and keys[n] == k), None)
            if n is None: n = next((n for n, s in enumerate(seats) if s is None and n not in gone), None)
            if n is None: n = next((n for n, s in enumerate(seats) if s is None), None)
            if n is None: seats.append(p); keys.append(k)
            else: seats[n] = p; keys[n] = k
        self.seat_keys = keys
        back = [n for n in self.lost if seats[n] is not None]
        if back:
            self.lost = [n for n in self.lost if n not in back]; self.back += back
            log("INFO", f"Controller back: player {', '.join(str(n + 1) for n in back)}")
        if gone: self.pad_lost(gone)
        return seats

    @property
    def idle(self):
        """Switches off wireless pads left alone while the game is paused (insertcoin/idlepads.py); never in test runs."""
        if getattr(self, "_idle", None) is None:
            mins = 0
            try:
                if self.interactive:
                    from insertcoin.settings import load_settings
                    mins = idlepads.minutes(load_settings())
            except Exception: mins = 0
            self._idle = idlepads.IdleWatch(mins)
        return self._idle

    def watch_idle_pads(self):
        seated = {}
        for p in self.pads:
            if not p: continue
            try: seated[p[0].as_joystick().get_instance_id()] = p[0].name
            except Exception: pass
        for name in self.idle.check(list(seated), seated):
            m = self.idle.limit // 60
            log("INFO", f"Controller switched off after {m} minute{'' if m == 1 else 's'} without use (game paused): {name}")

    def pad_lost(self, seats):
        self.lost = sorted(set(self.lost) | set(seats)); self.back = [n for n in self.back if n not in seats]
        log("INFO", f"Controller disconnected: player {', '.join(str(n + 1) for n in seats)}")
        if not self.interactive: return                       # test runs never pause
        if not self.paused or self.mode == "pause":
            self.set_pause(True); self.mode = "lost"

    @staticmethod
    def in_player_order(pads):
        """The pads numbered as the Controllers screen shows them: by the order remembered in players.json."""
        try:
            keyed = [(p, padinfo.of(p[0].as_joystick().get_instance_id())["id"]) for p in pads]
            return [p for p, _ in players.arrange(keyed, players.load())]
        except Exception as e:
            log("WARN", f"Player order not applied: {e}"); return pads

    @staticmethod
    def button_pairs(style):
        """(RetroPad id, SDL button) for a controller family."""
        # RetroPad buttons sit by position (B bottom, A right). SDL already reports Xbox, PlayStation and SNES-replica
        # pads by position; Nintendo's own pads are reported by printed label, so their letters line up directly.
        nin = style == "nintendo"
        return [(B_, pygame.CONTROLLER_BUTTON_B if nin else pygame.CONTROLLER_BUTTON_A),
                 (A_, pygame.CONTROLLER_BUTTON_A if nin else pygame.CONTROLLER_BUTTON_B),
                 (Y_, pygame.CONTROLLER_BUTTON_Y if nin else pygame.CONTROLLER_BUTTON_X),
                 (X_, pygame.CONTROLLER_BUTTON_X if nin else pygame.CONTROLLER_BUTTON_Y),
                 (SELECT, pygame.CONTROLLER_BUTTON_BACK), (START, pygame.CONTROLLER_BUTTON_START),
                 (L_, pygame.CONTROLLER_BUTTON_LEFTSHOULDER), (R_, pygame.CONTROLLER_BUTTON_RIGHTSHOULDER),
                 (L3, pygame.CONTROLLER_BUTTON_LEFTSTICK), (R3, pygame.CONTROLLER_BUTTON_RIGHTSTICK),
                 (UP, pygame.CONTROLLER_BUTTON_DPAD_UP), (DOWN, pygame.CONTROLLER_BUTTON_DPAD_DOWN),
                 (LEFT, pygame.CONTROLLER_BUTTON_DPAD_LEFT), (RIGHT, pygame.CONTROLLER_BUTTON_DPAD_RIGHT)]

    def pad_bits(self, c, style):
        g = c.get_button
        def ax(a): return c.get_axis(a) / 32767
        bits = 0
        for rid, btn in self.button_pairs(style):
            if g(btn): bits |= 1 << rid
        if ax(pygame.CONTROLLER_AXIS_TRIGGERLEFT) > .5: bits |= 1 << L2
        if ax(pygame.CONTROLLER_AXIS_TRIGGERRIGHT) > .5: bits |= 1 << R2
        if not self.stick_dpad: return bits
        x, y = ax(pygame.CONTROLLER_AXIS_LEFTX), ax(pygame.CONTROLLER_AXIS_LEFTY)   # left stick also works as a d-pad
        if x < -.5: bits |= 1 << LEFT
        if x > .5: bits |= 1 << RIGHT
        if y < -.5: bits |= 1 << UP
        if y > .5: bits |= 1 << DOWN
        return bits

    in_front = None                                           # Windows: was the window brought to the front?

    def check_front(self):
        """Windows, a second into the game: is its window still in front? If not, try once more; the log says which."""
        if not self.in_front: self.in_front = window.to_front()
        log("INFO" if self.in_front else "WARN", "Window in front: " + ("yes" if self.in_front else "no (Windows kept another window there)"))

    KEYS = {pygame.K_UP: UP, pygame.K_DOWN: DOWN, pygame.K_LEFT: LEFT, pygame.K_RIGHT: RIGHT,
            pygame.K_z: B_, pygame.K_x: A_, pygame.K_a: Y_, pygame.K_s: X_, pygame.K_q: L_, pygame.K_w: R_,
            pygame.K_RETURN: START, pygame.K_RSHIFT: SELECT, pygame.K_BACKSPACE: SELECT}

    def poll(self):
        self.fno += 1
        if self.fno == 60 and self.in_front is not None: self.check_front()
        keys = pygame.key.get_pressed()
        kb = sum(1 << rid for k, rid in self.KEYS.items() if keys[k])
        bits = [self.pad_bits(*p) if p else 0 for p in self.pads] or [0]
        bits[0] |= kb
        self.held_keys = set()
        for name, a, b in self.press:                         # test presses (--press)
            if a <= self.fno <= b:
                if name in RETROPAD_NAMES: bits[0] |= 1 << RETROPAD_NAMES[name]
                else: self.held_keys.add(pygame.key.key_code(name))
        self.keys = keys
        sticks = [[(p[0].get_axis(pygame.CONTROLLER_AXIS_LEFTX), p[0].get_axis(pygame.CONTROLLER_AXIS_LEFTY)),
                   (p[0].get_axis(pygame.CONTROLLER_AXIS_RIGHTX), p[0].get_axis(pygame.CONTROLLER_AXIS_RIGHTY))]
                  if p else [(0, 0), (0, 0)] for p in self.pads]
        if self.ra_layout:                                    # RetroArch's layout for this game: what each control gives
            for port, layout in self.ra_layout.items():
                if port < len(bits):
                    bits[port], st = raremap.apply(layout, bits[port], sticks[port] if port < len(sticks) else [(0, 0), (0, 0)])
                    if port < len(sticks): sticks[port] = st
        self.sticks = sticks
        if self.turbo:
            bits = [turbo_bits(b, self.fno, port in self.six_button, self.turbo_face) for port, b in enumerate(bits)]
        self.bits = [self.apply_remap(b) for b in bits]

    def state(self, port, device, index, id_):
        if self.warming: return 0                             # the hidden start-up run before a state: no buttons
        device &= 0xFF
        if device == DEVICE_JOYPAD:
            bits = self.bits[port] if port < len(self.bits) else 0
            if id_ == ID_MASK: return bits - 0x10000 if bits & 0x8000 else bits   # as a signed 16-bit value
            return 1 if bits >> id_ & 1 else 0
        if device == DEVICE_KEYBOARD:                          # the keyboard, for cores that read it (MAME: Tab menu, ...)
            pk = self.keymap.get(id_) if self.keymap else None
            if pk is None or self.paused: return 0
            try: return 1 if self.keys[pk] or pk in self.held_keys else 0
            except (IndexError, AttributeError): return 0
        if device == DEVICE_ANALOG and port < len(self.sticks) and index < 2 and id_ < 2:
            return max(-32767, min(32767, self.sticks[port][index][id_]))
        return 0

    # -- main loop
    @property
    def MENU(self):
        """Controls only for arcade games: home-console games have their own button settings in their menus."""
        return (("Resume", "Save state", "Load state", "Picture") + (("Controls",) if is_arcade(self.core_path, self.name) else ())
                + (("Disc",) if self.discs() > 1 else ()) + ("Quit game",))

    # -- games on several discs: the pause menu's "Disc 1 of 2" row puts another disc in
    def discs(self):
        """How many discs the game has (0 when the core doesn't do disc control)."""
        d = getattr(self, "disk", None)
        try: return int(d.get_num_images()) if d and d.get_num_images else 0
        except Exception: return 0

    def disc_index(self):
        try: return int(self.disk.get_image_index())
        except Exception: return 0

    def change_disc(self, i):
        """Open the tray, put disc i (counted from 0) in, close it: what the player does with the lid. The core then
        tells the game the lid was opened and closed again, so the game reads the new disc."""
        d = self.disk
        try:
            if not d.get_eject_state() and not d.set_eject_state(True): raise RuntimeError("the tray didn't open")
            if not d.set_image_index(i): d.set_eject_state(False); raise RuntimeError(f"disc {i + 1} wasn't taken")
            if not d.set_eject_state(False): raise RuntimeError("the tray didn't close")
        except Exception as e:
            log("WARN", f"Changing to disc {i + 1} failed: {e}"); return False
        log("INFO", f"Disc {i + 1} of {self.discs()} put in"); return True

    def core_message(self, text, seconds):
        """Shown on screen the way RetroArch does (e.g. the PC Engine core's '6-button mode selected')."""
        log("INFO", "Core message: " + text)
        m = re.match(r"(\d)-button mode selected for pad (\d+)", text)      # PC Engine: LT switches 2 / 6 buttons
        if m: (self.six_button.add if m[1] == "6" else self.six_button.discard)(int(m[2]) - 1)
        self.osd = (text, time.time() + max(2.0, min(6.0, seconds or 3.0)))

    def draw_osd(self):
        text, until = getattr(self, "osd", None) or ("", 0)
        if time.time() > until: return
        t = self.font(30).render(text[:90], True, (255, 255, 255))
        r = t.get_rect(bottomleft=(48, H - 40)).inflate(36, 20)
        box = pygame.Surface(r.size, pygame.SRCALPHA); box.fill((0, 0, 0, 170))
        self.screen.blit(box, r); self.screen.blit(t, t.get_rect(center=r.center))
    WAIT_S = 5                                               # seconds to press a button before it gives up

    def pad_style(self, iid):
        for c, st in (p for p in self.pads if p):
            try:
                if c.as_joystick().get_instance_id() == iid: return st
            except Exception: pass
        return next((p[1] for p in self.pads if p), "keyboard")

    def events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT: self.running = False; continue
            if e.type in (pygame.CONTROLLERDEVICEADDED, pygame.CONTROLLERDEVICEREMOVED): self.open_pads(); continue
            if e.type == pygame.CONTROLLERBUTTONDOWN or (e.type == pygame.CONTROLLERAXISMOTION and idlepads.moved(e.value)):
                self.idle.used(e.instance_id)
            if e.type == pygame.CONTROLLERBUTTONDOWN: self.style = self.pad_style(e.instance_id)
            elif e.type == pygame.KEYDOWN and e.key != pygame.K_ESCAPE: self.style = "keyboard"
            if self.paused and self.mode == "wait":            # waiting for the button to give a game action
                src = None
                if e.type == pygame.CONTROLLERBUTTONDOWN:
                    src = next((rid for rid, b in self.button_pairs(self.style) if b == e.button and rid in REMAPPABLE), None)
                elif e.type == pygame.CONTROLLERAXISMOTION and e.value > 16000 and e.axis in (
                        pygame.CONTROLLER_AXIS_TRIGGERLEFT, pygame.CONTROLLER_AXIS_TRIGGERRIGHT):
                    self.style = self.pad_style(e.instance_id)
                    src = L2 if e.axis == pygame.CONTROLLER_AXIS_TRIGGERLEFT else R2
                elif e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_ESCAPE: self.mode = "controls"; continue
                    src = self.KEYS.get(e.key)
                    if src not in REMAPPABLE: src = None
                if src is not None:
                    self.assign(self.targets()[self.ctl_sel], src); self.mode = "controls"
                continue
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    if self.paused and self.mode in ("controls", "slots", "confirm", "ask", "lost"): self.menu_key("back")
                    else: self.set_pause(not self.paused)
                elif self.paused: self.menu_key({pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left",
                                                 pygame.K_RIGHT: "right", pygame.K_RETURN: "ok",
                                                 pygame.K_KP_ENTER: "ok", pygame.K_BACKSPACE: "back"}.get(e.key))
            elif e.type == pygame.CONTROLLERBUTTONDOWN and self.paused:
                self.menu_key({pygame.CONTROLLER_BUTTON_DPAD_UP: "up", pygame.CONTROLLER_BUTTON_DPAD_DOWN: "down",
                               pygame.CONTROLLER_BUTTON_DPAD_LEFT: "left", pygame.CONTROLLER_BUTTON_DPAD_RIGHT: "right",
                               pygame.CONTROLLER_BUTTON_A: "ok", pygame.CONTROLLER_BUTTON_B: "back"}.get(e.button))
            elif e.type == pygame.CONTROLLERAXISMOTION and self.paused and e.axis == pygame.CONTROLLER_AXIS_LEFTY and abs(e.value) > 20000:
                self.menu_key("up" if e.value < 0 else "down")
            elif e.type == pygame.CONTROLLERAXISMOTION and self.paused and e.axis == pygame.CONTROLLER_AXIS_LEFTX and abs(e.value) > 20000:
                self.menu_key("left" if e.value < 0 else "right")
        if self.paused and self.mode == "wait" and time.time() > self.wait_until: self.mode = "controls"
        # Select + Start together (on any pad) opens the menu; a second press closes it
        both = any(p[0].get_button(pygame.CONTROLLER_BUTTON_BACK) and p[0].get_button(pygame.CONTROLLER_BUTTON_START)
                   for p in self.pads if p)
        if both and not self.combo_down and not (self.paused and self.mode == "ask"):   # the question needs an answer
            if self.paused and self.mode == "lost": self.lost = self.back = []; self.mode = "pause"; self.menu_sel = 0
            else: self.set_pause(not self.paused)
        self.combo_down = both

    def set_pause(self, on):
        self.paused = on; self.menu_sel = 0; self.mode = "pause"
        self.idle.restart()                                   # idle time counts only while paused, from the pause
        if on: self.disc_pick = self.disc_index() if self.discs() > 1 else 0
        if not on and self.audio:
            with self.audio.lock: self.audio.buf.clear()          # no stale sound after a pause
        log("INFO", "Paused" if on else "Resumed")

    def menu_key(self, k):
        if self.mode == "lost":                                 # a controller went: A (or B) carries on without it
            if k in ("ok", "back"): self.lost = self.back = []; self.set_pause(False)
            return
        if self.mode == "controls": return self.controls_key(k)
        if self.mode == "slots": return self.slots_key(k)
        if self.mode == "confirm": return self.confirm_key(k)
        if self.mode == "ask": return self.ask_key(k)
        if k == "up": self.menu_sel = (self.menu_sel - 1) % len(self.MENU)
        elif k == "down": self.menu_sel = (self.menu_sel + 1) % len(self.MENU)
        elif k == "back": self.set_pause(False)
        elif k in ("ok", "left", "right") and self.MENU[self.menu_sel] == "Picture":
            i = (self.LOOKS.index(self.picture) + (-1 if k == "left" else 1)) % len(self.LOOKS)
            self.set_picture(self.LOOKS[i])
            self.core_message(f"Picture: {self.LOOK_NAMES[self.picture]}, for every {self.system_label} game", 3)
        elif k in ("left", "right") and self.MENU[self.menu_sel] == "Disc":
            self.disc_pick = (self.disc_pick + (-1 if k == "left" else 1)) % self.discs()
        elif k == "ok" and self.MENU[self.menu_sel] == "Disc":
            if self.disc_pick == self.disc_index():
                self.core_message(f"Disc {self.disc_pick + 1} is in already: \u2039 \u203a picks another", 3); return
            if self.change_disc(self.disc_pick):
                self.set_pause(False); self.core_message(f"Disc {self.disc_index() + 1} is in", 3)
            else: self.core_message(f"Disc {self.disc_pick + 1} couldn't be put in", 3)
        elif k == "ok":
            item = self.MENU[self.menu_sel]
            if item == "Resume": self.set_pause(False)
            elif item == "Controls": self.mode = "controls"; self.ctl_sel = 0
            elif item in ("Save state", "Load state"):
                if not self.can_save_state():
                    self.core_message("Save states aren't available for this game", 3); return
                self.slot_action = "save" if item == "Save state" else "load"
                self.mode = "slots"; self.slot_pics = {}
            else: log("INFO", "Quit chosen from the game menu"); self.running = False

    # -- save / load state: 4 slots in a 2 x 2 grid
    def slots_key(self, k):
        s = self.slot_sel
        if k in ("left", "right"): self.slot_sel = s ^ 1
        elif k in ("up", "down"): self.slot_sel = s ^ 2
        elif k == "back": self.mode = "pause"
        elif k == "ok":
            slot = s + 1
            if self.slot_action == "load":
                if self.slot_time(slot) is None: self.core_message(f"Slot {slot} is empty", 2); return
                if self.load_state(slot):
                    self.set_pause(False); self.core_message(f"Slot {slot} loaded", 2)
                else: self.core_message(f"Slot {slot} could not be loaded", 3)
            elif self.slot_time(slot) is not None: self.mode = "confirm"; self.confirm_sel = 1    # "No" first
            else: self.save_to(slot)

    def confirm_key(self, k):
        if k in ("left", "right", "up", "down"): self.confirm_sel ^= 1
        elif k == "back": self.mode = "slots"
        elif k == "ok":
            if self.confirm_sel == 0: self.save_to(self.slot_sel + 1)
            else: self.mode = "slots"

    def save_to(self, slot):
        ok = self.save_state(slot)
        self.slot_pics.pop(slot, None); self.mode = "pause"
        self.core_message(f"Saved in slot {slot}" if ok else f"Slot {slot} could not be saved", 2 if ok else 3)

    def slot_picture(self, slot, size):
        """The slot's picture, fitted into size (cached while the slot screen is open)."""
        if slot not in self.slot_pics:
            img = None
            try:
                img = pygame.image.load(self.state_path(slot)[:-6] + ".png")
                w, h = img.get_size(); f = min(size[0] / w, size[1] / h)
                img = pygame.transform.smoothscale(img.convert(), (max(1, round(w * f)), max(1, round(h * f))))
            except Exception: img = None
            self.slot_pics[slot] = img
        return self.slot_pics[slot]

    def draw_slots(self):
        dim = pygame.Surface((W, H), pygame.SRCALPHA); dim.fill((0, 0, 0, 190)); self.screen.blit(dim, (0, 0))
        box = pygame.Rect(0, 0, 1040, 940); box.center = (W // 2, H // 2)
        pygame.draw.rect(self.screen, (28, 30, 42), box, border_radius=28)
        pygame.draw.rect(self.screen, (90, 95, 115), box, 3, border_radius=28)
        title = "Save state" if self.slot_action == "save" else "Load state"
        t = self.font(40).render(title, True, (255, 255, 255)); self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 28)))
        t = self.font(24).render(f"{self.title or self.game_name}"[:70], True, (160, 165, 185))
        self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 80)))
        for i in range(self.SLOTS):
            slot = i + 1; on = i == self.slot_sel
            card = pygame.Rect(0, 0, 460, 360)
            card.topleft = (box.left + 40 + (i % 2) * 500, box.top + 130 + (i // 2) * 390)
            pygame.draw.rect(self.screen, (230, 232, 240) if on else (45, 48, 64), card, border_radius=20)
            pic = pygame.Rect(card.left + 14, card.top + 14, card.width - 28, 260)
            pygame.draw.rect(self.screen, (12, 12, 18), pic, border_radius=10)
            when = self.slot_time(slot)
            img = self.slot_picture(slot, pic.size) if when is not None else None
            if img: self.screen.blit(img, img.get_rect(center=pic.center))
            elif when is None:
                t = self.font(28).render("Empty", True, (110, 114, 135)); self.screen.blit(t, t.get_rect(center=pic.center))
            col = (20, 22, 30) if on else (230, 232, 240)
            t = self.font(28).render(f"Slot {slot}", True, col); self.screen.blit(t, t.get_rect(topleft=(card.left + 20, pic.bottom + 14)))
            if when is not None:
                stamp = time.strftime("%d %b %Y  %H:%M", time.localtime(when)).lstrip("0")
                t = self.font(24).render(stamp, True, col); self.screen.blit(t, t.get_rect(topright=(card.right - 20, pic.bottom + 18)))
        ok, back = self.menu_buttons()
        hint = f"{ok}  {'Save here' if self.slot_action == 'save' else 'Load'}   \u00b7   {back}  Back"
        t = self.symfont(22).render(hint, True, (160, 165, 185)); self.screen.blit(t, t.get_rect(midbottom=(W // 2, box.bottom - 18)))
        if self.mode == "confirm": self.draw_confirm()

    def menu_buttons(self):
        """The menu's OK and Back buttons as printed on the pad in use (SDL's A / B; Enter / Esc on the keyboard)."""
        if self.style == "keyboard": return "Enter", "Esc"
        return tuple(self.pad_label(next(r for r, b in self.button_pairs(self.style) if b == sb))
                     for sb in (pygame.CONTROLLER_BUTTON_A, pygame.CONTROLLER_BUTTON_B))

    def draw_confirm(self):
        dim = pygame.Surface((W, H), pygame.SRCALPHA); dim.fill((0, 0, 0, 140)); self.screen.blit(dim, (0, 0))
        box = pygame.Rect(0, 0, 640, 280); box.center = (W // 2, H // 2)
        pygame.draw.rect(self.screen, (28, 30, 42), box, border_radius=28)
        pygame.draw.rect(self.screen, (90, 95, 115), box, 3, border_radius=28)
        t = self.font(32).render(f"Replace the state in slot {self.slot_sel + 1}?", True, (255, 255, 255))
        self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 50)))
        for k, label in enumerate(("Replace", "Keep it")):
            r = pygame.Rect(0, 0, 240, 72); r.center = (W // 2 + (k * 2 - 1) * 140, box.top + 190)
            on = k == self.confirm_sel
            pygame.draw.rect(self.screen, (230, 232, 240) if on else (55, 58, 75), r, border_radius=20)
            t = self.font(30).render(label, True, (20, 22, 30) if on else (230, 232, 240)); self.screen.blit(t, t.get_rect(center=r.center))

    def controls_rows(self): return self.targets() + ["reset", "done"]

    def controls_key(self, k):
        rows = self.controls_rows()
        if k == "up": self.ctl_sel = (self.ctl_sel - 1) % len(rows)
        elif k == "down": self.ctl_sel = (self.ctl_sel + 1) % len(rows)
        elif k == "back": self.mode = "pause"
        elif k == "ok":
            r = rows[self.ctl_sel]
            if r == "done": self.mode = "pause"
            elif r == "reset":
                self.remap = {}; self.save_remap(); log("INFO", "Controls: back to the standard layout")
            else: self.mode = "wait"; self.wait_until = time.time() + self.WAIT_S

    def draw_menu(self):
        mode = getattr(self, "mode", "pause")
        if mode == "ask": return self.draw_ask()
        if mode == "lost": return self.draw_lost()
        if mode in ("slots", "confirm"): return self.draw_slots()
        if mode != "pause": return self.draw_controls()
        dim = pygame.Surface((W, H), pygame.SRCALPHA); dim.fill((0, 0, 0, 160)); self.screen.blit(dim, (0, 0))
        box = pygame.Rect(0, 0, 560, 150 + 96 * len(self.MENU)); box.center = (W // 2, H // 2)
        pygame.draw.rect(self.screen, (28, 30, 42), box, border_radius=28)
        pygame.draw.rect(self.screen, (90, 95, 115), box, 3, border_radius=28)
        t = self.font(40).render("Paused", True, (255, 255, 255)); self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 36)))
        for k, label in enumerate(self.MENU):
            r = pygame.Rect(0, 0, 420, 72); r.center = (W // 2, box.top + 150 + k * 96)
            on = k == self.menu_sel
            pygame.draw.rect(self.screen, (230, 232, 240) if on else (55, 58, 75), r, border_radius=20)
            if label == "Picture": label = f"\u2039  Picture: {self.LOOK_NAMES[getattr(self, 'picture', 'sharp')]}  \u203a"
            if label == "Disc":
                pick = getattr(self, "disc_pick", self.disc_index())
                label = (f"\u2039  Disc {pick + 1} of {self.discs()}  \u203a" if pick == self.disc_index()
                         else f"\u2039  Put in disc {pick + 1}  \u203a")
            t = self.font(32).render(label, True, (20, 22, 30) if on else (230, 232, 240)); self.screen.blit(t, t.get_rect(center=r.center))

    def draw_lost(self):
        dim = pygame.Surface((W, H), pygame.SRCALPHA); dim.fill((0, 0, 0, 170)); self.screen.blit(dim, (0, 0))
        box = pygame.Rect(0, 0, 900, 230); box.center = (W // 2, H // 2)
        pygame.draw.rect(self.screen, (28, 30, 42), box, border_radius=28)
        pygame.draw.rect(self.screen, (90, 95, 115), box, 3, border_radius=28)
        who = lambda seats: " and ".join(f"Player {n + 1}" for n in seats) + "'s controller" + ("s" if len(seats) > 1 else "")
        ok, _ = self.menu_buttons()
        if self.lost:
            title = who(self.lost) + " disconnected"
            sub = f"Switch it back on, or press {ok} to carry on without it" if len(self.lost) == 1 else \
                  f"Switch them back on, or press {ok} to carry on without them"
        else:
            title = who(self.back) + (" is back" if len(self.back) == 1 else " are back")
            sub = f"Press {ok} to carry on"
        t = self.font(38).render(title, True, (255, 255, 255)); self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 55)))
        t = self.symfont(26).render(sub, True, (180, 185, 205)); self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 140)))

    def glyph(self, text, center, on=False):
        """A button as printed on the pad, in a small pill."""
        f = self.symfont(30)
        t = f.render(text, True, (20, 22, 30) if not on else (255, 255, 255))
        r = pygame.Rect(0, 0, max(64, t.get_width() + 32), 50); r.center = center
        pygame.draw.rect(self.screen, (200, 204, 216) if not on else (60, 64, 84), r, border_radius=25)
        self.screen.blit(t, t.get_rect(center=r.center))

    def symfont(self, n, _c={}):
        if n not in _c:
            fp = pygame.font.match_font("dejavusans,notosanssymbols,notosans", bold=True)   # has the PlayStation shapes
            _c[n] = pygame.font.Font(fp, n)
        return _c[n]

    def draw_controls(self):
        dim = pygame.Surface((W, H), pygame.SRCALPHA); dim.fill((0, 0, 0, 190)); self.screen.blit(dim, (0, 0))
        rows = self.controls_rows(); show = 13; rh = 56
        top = max(0, min(self.ctl_sel - show // 2, len(rows) - show))
        vis = rows[top:top + show]
        box = pygame.Rect(0, 0, 900, 220 + rh * len(vis)); box.center = (W // 2, H // 2)
        pygame.draw.rect(self.screen, (28, 30, 42), box, border_radius=28)
        pygame.draw.rect(self.screen, (90, 95, 115), box, 3, border_radius=28)
        t = self.font(40).render("Controls", True, (255, 255, 255)); self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 30)))
        t = self.font(24).render(f"For this game only  \u00b7  {self.title or self.game_name}"[:80], True, (160, 165, 185))
        self.screen.blit(t, t.get_rect(midtop=(W // 2, box.top + 84)))
        for k, r in enumerate(vis):
            i = top + k; on = i == self.ctl_sel
            row = pygame.Rect(0, 0, 780, rh - 10); row.midtop = (W // 2, box.top + 130 + k * rh)
            pygame.draw.rect(self.screen, (230, 232, 240) if on else (45, 48, 64), row, border_radius=18)
            col = (20, 22, 30) if on else (230, 232, 240)
            if r in ("reset", "done"):
                label = "Reset to standard layout" if r == "reset" else "Done"
                t = self.font(28).render(label, True, col); self.screen.blit(t, t.get_rect(center=row.center))
                continue
            name = self.button_name(r)
            changed = r in self.remap
            t = self.font(28).render(name[:34] + ("  \u2022" if changed else ""), True, col)
            self.screen.blit(t, t.get_rect(midleft=(row.left + 28, row.centery)))
            if self.mode == "wait" and on:
                left = max(0, int(self.wait_until - time.time() + 0.99))
                t = self.font(26).render(f"Press a button\u2026 {left}", True, (200, 60, 60))
                self.screen.blit(t, t.get_rect(midright=(row.right - 24, row.centery)))
            else:
                self.glyph(self.pad_label(self.remap.get(r, r)), (row.right - 70, row.centery), on)
        hint = ("Press the button you want for it  \u00b7  Esc to cancel" if self.mode == "wait" else
                "Choose a game button, then press the button you want for it  \u00b7  \u2022 = changed")
        t = self.font(22).render(hint, True, (160, 165, 185)); self.screen.blit(t, t.get_rect(midbottom=(W // 2, box.bottom - 24)))

    def run(self):
        last_save = time.time(); frames = 0; quit_ok = False
        try:
            while self.running:
                self.events()
                ran = 0
                if self.paused:
                    self.watch_idle_pads(); self.present(); self.clock.tick(60); continue
                if self.audio:                               # run the core just fast enough to keep the sound fed
                    while self.running and self.audio.queued() < self.audio.target and ran < 4:
                        self.step(); ran += 1
                        if self.frames_left is not None and frames + ran >= self.frames_left: break   # --frames: exact
                else:
                    self.step(); ran = 1
                frames += ran
                if self.probe:                               # no picture, no waiting: just look now and then
                    if frames % 30 == 0: self.look()
                    if self.frames_left is not None and frames >= self.frames_left: break
                    continue
                if ran: self.present()
                else: pygame.time.wait(1)
                if not self.audio or self.shot: self.clock.tick(self.av.timing.fps or 60)
                if self.frames_left is not None and frames >= self.frames_left: break
                if time.time() - last_save > 30: self.save_sram(); last_save = time.time()
            quit_ok = True
        finally:
            if self.shot and self.frame: pygame.image.save(self.screen, self.shot); log("INFO", f"Screenshot: {self.shot}")
            if self.probe: log("INFO", f"Probe: {self.lit} of {self.looked} frames lit")
            self.save_sram()
            if quit_ok:                                      # not after an error: the core may be in a bad state
                try: self.keep_continue(frames)
                except Exception as e: log("WARN", f"No Continue point: {e}")
            # the save is safe now; if a core (or the sound device) hangs while closing, don't leave the player stuck
            snd = (f", {self.audio.produced / 4 / self.audio.rate:.1f} s of sound"
                   f" ({self.audio.played / 4 / self.audio.rate:.1f} s played by the sound card)") if self.audio else ", no sound"
            def watchdog():
                log("WARN", "The core did not close within 8 s; leaving anyway")
                log("INFO", f"Content ran for {frames} frames ({frames / (self.av.timing.fps or 60):.1f} s of game){snd}")
                if self.tmpdir: shutil.rmtree(self.tmpdir, ignore_errors=True)
                os._exit(0)
            wd = threading.Timer(8, watchdog); wd.daemon = True; wd.start()
            window.let_next_window_in()                       # Windows: Insert Coin's window may take the front
            try: pygame.display.quit()                        # back to Insert Coin's screen straight away
            except Exception: pass
            # The sound device is NOT closed here: closing it waits for SDL's audio thread, which may itself be
            # waiting for Python's lock to call _feed - a deadlock (seen on 2026-11-04). main() leaves with
            # os._exit instead, and the system releases the device.
            if self.audio: self.audio.closing = True
            try: self.stop_gl()                               # like RetroArch: the core lets go of its graphics first
            except Exception as e: log("WARN", f"Closing the core's graphics: {e}")
            with self.in_gl(): self.lib.retro_unload_game(); self.lib.retro_deinit()
            if self.gl: self.gl.close()
            wd.cancel()
            if self.tmpdir: shutil.rmtree(self.tmpdir, ignore_errors=True)
            log("INFO", f"Content ran for {frames} frames ({frames / (self.av.timing.fps or 60):.1f} s of game){snd}")


def wants_ascii_copy(core_path, path, platform=sys.platform):
    """Windows only: whether a core that opens files with the old code-page functions (cores.Core.ascii_path) needs
    an ASCII copy of this game, because its path has other letters. Never on Linux."""
    return platform == "win32" and needs_ascii_path(core_path) and not path.isascii()


try:                                                         # reuse Insert Coin's controller-family detection
    from insertcoin.controllers import controller_style
except Exception:
    controller_style = None


PROBE_NICE = 10                                          # test starts: below the player's games and the desktop


def background_priority():
    """A test start (--probe) runs at a lower priority, so a game being played and the desktop always come first;
    with nothing else to do it still gets the whole processor. Where that isn't possible, it runs as it is."""
    try: os.nice(PROBE_NICE)
    except AttributeError:                               # Windows: below normal, its nearest
        try:
            from insertcoin.procs import lower_priority
            lower_priority()
        except Exception: pass
    except OSError: pass


OPTIONS_MARK = "@@insert-coin-options@@ "


def list_options(core_path):
    """--list-options CORE: the options a core offers without a game, as JSON (for insert-coin --options)."""
    p = Player.__new__(Player)
    p.core_path, p.lib, p.keep, p.opt_buf, p.opt_update = core_path, C.CDLL(core_path), [], {}, None
    p.rotation = p.pixfmt = 0; p.surf = None; p.running = True; p.av = AVInfo(); p.system = None
    p.disk = None; p.descs = {}; p.hw = p.gl = None; p.probe = True; p.shot = None; p.frames_left = 0
    info = SystemInfo(); p.lib.retro_get_system_info(C.byref(info)); p.name = info.library_name.decode(errors="replace")
    p.opts = coreopts.Options(p.name, None, writable=False)
    p.cbs = [ENV_T(p.env)]; p.log_cb = LOG_T(lambda *a: None)
    p.lib.retro_set_environment(p.cbs[0]); p.lib.retro_init()
    return {"core": p.name, "options": [{"key": o.key, "desc": o.desc, "info": o.info, "category": o.category,
                                         "values": [list(v) for v in o.values], "default": o.default}
                                        for o in p.opts.defs.values()],
            "categories": {k: list(v) for k, v in p.opts.cats.items()}}


def main():
    a = sys.argv[1:]
    if a[:1] == ["--list-options"] and len(a) == 2:
        d = list_options(a[1])                                # (a core may print to stdout too: the list follows a marker)
        sys.stdout.write("\n" + OPTIONS_MARK + json.dumps(d) + "\n"); sys.stdout.flush(); os._exit(0)   # never unloaded
    if len(a) < 2: print(__doc__); sys.exit(2)
    if "--probe" in a: background_priority()
    frames = int(a[a.index("--frames") + 1]) if "--frames" in a else None
    shot = a[a.index("--shot") + 1] if "--shot" in a else None
    title = a[a.index("--title") + 1] if "--title" in a else None
    os.environ["SDL_APP_NAME"] = "Insert Coin"                # how the desktop names it (see insertcoin/app.py)
    window.name_class()                                       # ...and finds its taskbar icon
    os.environ["SDL_SCREENSAVER_INHIBIT_ACTIVITY_NAME"] = f"Playing {title}" if title else "Playing a game"
    pygame.display.init(); pygame.joystick.init(); sdlc.init(); pygame.font.init()
    from pygame._sdl2 import sdl2
    sdl2.init_subsystem(sdl2.INIT_AUDIO)                     # SDL's audio system, without pygame's mixer: we feed the device ourselves
    press = []
    for k, x in enumerate(a):
        if x == "--press" and k + 1 < len(a):
            name, rng = a[k + 1].rsplit("@", 1); f0, f1 = (rng.split("-") + [rng])[:2]
            press.append((name.lower(), int(f0), int(f1)))
    system = a[a.index("--system") + 1] if "--system" in a else None
    p = Player(a[0], a[1], windowed="--windowed" in a, frames=frames, shot=shot, press=press, title=title,
               probe="--probe" in a, system=system)
    code = 0
    try: p.run()
    except BaseException as e:
        if not isinstance(e, SystemExit):
            import traceback; traceback.print_exc(file=sys.stdout)
        log("ERROR", f"The player stopped with an error: {e!r}"); code = 1
    # leave without pygame.quit(): it would close the sound device, which can deadlock (see Player.run)
    sys.stdout.flush(); os._exit(code)


if __name__ == "__main__":
    from paths import utf8_mode; utf8_mode()                         # Windows: in UTF-8, as on Linux
    main()
