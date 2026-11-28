"""Insert Coin on the desktop: start on login, and (for the AppImage) its menu entry, icon and `insert-coin` command.

Start on login is a .desktop file in ~/.config/autostart (the freedesktop.org autostart spec, which every Linux
desktop follows). It is only ever switched on when the player says so: the setup asks once, and
`insert-coin --autostart on|off` changes it.

When Insert Coin runs as an AppImage ($APPIMAGE is the AppImage's own path, set by its runtime), integrate() adds
it to the app menu and puts `insert-coin` in ~/.local/bin, pointing at the AppImage; if the AppImage is moved, the
next start points them at the new place. Entries that something else made (another way of installing it) are left
alone."""
import os, shutil, sys
from paths import HERE, HOME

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


def launcher():
    """The command that starts Insert Coin: the AppImage, the installed launcher, or this Python and script."""
    if appimage(): return [appimage()]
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
             "Exec=" + " ".join(quote(a) for a in launcher()), f"Icon={icon}", "Terminal=false", "Categories=Game;"]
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
def autostart_on():
    text = read(AUTOSTART)
    if not text: return False
    low = text.lower().replace(" ", "")
    return "hidden=true" not in low and "x-gnome-autostart-enabled=false" not in low


def set_autostart(on):
    """Switch start on login on (a fresh autostart entry for this launcher) or off (the entry removed)."""
    if on: write(AUTOSTART, entry(["X-GNOME-Autostart-enabled=true", "X-GNOME-Autostart-Delay=3"]))
    elif os.path.exists(AUTOSTART): os.remove(AUTOSTART)


def autostart_command(arg):
    """insert-coin --autostart on|off. Returns (message, exit code)."""
    if arg not in ("on", "off"):
        return f"Start on login is {'on' if autostart_on() else 'off'}. Change it with: insert-coin --autostart on|off", 0
    try: set_autostart(arg == "on")
    except OSError as e: return f"insert-coin: couldn't change start on login: {e}", 1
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
