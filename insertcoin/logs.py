"""Logging: insert-coin.log and crash traces, and `insert-coin --log`, which shows them in the terminal."""
import faulthandler, logging, os, time
from paths import HOME, LOGDIR
log = logging.getLogger("insert-coin")


def start_log():
    """insert-coin.log: start-up, every game launch and how it ended, errors and crashes (kept to ~1 MB)."""
    try:
        os.makedirs(LOGDIR, exist_ok=True)
        path = f"{LOGDIR}/insert-coin.log"
        if os.path.exists(path) and os.path.getsize(path) > 1_000_000: os.replace(path, path + ".1")
        h = logging.FileHandler(path, encoding="utf-8")
    except Exception: return                                        # no log is no reason not to run
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(h); log.setLevel(logging.INFO)
    faulthandler.enable(h.stream)                                   # hard crashes (segfaults) too


def tilde(path):
    """A path as people type it: ~/... for the home folder. On Windows %LOCALAPPDATA%\\..., %APPDATA%\\... or
    %USERPROFILE%\\... with backslashes (cmd expands these, and Insert Coin's own options do in PowerShell too);
    the user's name stays out of what they copy into a bug report."""
    import sys
    if sys.platform == "win32":
        import paths
        p = path.replace("\\", "/")
        for root, word in ((paths.LOCAL, "%LOCALAPPDATA%"), (paths.ROAMING, "%APPDATA%"), (HOME, "%USERPROFILE%")):
            if p.lower() == root.lower() or p.lower().startswith(root.lower() + "/"):
                p = word + p[len(root):]; break
        return p.replace("/", "\\")
    return "~" + path[len(HOME):] if path == HOME or path.startswith(HOME + "/") else path


def typed_path(path):
    """A path the player typed: ~ expanded, and on Windows %VARIABLES% too (PowerShell passes them on as they are)."""
    import sys
    path = os.path.expanduser(path)
    return os.path.expandvars(path) if sys.platform == "win32" else path


def last_lines(path, n):
    try:
        with open(path, encoding="utf-8", errors="replace") as f: return [ln.rstrip("\n") for ln in f][-n:]
    except OSError: return None


def show(lines=30, problems=15):
    """insert-coin --log: the end of insert-coin.log, then the errors and warnings of the last game played
    (engine-last.log or retroarch-last.log, whichever is newer). Only reads: nothing is written, not even a line
    in the log itself."""
    main = f"{LOGDIR}/insert-coin.log"
    text = last_lines(main, lines)
    if text is None: return f"No log yet: Insert Coin writes {tilde(main)} once it has been started."
    out = [f"The end of Insert Coin's log ({tilde(main)}):", ""] + ["  " + ln for ln in text]
    games = [p for p in (f"{LOGDIR}/engine-last.log", f"{LOGDIR}/retroarch-last.log") if os.path.exists(p)]
    if games:
        game = max(games, key=os.path.getmtime)
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(game)))
        bad = [ln for ln in last_lines(game, 100_000) or [] if "[ERROR]" in ln or "[WARN]" in ln
               or "Traceback" in ln or "Error:" in ln]
        out += ["", f"The last game played ({tilde(game)}, {when}):"]
        out += ["  " + ln for ln in bad[-problems:]] if bad else ["  No errors or warnings in it."]
    out += ["", "These logs list your games' names and folders: remove anything you'd rather not share before posting them.",
            "", "Up for a challenge? Insert Coin is open source: report the problem, or help fix it, at",
            "https://github.com/Madmartigan1/insert-coin (CONTRIBUTING.md says how)."]
    return "\n".join(out)
