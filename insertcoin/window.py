"""The size of Insert Coin's window with --windowed: the screens are drawn at 1920 x 1080 and scaled to the window.

pygame opens such a window at the drawing size, or the biggest whole multiple of it that fits the desktop, and also
makes that its smallest size. On a 1920 x 1080 screen that "window" is the whole screen and can't be made smaller; on a
4K screen (3840 x 2160) pygame doubles it, so it is the whole screen again. So the window is always opened at SHARE of
the desktop (same shape as the picture), with a smaller smallest size, centred. Only when that is the size pygame opens
anyway (a 2560 x 1440 desktop) is the window left as it is.

The window can be resized by hand (RESIZABLE, down to SMALLEST; the picture keeps its shape, with bars). pygame-ce
2.5.8 crashes (a callback without the GIL) when such a window is made again while it is still open, so it must be
closed first (App.open_display does; reproduced 2026-12-20: 60 re-makes in place crash, with display.quit between
they don't). On Windows SDL
draws with Direct3D 9 by default, and that shows only black once the window has been resized; so a window is drawn
with Direct3D 11 there (prepare, before the window opens).

On Windows a window only comes to the front when the program in front allows it, so Insert Coin and the game hand
the front to each other (let_next_window_in, to_front). AllowSetForegroundWindow, SetForegroundWindow and
AttachThreadInput are Windows' own (user32, documented by Microsoft).

SDL_SetWindowMinimumSize and the SDL_RENDER_DRIVER hint are SDL's own (https://libsdl.org, zlib licence), used on
the SDL library pygame-ce ships.
"""
import ctypes as C, os, sys
from paths import HERE

RESIZABLE = 0x10                   # pygame.RESIZABLE: the player may resize the window
SHARE = 0.75                       # at most three quarters of the desktop's width and height
SMALLEST = (640, 360)              # what the player may shrink it to by hand
ICON = f"{HERE}/packaging/insert-coin-small.png"      # the plain coin: easier to read at a taskbar's size
ICON_SIZE = 64                     # taskbars show 24 to 64 pixels; the 256-pixel picture looks rough shrunk by them
CLASS = "insert-coin"              # the menu entry's name (insert-coin.desktop), so Linux desktops match them


def name_class():
    """Call before SDL's video starts. Linux desktops (GNOME, Zorin) take a window's taskbar icon from the menu entry
    that has the window's class; SDL's default is the program's file name ("python3"), which has none: a gear."""
    os.environ["SDL_VIDEO_X11_WMCLASS"] = os.environ["SDL_VIDEO_WAYLAND_WMCLASS"] = CLASS


def set_icon():
    """Call before every pygame.display.set_mode: the coin on the window and in the taskbar, not pygame's own icon.
    Never stops a start: without the picture the window just keeps pygame's icon."""
    try:
        import pygame
        pygame.display.set_icon(pygame.transform.smoothscale(pygame.image.load(ICON), (ICON_SIZE, ICON_SIZE)))
    except Exception: pass


def size_for(drawn, desktop, share=SHARE):
    """The window size for a picture drawn at `drawn` on a desktop of `desktop`: `share` of the desktop, in the
    picture's shape. None = leave it as pygame opens it (no desktop size, or that size is the drawing size)."""
    (w, h), (dw, dh) = drawn, desktop
    if not dw or not dh: return None
    k = min(dw * share / w, dh * share / h)
    want = max(SMALLEST[0], round(w * k)), max(SMALLEST[1], round(h * k))
    opens_as_is = w * 2 > dw or h * 2 > dh                    # pygame can't double it there, so it opens it 1:1
    return None if want == (w, h) and opens_as_is else want


def prepare(drawn):
    """Call before pygame.display.set_mode(drawn, SCALED | RESIZABLE) for a window. Windows: have it drawn with
    Direct3D 11, since any window can be resized now (Direct3D 9 turns black when it is). A choice made in
    SDL_RENDER_DRIVER stays."""
    if sys.platform != "win32" or os.environ.get("SDL_RENDER_DRIVER"): return
    os.environ["SDL_RENDER_DRIVER"] = "direct3d11"


SW_MINIMIZE, SW_RESTORE = 6, 9
ASFW_ANY = 0xFFFFFFFF              # AllowSetForegroundWindow: any process may take the front next


def let_next_window_in():
    """Windows: call while Insert Coin's window is still in front, just before closing or hiding it for a game (or
    the game's window before closing it for Insert Coin's). Windows only lets a window come to the front when the
    program in front allows it; without this the game opened behind the taskbar and the controller's presses went to
    Windows (seen 2026-12-18 with the installed 1.2.0-rc.1, full screen). Elsewhere: nothing to do."""
    if sys.platform != "win32": return
    try: C.windll.user32.AllowSetForegroundWindow(C.c_uint32(ASFW_ANY))
    except Exception: pass


def to_front():
    """Windows: bring pygame's window to the front and give it the keyboard. True = it is in front now, False = Windows
    kept another window there, None = not Windows (nothing to do) or no window. If another program's window is in
    front, this one's input is joined to it for a moment (AttachThreadInput), the usual way past Windows' foreground
    lock (SDL does the same when its SDL_HINT_FORCE_RAISEWINDOW is set). A window forced forward that way is then
    minimised and restored at once: with File Explorer (or the desktop, after the installer closed) in front, Windows
    made it the front window but never activated it, so the taskbar stayed over it and SDL never got the focus, so the
    pad did nothing (rc.2; measured 2026-12-19: without it 3 of 3 such starts failed, with it 7 of 7 worked)."""
    if sys.platform != "win32": return None
    try:
        import pygame
        hwnd = pygame.display.get_wm_info().get("window")
        if not hwnd: return None
        u, k = C.windll.user32, C.windll.kernel32
        u.GetForegroundWindow.restype = C.c_void_p
        u.GetWindowThreadProcessId.argtypes = [C.c_void_p, C.c_void_p]; u.GetWindowThreadProcessId.restype = C.c_uint32
        u.AttachThreadInput.argtypes = [C.c_uint32, C.c_uint32, C.c_int]
        for f in (u.SetForegroundWindow, u.BringWindowToTop, u.SetFocus, u.SetActiveWindow): f.argtypes = [C.c_void_p]
        u.ShowWindow.argtypes = [C.c_void_p, C.c_int]
        if u.GetForegroundWindow() == hwnd: return True
        fg = u.GetForegroundWindow()
        mine, theirs = k.GetCurrentThreadId(), (u.GetWindowThreadProcessId(fg, None) if fg else 0)
        joined = bool(theirs and theirs != mine and u.AttachThreadInput(theirs, mine, 1))
        try:
            u.BringWindowToTop(hwnd); u.SetForegroundWindow(hwnd); u.SetActiveWindow(hwnd); u.SetFocus(hwnd)
        finally:
            if joined: u.AttachThreadInput(theirs, mine, 0)
        u.ShowWindow(hwnd, SW_MINIMIZE); u.ShowWindow(hwnd, SW_RESTORE)     # activated properly (see above)
        return u.GetForegroundWindow() == hwnd
    except Exception:
        return None


def fit(drawn):
    """Call right after pygame.display.set_mode(drawn, SCALED) for a window (not full screen). Returns the new size,
    or None when it was left as it is (it fits, or anything went wrong: the window is only bigger then)."""
    try:
        import pygame
        from pygame._sdl2.video import Window
        from insertcoin import padinfo
        want = size_for(drawn, pygame.display.get_desktop_sizes()[0])
        lib = padinfo.sdl()
        if not lib: return None
        win = Window.from_display_module()
        lib.SDL_GetWindowFromID.restype = C.c_void_p; lib.SDL_GetWindowFromID.argtypes = [C.c_uint32]
        lib.SDL_SetWindowMinimumSize.argtypes = [C.c_void_p, C.c_int, C.c_int]
        handle = lib.SDL_GetWindowFromID(win.id)
        if not handle: return None
        lib.SDL_SetWindowMinimumSize(handle, *SMALLEST)           # pygame made the drawing size the smallest
        if not want: return None
        win.size = want; win.position = pygame.WINDOWPOS_CENTERED
        return want
    except Exception:
        return None
