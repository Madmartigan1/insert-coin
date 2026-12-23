"""Insert Coin on the desktop: start on login, and (for the AppImage) its menu entry, icon and `insert-coin` command.

Start on login is a .desktop file in ~/.config/autostart (the freedesktop.org autostart spec, which every Linux
desktop follows). It is only ever switched on when the player says so: the setup asks once, and
`insert-coin --autostart on|off` changes it.

On Windows it is an "Insert Coin" value in the registry's Run key (HKEY_CURRENT_USER, so only for this user), which
Windows lists in Settings > Apps > Startup. A player can switch it off there (or in Task Manager); Windows records that
in StartupApproved, which Insert Coin reads but never changes: that choice stays the player's, made in Windows.

When Insert Coin runs as an AppImage ($APPIMAGE is the AppImage's own path, set by its runtime), integrate() adds
it to the app menu and puts `insert-coin` in ~/.local/bin, pointing at the AppImage; if the AppImage is moved, the
next start points them at the new place. Entries that something else made (another way of installing it) are left
alone. On Windows the installer makes the Start menu entry and the `insert-coin` command; integrate() only moves an
existing start-on-login value to the installed copy (from an older install place, or from a copy run from source)."""
import os, shutil, subprocess, sys
from paths import HERE, HOME
from insertcoin.window import CLASS

WINDOWS = sys.platform == "win32"
REGISTRY = os.environ.get("INSERT_COIN_REGISTRY") or "Software\\Microsoft\\Windows\\CurrentVersion"   # tests: their own
RUN_KEY = f"{REGISTRY}\\Run"                                       # Windows: programs started at sign-in
APPROVED_KEY = f"{REGISTRY}\\Explorer\\StartupApproved\\Run"       # ...and the on/off switches of Startup apps
RUN_NAME = "Insert Coin"

APPLICATIONS = f"{HOME}/.local/share/applications"
AUTOSTART = f"{os.environ.get('XDG_CONFIG_HOME') or HOME + '/.config'}/autostart/insert-coin.desktop"
MENU_ENTRY = f"{APPLICATIONS}/insert-coin.desktop"
ICON = f"{HOME}/.local/share/icons/hicolor/256x256/apps/insert-coin.png"
BIN = f"{HOME}/.local/bin/insert-coin"
OUR_ICON = f"{HERE}/packaging/insert-coin.png"
MARK = "X-Insert-Coin-AppImage"                 # entries the AppImage wrote (and may rewrite when it moves)


def appimage():
    """The AppImage this runs from, or None."""
    p = os.environ.get("APPIMAGE")
    return p if p and os.path.isfile(p) else None


def installed_copy():
    """Windows: is this the copy Insert Coin's installer put in place? (<install>/insert-coin.cmd beside its folder)"""
    return WINDOWS and os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(HERE)), "insert-coin.cmd"))


def launcher():
    """The command that starts Insert Coin: the AppImage, the installed launcher, or this Python and script."""
    if appimage(): return [appimage()]
    if WINDOWS:                                    # pythonw: no console window (Insert Coin draws its own screen)
        quiet = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")     # -s -X utf8: as the Start menu's
        return [quiet if os.path.isfile(quiet) else sys.executable, "-s", "-X", "utf8",
                os.path.normpath(f"{HERE}/insert_coin.py")]
    installed = f"{HOME}/.local/share/insert-coin/insert-coin"
    if os.path.isfile(installed): return [installed]
    return [sys.executable, f"{HERE}/insert_coin.py"]


def quote(arg):
    """One argument of a .desktop Exec line (quoted if it needs it, per the Desktop Entry spec)."""
    if not any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`'): return arg
    return '"' + "".join("\\" + c if c in '"`$\\' else c for c in arg) + '"'


def entry(extra=()):
    icon = ICON if os.path.isfile(ICON) else "input-gaming"
    lines = ["[Desktop Entry]", "Type=Application", "Name=Insert Coin",
             "Comment=Browse and play your retro games with a controller",
             "Exec=" + " ".join(quote(a) for a in launcher()), f"Icon={icon}", "Terminal=false", "Categories=Game;",
             f"StartupWMClass={CLASS}"]            # the window belongs to this entry (its taskbar icon)
    if appimage(): lines.append(f"{MARK}=true")
    return "\n".join(lines + list(extra)) + "\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f: f.write(text)
    os.replace(tmp, path)


def read(path):
    try:
        with open(path) as f: return f.read()
    except OSError: return ""


# ---------------------------------------------------------------- start on login
def run_value():
    """Windows: the command in the Run key's "Insert Coin" value, or ""."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k: v = winreg.QueryValueEx(k, RUN_NAME)[0]
    except OSError: return ""
    return v if isinstance(v, str) else ""


def switched_off_in_windows():
    """Has the player switched Insert Coin off in Windows' Startup apps? StartupApproved holds 12 bytes per program:
    the first is 2 when it is on, 3 when switched off (the rest says when). Never True on Linux."""
    if not WINDOWS: return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY) as k: v = winreg.QueryValueEx(k, RUN_NAME)[0]
    except OSError: return False
    return isinstance(v, bytes) and len(v) > 0 and v[0] & 1 == 1


def autostart_on():
    if WINDOWS: return bool(run_value()) and not switched_off_in_windows()
    text = read(AUTOSTART)
    if not text: return False
    low = text.lower().replace(" ", "")
    return "hidden=true" not in low and "x-gnome-autostart-enabled=false" not in low


def set_autostart(on):
    """Switch start on login on (a fresh autostart entry for this launcher) or off (the entry removed)."""
    if WINDOWS:
        import winreg
        if on:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(launcher()))
        elif run_value():
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, RUN_NAME)
        return
    if on: write(AUTOSTART, entry(["X-GNOME-Autostart-enabled=true", "X-GNOME-Autostart-Delay=3"]))
    elif os.path.exists(AUTOSTART): os.remove(AUTOSTART)


def autostart_command(arg):
    """insert-coin --autostart on|off. Returns (message, exit code)."""
    windows_off = ("it's switched off in Windows' Startup apps. Switch it on there: Settings > Apps > Startup")
    if arg not in ("on", "off"):
        if WINDOWS and run_value() and switched_off_in_windows():
            return f"Start on login is off: {windows_off}.", 0
        return f"Start on login is {'on' if autostart_on() else 'off'}. Change it with: insert-coin --autostart on|off", 0
    try: set_autostart(arg == "on")
    except OSError as e: return f"insert-coin: couldn't change start on login: {e}", 1
    if arg == "on" and switched_off_in_windows():          # the player's own choice in Windows: theirs to change
        return f"Insert Coin is set to start when you log in, but {windows_off}.", 0
    return ("Insert Coin now starts when you log in." if arg == "on" else
            "Insert Coin no longer starts when you log in."), 0


# ---------------------------------------------------------------- the AppImage on the desktop
def ours_or_stale(path, kind):
    """May the AppImage (re)write this? Yes if it isn't there, the AppImage wrote it, or it points at nothing."""
    if kind == "link":
        if not os.path.lexists(path): return True
        return os.path.islink(path) and (not os.path.exists(path) or os.path.realpath(path).endswith(".AppImage"))
    text = read(path)
    return not text or MARK in text


def integrate():
    """AppImage only: the app-menu entry, icon and `insert-coin` command, pointing at this AppImage.
    Returns what changed (for the log)."""
    if installed_copy():
        want = subprocess.list2cmdline(launcher())
        if run_value() and run_value() != want:
            try: set_autostart(True); return ["start on login (moved)"]
            except OSError: pass
        return []
    me = appimage()
    if not me: return []
    done = []
    if os.path.isfile(OUR_ICON):
        try:
            if not os.path.isfile(ICON) or os.path.getsize(ICON) != os.path.getsize(OUR_ICON):
                os.makedirs(os.path.dirname(ICON), exist_ok=True); shutil.copyfile(OUR_ICON, ICON); done.append("icon")
        except OSError: pass
    want = entry()
    if ours_or_stale(MENU_ENTRY, "file") and read(MENU_ENTRY) != want:
        try: write(MENU_ENTRY, want); done.append("menu entry")
        except OSError: pass
    if ours_or_stale(BIN, "link") and (not os.path.islink(BIN) or os.readlink(BIN) != me):
        try:
            os.makedirs(os.path.dirname(BIN), exist_ok=True)
            if os.path.lexists(BIN): os.remove(BIN)
            os.symlink(me, BIN); done.append("insert-coin command")
        except OSError: pass
    if autostart_on() and MARK in read(AUTOSTART) and me not in read(AUTOSTART):
        try: set_autostart(True); done.append("start on login (moved)")
        except OSError: pass
    return done
