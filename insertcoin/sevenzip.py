"""The 7-Zip program, which reads .7z archives and the zips Python refuses. One place that finds it, for the
scanner, the SNES chip check and the built-in player.

7-Zip by Igor Pavlov (7-zip.org, GNU LGPL); Insert Coin only runs the program the player installed (or the
AppImage's own 7zz). On Windows its installer doesn't add it to PATH, so the usual folders are looked in too,
and it is asked to print UTF-8 (-scc), since it otherwise prints names in the console's old code page. Insert Coin's
Windows installer brings its own copy, 7za.exe, in a 7-Zip folder beside its Python.
7-Zip is a console program: started by Insert Coin without a console (pythonw.exe), Windows would open a console
window for it every time, so it is started with HIDDEN."""
import os, shutil, sys

NAMES = ("7z", "7za", "7zz")                                       # 7zz: the AppImage's own 7-Zip
WINDOWS = sys.platform == "win32"
HIDDEN = {"creationflags": 0x08000000} if WINDOWS else {}          # subprocess arguments: CREATE_NO_WINDOW
HOW = "free from 7-zip.org" if WINDOWS else "package p7zip-full or 7zip"    # how to get it, said in messages


def find():
    """The 7-Zip program's path, or None if it isn't installed."""
    for name in NAMES:
        exe = shutil.which(name)
        if exe: return exe
    if WINDOWS:
        own = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(sys.executable))), "7-Zip", "7za.exe")
        if os.path.isfile(own): return own                          # the installer's copy
        for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
            folder = os.environ.get(var)
            if folder and os.path.isfile(f"{folder}/7-Zip/7z.exe"): return f"{folder}/7-Zip/7z.exe"
    return None


def command(*args):
    """The command line that runs 7-Zip with these arguments (the first one is 7-Zip's command, e.g. 'l' or
    'e'); None if 7-Zip isn't installed. Its output is UTF-8 on every system."""
    exe = find()
    if not exe: return None
    return [exe, args[0], *(["-sccUTF-8"] if WINDOWS else []), *args[1:]]
