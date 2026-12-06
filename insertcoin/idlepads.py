"""Switching idle wireless controllers off, as a games console does.

Linux keeps a Bluetooth controller connected for as long as its battery lasts: BlueZ's IdleTimeout (input.conf) is
off by default, and a PS3 pad only switches itself off when the console tells it to. So Insert Coin does it: a
wireless controller that sends nothing for `controller_timeout` minutes (settings.json, 10 by default, 0 = never) is
disconnected with `bluetoothctl disconnect`, which needs no root. The pad then switches itself off; its home button
(PS, Xbox...) wakes it and reconnects it as usual.

Only while Insert Coin can see the pads: in the menus, and in the built-in player while a game is paused (a game being
played never loses a pad this way). Wired pads, and pads whose address isn't known, are left alone.
"""
import re, subprocess, threading, time

from insertcoin import padinfo

DEFAULT = 10                                  # minutes
LONGEST = 240
ADDRESS = re.compile(r"^[0-9a-f]{2}(?::[0-9a-f]{2}){5}$")
STICK = 0.5                                   # a stick or trigger counts as used past half way (drift doesn't)


def minutes(settings):
    """The time from the settings, as a whole number of minutes; 0 = never."""
    try: m = int(settings.get("controller_timeout", DEFAULT))
    except (TypeError, ValueError): return DEFAULT
    return m if 0 <= m <= LONGEST else DEFAULT


def disconnect(addr):
    """Ask BlueZ to drop one device's connection, without waiting for it (in a thread: bluetoothctl can be slow)."""
    from insertcoin.pairing import program
    prog = program()
    if not prog: return False
    def go():
        try: subprocess.run([prog, "disconnect", addr], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=15)
        except (OSError, subprocess.SubprocessError): pass
    threading.Thread(target=go, daemon=True).start()
    return True


class IdleWatch:
    """Remembers when each controller (by SDL instance id) was last used; check() switches off the idle wireless ones.
    `about` gives a pad's padinfo fields, `off` drops a connection, `now` is the clock (all replaceable for tests)."""
    CHECK_EVERY = 5.0

    def __init__(self, mins, about=padinfo.of, off=disconnect, now=time.monotonic):
        self.limit = mins * 60
        self.about, self.off, self.now = about, off, now
        self.last = {}; self.sent = set(); self.next = 0.0

    def used(self, iid):
        if iid is None: return
        self.last[iid] = self.now(); self.sent.discard(iid)

    def restart(self):
        """Everyone starts again from now (after a game, when a pause starts)."""
        self.last.clear(); self.sent.clear()

    def check(self, iids, names=None):
        """Called often; looks every few seconds. iids: the controllers connected now. Returns the names switched off."""
        t = self.now()
        if not self.limit or t < self.next: return []
        self.next = t + self.CHECK_EVERY
        done = []
        for iid in list(self.last):
            if iid not in iids: self.last.pop(iid, None); self.sent.discard(iid)
        for iid in iids:
            since = self.last.setdefault(iid, t)                  # first seen: counts from now
            if iid in self.sent or t - since < self.limit: continue
            self.sent.add(iid)                                     # once: a wired or unknown pad isn't asked again
            info = self.about(iid)
            addr = (info.get("id") or "").lower()
            if info.get("link") != "wireless" or not ADDRESS.match(addr): continue
            if self.off(addr): done.append((names or {}).get(iid, "Controller"))
        return done


def moved(e_value, scale=32767):
    """Whether an axis event is real use (a stick pushed or a trigger pressed), not drift."""
    return abs(e_value) / scale > STICK


def command(word, out=print, running=None):
    """insert-coin --controller-timeout [MINUTES|off]: show or change the time. Returns the exit code."""
    import json, os
    from paths import CONFDIR
    from insertcoin.settings import load_settings
    now = minutes(load_settings())
    said = (f"Insert Coin switches a wireless controller off after {now} minute{'' if now == 1 else 's'} without use."
            if now else "Insert Coin never switches wireless controllers off (off).")
    if word is None:
        out(f"{said}\n"
            f"Change it with: insert-coin --controller-timeout MINUTES (1-{LONGEST}) or off"); return 0
    w = word.strip().lower()
    if w in ("off", "never", "0"): m = 0
    elif w.isdigit() and 1 <= int(w) <= LONGEST: m = int(w)
    else: out(f"insert-coin: --controller-timeout takes a number of minutes (1-{LONGEST}) or off"); return 2
    if running is None:
        from insertcoin.backup import running_elsewhere as running
    if running():
        out("Close Insert Coin first: it keeps its settings in memory and would write the old time back."); return 1
    path = f"{CONFDIR}/settings.json"
    try:
        with open(path) as f: s = json.load(f)
        if not isinstance(s, dict): s = {}
    except (OSError, ValueError): s = {}
    s["controller_timeout"] = m                                   # only this setting: the others stay as they are
    os.makedirs(CONFDIR, exist_ok=True)
    with open(path + ".tmp", "w") as f: json.dump(s, f, indent=2)
    os.replace(path + ".tmp", path)
    out(f"Done: a wireless controller is switched off after {m} minute{'' if m == 1 else 's'} without use." if m else
        "Done: Insert Coin never switches wireless controllers off now.")
    return 0
