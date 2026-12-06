"""Pairing a Bluetooth controller from the pad (Controllers > Pair a controller), through BlueZ's `bluetoothctl`.

Two routes:
- PS3 pads (and their clones) pair over a USB cable: BlueZ's sixaxis plugin writes this computer's address into
  the pad when it is plugged in and asks the Bluetooth agent to authorize it. Insert Coin is that agent while the
  pairing screen is open, and answers yes only to the controller (HID) service, only while it asked you to plug a
  PS3 pad in, then trusts it (so PS reconnects it later). Unplug it and press PS: it connects wirelessly. A pad BlueZ already has a record of isn't set up
  again on plug-in (and may have been moved to another computer since), so that one record is forgotten first.
- Every other pad (PS4/PS5, Xbox, Switch Pro, 8BitDo...): put it in pairing mode; Insert Coin searches, you pick it,
  and it is paired, trusted and connected; the agent confirms only that pad's pairing.

Insert Coin never restarts or resets Bluetooth (on some machines that leaves keyboards and mice off until a reboot)
and changes no system setting by itself: `insert-coin --allow-ps3-controllers` makes the one change
PS3 clones need, in a terminal, after asking. Many PS3 clones can't bond, which BlueZ refuses by default (ClassicBondedOnly in
/etc/bluetooth/input.conf); bonded_only() reads it so the screen can point to that command.
"""
import os, re, shutil, struct, subprocess, threading, time

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x01|\x02")
ADDR = r"([0-9A-F]{2}(?::[0-9A-F]{2}){5})"
IS_ADDR = re.compile(ADDR)
NEW = re.compile(r"\[NEW\] Device " + ADDR + r" (.*)")
NAME = re.compile(r"\[CHG\] Device " + ADDR + r" (?:Name|Alias): (.*)")
GONE = re.compile(r"\[DEL\] Device " + ADDR)
HID = "00001124"
READY_WAIT = 3.0                                                    # seconds to wait for bluetoothctl's own agent                                                    # the Human Interface Device service: controllers
PADLIKE = re.compile(r"controller|gamepad|game ?pad|joy|xbox|8bitdo|pro con|wireless controller|dualsense|dualshock|"
                     r"playstation|nintendo|stadia|shield|gamesir|ipega", re.I)
INPUT_CONF = "/etc/bluetooth/input.conf"
PROMPT = re.compile(r"(?:\[agent\] )?(?:Authorize service|Confirm passkey|Accept pairing|Request confirmation)[^\n]*?"
                    r"\(yes/no\):|(?:\[agent\] )?Enter PIN code:|(?:\[agent\] )?Enter passkey \(number in 0-999999\):")


def program():
    return os.environ.get("INSERT_COIN_BLUETOOTHCTL") or shutil.which("bluetoothctl")


def bonded_only(path=INPUT_CONF):
    """True when BlueZ accepts input devices only once they are bonded (its default), which many PS3 clones can't do."""
    try:
        with open(path) as f:
            for line in f:
                m = re.match(r"\s*ClassicBondedOnly\s*=\s*(\w+)", line)
                if m: return m.group(1).lower() != "false"
    except OSError:
        pass
    return True


def allow_ps3(ask=input, run=subprocess.run, out=print, path=INPUT_CONF):
    """insert-coin --allow-ps3-controllers: let PS3-style controllers connect (ClassicBondedOnly=false), with a backup,
    after asking. Uses sudo in the terminal. Never restarts Bluetooth: a restart is what makes the setting count."""
    if not bonded_only(path):
        out("PS3-style controllers are already allowed on this computer (ClassicBondedOnly=false in " + path + ").")
        return 0
    out("Many PS3-style controllers can't make the secure Bluetooth link Linux asks for by default, so they\n"
        "are approved but never connect. This adds one line to " + path + ":\n\n"
        "    ClassicBondedOnly=false\n\n"
        "It lets controller-type Bluetooth devices (controllers, keyboards, mice) connect without that secure\n"
        "link. A copy of the file is kept as " + path + ".backup. sudo will ask for your password.")
    try: yes = ask("Allow PS3-style controllers? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError: yes = False
    if not yes: out("Nothing changed."); return 1
    steps = [["sudo", "cp", path, path + ".backup"],
             ["sudo", "sh", "-c", f"printf '\\nClassicBondedOnly=false\\n' >> '{path}'"]]
    for cmd in steps:
        if run(cmd).returncode != 0: out("That didn't work, so nothing more was changed."); return 1
    out("Done. Restart the computer for it to count (restarting only Bluetooth can leave keyboards and mice\n"
        "off until a reboot on some computers), then pair the controller again: Controllers > Pair a controller.")
    return 0


def looks_like_a_pad(name):
    return bool(PADLIKE.search(name or ""))


class Session:
    """One bluetoothctl run while the pairing screen is open. feed() takes its output (also used by the tests);
    the screen reads the fields and calls ps3(), search(), pair(addr) and close()."""

    def __init__(self, run=True):
        self.proc = None; self.lock = threading.Lock(); self.buf = ""
        self.mode = None                                            # None / "ps3" / "search" / "pair"
        self.target = None                                          # the address being paired
        self.known = set()                                          # devices this computer already had
        self.found = {}                                             # address -> name, in the order found
        self.new = []                                               # addresses that appeared since start
        self.authorized = 0.0                                       # when a PS3 pad was last approved (time)
        self.paired = self.trusted = self.connected = False
        self.error = None; self.log = []; self.powered = None
        self.ready = False; self.waiting = []                       # commands held until bluetoothctl is connected
        self.agent = None                                           # True once BlueZ took Insert Coin as its agent
        if run: self.start()

    # -- the bluetoothctl process
    def start(self):
        exe = program()
        if not exe: self.error = "no-bluez"; return
        try:
            import fcntl, pty, termios                              # Linux only, so loaded here, not at the top
        except ImportError:
            self.error = "no-bluez"; return
        try:
            # In a pseudo-terminal: bluetoothctl only acts as the agent when it can ask questions (a terminal);
            # through a plain pipe it says "Failed to register agent object". Wide, so lines never wrap.
            self.fd, tty = pty.openpty()
            fcntl.ioctl(tty, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 1000, 0, 0))
            self.proc = subprocess.Popen([exe], stdin=tty, stdout=tty, stderr=tty, start_new_session=True, close_fds=True,
                                         env=dict(os.environ, TERM="dumb"))
            os.close(tty)
        except OSError:
            self.error = "no-bluez"; return
        threading.Thread(target=self._read, daemon=True).start()
        for cmd in ("default-agent", "show", "devices"): self.send(cmd)
        threading.Timer(READY_WAIT, self._late).start()

    def _late(self):
        """No "Agent registered" yet (an older bluetoothctl that doesn't register one by itself): ask for one."""
        with self.lock:
            if self.ready or not self.proc: return
            self.ready = True; self.waiting[:0] = ["agent on"]
            for cmd in self.waiting: self.send(cmd)
            self.waiting = []

    def _read(self):
        while self.proc and self.proc.poll() is None:
            try: chunk = os.read(self.fd, 4096)
            except OSError: break
            if not chunk: break
            self.feed(chunk.decode("utf-8", "replace"))

    def send(self, cmd):
        if not self.ready and self.proc: self.waiting.append(cmd); return   # sent once its prompt shows
        self.log.append("> " + cmd)
        try:
            if self.proc and self.proc.poll() is None: os.write(self.fd, (cmd + "\n").encode())
        except OSError: pass

    def close(self):
        p, self.proc = self.proc, None
        if not p: return
        try:
            if self.mode == "search": os.write(self.fd, b"scan off\n")
            os.write(self.fd, b"quit\n")
        except OSError: pass
        try: p.wait(2)
        except subprocess.TimeoutExpired: p.kill(); p.wait(1)
        try: os.close(self.fd)
        except OSError: pass

    # -- what bluetoothctl says
    def feed(self, text):
        with self.lock:
            self.buf += ANSI.sub("", text).replace("\r", "\n")
            if not self.ready and "Agent registered" in self.buf:   # connected to bluetoothd, agent up (it does
                self.ready = True                                   # that by itself in a terminal)
                for cmd in self.waiting: self.send(cmd)
                self.waiting = []
            while True:                                             # questions end without a newline, often mid-line
                m = PROMPT.search(self.buf)
                if not m: break
                for ln in self.buf[:m.start()].split("\n"): self._line(ln)
                self.buf = self.buf[m.end():]
                self._prompt(m.group(0).strip())
            *lines, self.buf = self.buf.split("\n")
            for ln in lines: self._line(ln)

    def _line(self, ln):
        ln = re.sub(r"^(?:\[[^\]]*\]# ?)+", "", ln.strip()).strip()                # output after the "[bluetooth]# " prompt
        if not ln: return
        self.log.append(ln)
        m = re.match(r"Device " + ADDR + r" (.*)", ln)
        if m and not ln.startswith("["):                            # the 'devices' list at the start
            self.known.add(m.group(1)); return
        if "Agent registered" in ln and self.agent:                 # again: bluetoothd restarted and bluetoothctl
            self.log.append("(bluetoothd came back)")               # reconnected; be the one that answers again
            self.send("default-agent")
        if "Agent registered" in ln or "Default agent request successful" in ln: self.agent = True
        elif "Failed to register agent" in ln or "No agent is registered" in ln: self.agent = False
        if re.search(r"Powered: (yes|no)", ln): self.powered = "yes" in ln.split("Powered:")[1]
        m = NEW.search(ln)
        if m:
            a, name = m.group(1), m.group(2).strip()
            if a not in self.known and a not in self.new: self.new.append(a)
            if name and name.replace("-", ":") != a: self.found[a] = name
            elif a not in self.found: self.found[a] = ""
            return
        m = NAME.search(ln)
        if m and m.group(1) in self.found: self.found[m.group(1)] = m.group(2).strip(); return
        m = GONE.search(ln)
        if m and m.group(1) != self.target: self.found.pop(m.group(1), None); return
        if "Pairing successful" in ln: self.paired = True; self.send(f"trust {self.target}") if self.target else None
        elif "Failed to pair" in ln:
            if "AlreadyExists" in ln: self.paired = True; self.send(f"trust {self.target}") if self.target else None
            else: self.error = "pair: " + ln.split("Failed to pair:")[-1].strip()
        elif self.target and re.search(r"Changing " + re.escape(self.target) + r" trust succeeded", ln):
            self.trusted = True; self.send(f"connect {self.target}")
        elif "Connection successful" in ln: self.connected = True
        elif "Failed to connect" in ln and self.mode == "pair":
            if "AlreadyConnected" in ln: self.connected = True
            else: self.error = "connect: " + ln.split("Failed to connect:")[-1].strip()

    def _prompt(self, q):
        """Answer the agent's questions: yes only to what the screen is waiting for, no to anything else."""
        self.log.append(q)
        yes = (self.mode == "ps3" and "Authorize service" in q and HID in q.lower()) or \
              (self.mode == "pair" and self.target and not self.paired and
               any(w in q for w in ("Confirm passkey", "Accept pairing", "Authorize service")))
        if "PIN code" in q or "passkey (number" in q:
            self.error = "pin"; self.send(""); return                # pads don't use PINs: cancel
        if yes and self.mode == "ps3": self.authorized = time.time()
        self.send("yes" if yes else "no")

    # -- what the screen asks for
    def ps3(self):
        self.mode = "ps3"; self.error = None

    def trust(self, addr):
        """Trust a PS3 pad Insert Coin approved: BlueZ's approval doesn't, and an untrusted pad can't reconnect with PS
        unless something approves it again (nothing does outside the pairing page), and is set up again, then
        forgotten, the next time it is plugged in to charge."""
        self.send(f"trust {addr}")

    def forget(self, addr):
        """Drop this computer's record of one device (bluetoothctl remove). A PS3 pad this computer knew before
        isn't set up again when it's plugged in, so a pad that was moved to another computer meanwhile could never
        come back; once forgotten, the next plug-in is handled like a new pad."""
        self.known.discard(addr); self.send(f"remove {addr}")

    def search(self):
        self.mode = "search"; self.error = None; self.send("scan on")

    def pair(self, addr):
        self.send("scan off"); self.mode = "pair"; self.target = addr; self.error = None
        self.paired = self.trusted = self.connected = False
        self.send(f"pair {addr}")

    def candidates(self):
        """[(address, name)] found while searching: pads first, unnamed ones last."""
        items = [(a, self.found.get(a, "")) for a in self.new if a in self.found]
        return sorted(items, key=lambda x: (not looks_like_a_pad(x[1]), not x[1]))
