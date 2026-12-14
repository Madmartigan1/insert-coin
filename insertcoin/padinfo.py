"""What Linux knows about a connected controller that SDL doesn't tell: a lasting id (the Bluetooth address or USB
serial), whether it is wired or wireless, its battery and which of its player lights is on.

SDL 2 gives each pad's device file (SDL_JoystickPath, e.g. /dev/input/event16); the kernel's input and HID drivers
publish the rest under /sys/class/input/<event>/device: `uniq` (the address the HID driver reports), `id/bustype`
(0x03 USB, 0x05 Bluetooth), the battery in `device/power_supply/*/capacity|status` (hid-sony, hid-playstation,
hid-nintendo, xpadneo...) and the player lights in `device/leds/*`. Every read is optional: on other systems, or for a
pad that publishes nothing, the fields stay None and the screen leaves them out.
"""
import ctypes as C, glob, os, re

BUS = {0x03: "wired", 0x05: "wireless"}
LIGHT = re.compile(r"(?:::sony|:player-|::player)(\d)$")    # hid-sony sony1..4, hid-playstation/-nintendo player-N

_sdl = None


def sdl():
    """The SDL 2 library pygame-ce uses (already loaded in this process, so opening it again shares its state)."""
    global _sdl
    if _sdl is None:
        _sdl = False
        try:
            import pygame
            here = os.path.dirname(pygame.__file__)
            libs = sorted(glob.glob(os.path.join(here, "..", "pygame_ce.libs", "libSDL2-2*.so*")))
            dll = os.path.join(here, "SDL2.dll")                    # Windows: pygame-ce keeps SDL beside itself
            lib = C.CDLL(dll if os.name == "nt" else libs[0] if libs else "libSDL2-2.0.so.0")
            lib.SDL_JoystickPath.restype = C.c_char_p
            lib.SDL_JoystickPath.argtypes = [C.c_void_p]
            lib.SDL_JoystickFromInstanceID.restype = C.c_void_p
            lib.SDL_JoystickFromInstanceID.argtypes = [C.c_int]
            _sdl = lib
        except Exception:
            pass
    return _sdl or None


def device_path(instance_id):
    """/dev/input/eventN of an open joystick, or None."""
    lib = sdl()
    if not lib: return None
    try:
        j = lib.SDL_JoystickFromInstanceID(instance_id)
        p = lib.SDL_JoystickPath(j) if j else None
        return p.decode() if p else None
    except Exception:
        return None


def _read(path):
    try:
        with open(path) as f: return f.read().strip()
    except OSError:
        return None


def info(dev_path, sys_root="/sys/class/input"):
    """{'id', 'link', 'battery', 'charging', 'light'} for a device file; values are None when unknown."""
    out = {"id": None, "link": None, "battery": None, "charging": False, "light": None}
    if not dev_path: return out
    d = os.path.join(sys_root, os.path.basename(dev_path), "device")
    uniq = _read(os.path.join(d, "uniq"))
    if uniq: out["id"] = uniq.lower()
    bus = _read(os.path.join(d, "id", "bustype"))
    try: out["link"] = BUS.get(int(bus, 16)) if bus else None
    except ValueError: pass
    for ps in sorted(glob.glob(os.path.join(d, "device", "power_supply", "*"))):
        if _read(os.path.join(ps, "scope")) not in (None, "Device"): continue
        cap = _read(os.path.join(ps, "capacity"))
        if cap and cap.isdigit():
            out["battery"] = int(cap)
            status = _read(os.path.join(ps, "status"))
            out["charging"] = status in ("Charging", "Full") and out["link"] == "wired"
            if out["charging"] and status == "Charging" and out["battery"] == 100:
                out["battery"] = None                           # a PS3 pad on its cable always says 100%: unknown
            break
    lit = []
    for led in glob.glob(os.path.join(d, "device", "leds", "*")):
        m = LIGHT.search(led)
        if m and (_read(os.path.join(led, "brightness")) or "0") not in ("0", ""): lit.append(int(m.group(1)))
    if len(lit) == 1: out["light"] = lit[0]                     # several lit: a pattern, not a player number
    return out


def of(instance_id):
    return info(device_path(instance_id))
