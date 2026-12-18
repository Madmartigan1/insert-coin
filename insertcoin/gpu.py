"""Windows: which graphics chip draws Insert Coin's games.

Many laptops have two: a power-saving one in the processor (Intel, AMD) and a stronger separate card (NVIDIA, AMD).
Unless told otherwise Windows gives most programs the power-saving one, and N64 games then run on it. The rule:
- one graphics chip: nothing is changed;
- two or more: Insert Coin asks Windows, once, for its high-performance chip, in the same place Windows' own
  setting writes it (Settings > System > Display > Graphics: the registry's DirectX\\UserGpuPreferences, one value per
  program, "GpuPreference=2;"). Windows picks which chip that is.
- a choice the player made there for Insert Coin is never changed, and one they remove later isn't put back;
- only for the installer's own Python: a Python other programs share is left alone (the log says how to choose).
The installer's uninstaller removes the values (and gpu.json, so a new install asks again). The chips are listed in
the log every start. Which chip drew an N64 game is in the game's log ("Graphics card: ...").

The chips are read from DXGI (Microsoft's DirectX Graphics Infrastructure, dxgi.dll): CreateDXGIFactory1, then
IDXGIFactory1::EnumAdapters1 and IDXGIAdapter1::GetDesc1, called through their COM tables with ctypes; software
adapters (Microsoft Basic Render Driver) don't count. Tests point the registry at their own key
(INSERT_COIN_REGISTRY, as desktop.py)."""
import json, os, sys
from paths import APPDIR

WINDOWS = sys.platform == "win32"
_TESTS = os.environ.get("INSERT_COIN_REGISTRY")
KEY = f"{_TESTS}\\UserGpuPreferences" if _TESTS else "Software\\Microsoft\\DirectX\\UserGpuPreferences"
HIGH = "GpuPreference=2;"
ASKED = f"{APPDIR}/gpu.json"                                       # the programs Insert Coin asked for, once each
WHERE = "Settings > System > Display > Graphics"
CHOICES = {"0": "let Windows decide", "1": "power saving", "2": "high performance"}


def chips():
    """The graphics chips' names (hardware only), as Windows lists them. [] if they can't be read."""
    if not WINDOWS: return []
    import ctypes as C
    from ctypes import wintypes as W

    class GUID(C.Structure):
        _fields_ = [("a", C.c_uint32), ("b", C.c_uint16), ("c", C.c_uint16), ("d", C.c_ubyte * 8)]

    class DESC1(C.Structure):                                          # DXGI_ADAPTER_DESC1
        _fields_ = [("Description", C.c_wchar * 128), ("VendorId", C.c_uint), ("DeviceId", C.c_uint),
                    ("SubSysId", C.c_uint), ("Revision", C.c_uint), ("DedicatedVideoMemory", C.c_size_t),
                    ("DedicatedSystemMemory", C.c_size_t), ("SharedSystemMemory", C.c_size_t),
                    ("LuidLow", W.DWORD), ("LuidHigh", W.LONG), ("Flags", C.c_uint)]

    def method(obj, index, *argtypes):                                 # a COM method from the object's table
        table = C.cast(obj, C.POINTER(C.POINTER(C.c_void_p)))[0]
        return C.WINFUNCTYPE(C.c_long, C.c_void_p, *argtypes)(table[index])

    iid = GUID(0x770AAE78, 0xF26F, 0x4DBA, (C.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))  # IDXGIFactory1
    factory = C.c_void_p()
    try:
        dxgi = C.WinDLL("dxgi")
        if dxgi.CreateDXGIFactory1(C.byref(iid), C.byref(factory)) != 0: return []
    except OSError: return []
    names = []
    try:
        for i in range(16):
            adapter = C.c_void_p()
            if method(factory, 12, C.c_uint, C.POINTER(C.c_void_p))(factory, i, C.byref(adapter)) != 0: break  # EnumAdapters1
            d = DESC1()
            try:
                if method(adapter, 10, C.POINTER(DESC1))(adapter, C.byref(d)) == 0 and not d.Flags & 2:  # GetDesc1; not software
                    if d.Description not in names: names.append(d.Description)
            finally: method(adapter, 2)(adapter)                           # Release
    finally: method(factory, 2)(factory)
    return names


def own_pythons():
    """The installer's own python.exe and pythonw.exe (the menus and the games run in them), or [] when this
    Insert Coin runs on a Python other programs share too."""
    from insertcoin import desktop
    if not desktop.installed_copy(): return []
    folder = os.path.dirname(os.path.abspath(sys.executable))
    return [os.path.join(folder, exe) for exe in ("python.exe", "pythonw.exe") if os.path.isfile(os.path.join(folder, exe))]


def _value(name):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k: v = winreg.QueryValueEx(k, name)[0]
    except OSError: return None
    return v if isinstance(v, str) else None


def _asked():
    try:
        with open(ASKED, encoding="utf-8") as f: return set(json.load(f).get("asked", []))
    except (OSError, ValueError, AttributeError): return set()


def _remember(asked):
    os.makedirs(os.path.dirname(ASKED), exist_ok=True)
    with open(ASKED, "w", encoding="utf-8") as f: json.dump({"version": 1, "asked": sorted(asked)}, f, indent=1)


def choose(found=None, programs=None):
    """Apply the rule above (Windows only). Returns the line for the log, or None on Linux."""
    if not WINDOWS: return None
    found = chips() if found is None else found
    if not found: return "Graphics chips: couldn't be listed (nothing changed)"
    line = "Graphics chips: " + ", ".join(found)
    if len(found) < 2: return line + " (one chip: nothing to choose)"
    programs = own_pythons() if programs is None else programs
    if not programs:
        return line + f". Not set by Insert Coin (it runs on a shared Python): choose in {WHERE}"
    import winreg
    asked, said, now_asked = _asked(), [], []
    for exe in programs:
        now = _value(exe)
        if now is not None and exe not in asked:                      # the player's own choice in Windows: theirs
            choice = CHOICES.get(now.replace("GpuPreference=", "").strip(";").split(";")[0], now)
            said.append(f"kept the choice made in Windows for {os.path.basename(exe)}: {choice}")
        elif exe not in asked:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as k: winreg.SetValueEx(k, exe, 0, winreg.REG_SZ, HIGH)
            asked.add(exe); _remember(asked); now_asked.append(os.path.basename(exe))
    if now_asked: said.insert(0, "asked Windows for its high-performance chip for " + " and ".join(now_asked))
    if not said: return line + f" (Insert Coin's choice made before; {WHERE} changes it)"
    text = "; ".join(said)
    return line + ". " + text[0].upper() + text[1:] + f" ({WHERE} changes it)"
