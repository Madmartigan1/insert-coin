"""Controllers > Pair a controller: the pages that walk through pairing on the pad (the Bluetooth side is pairing.py).

Pages: choose (PS3 with a cable / another wireless pad) -> ps3_plug -> ps3_press -> done, or search -> pairing -> done;
blocked (a PS3 clone BlueZ won't let in: the one-time fix), fail, nobluez, off. B leaves from any page."""
import sys, time, pygame
from insertcoin import pairing
from insertcoin.draw import H, W, rrect, text
from insertcoin.logs import log

PS3_WAIT = 8            # seconds after a PS3 pad is plugged in (on this page) without being asked about: paired before
PRESS_WAIT = 30         # seconds to unplug it and press PS
SETTLE = 3              # seconds to keep a just-approved PS3 pad plugged in: the clones ask twice, and BlueZ forgets
                        # the pad if the cable comes out while it is still asking
PAIR_WAIT = 45          # seconds for another pad to pair and connect
CHOOSE = ("A PS3 controller, with its USB cable", "Another wireless controller")


class PairScreen:

    def open_pairing(self):
        self.screen_mode = "pair"; self.sfx.play("select")
        self.pair = {"page": "choose", "sel": 0, "s": None, "t": time.time(), "msg": "", "name": ""}

    def pair_page(self, page, **kw):
        self.pair.update(page=page, t=time.time(), sel=0, **kw)

    def close_pairing(self, back=True):
        s = self.pair.get("s") if getattr(self, "pair", None) else None
        if s: s.close()
        if back: self.screen_mode = "pads"; self.sfx.play("back")

    def pads_now(self):
        """{lasting id or instance id: (name, link, player number)} of the controllers connected now."""
        out = {}
        for n, (iid, name, key) in enumerate(self.players_now()):
            out[key or iid] = (name, padinfo_link(self, iid), n + 1)
        return out

    def start_session(self):
        if not pairing.program(): self.pair_page("nobluez"); return None
        s = pairing.Session()
        if s.error == "no-bluez": self.pair_page("nobluez"); return None
        self.pair["s"] = s
        return s

    def pair_press(self, act):
        p = self.pair; page = p["page"]
        if act == "b":
            if page in ("search", "pairing", "ps3_plug", "ps3_press"): log.info("Pairing cancelled at %s", page)
            return self.close_pairing()
        if page == "choose":
            if act in ("up", "down"): p["sel"] = 1 - p["sel"]; self.sfx.play("move")
            elif act in ("a", "start"):
                s = self.start_session()
                if not s: return
                self.sfx.play("select")
                p["before"] = self.pads_now()
                if p["sel"] == 0:
                    # BlueZ asks about a PS3 pad the moment it is plugged in: one already in (e.g. the pad used to get
                    # here) was asked about before Insert Coin could answer, so it has to come out and go in again.
                    s.ps3(); self.pair_page("ps3_plug", wired=self.wired_now()); log.info("Pairing: PS3 controller (USB cable)")
                else: s.search(); self.pair_page("search"); log.info("Pairing: searching for wireless controllers")
        elif page == "search":
            found = p["s"].candidates() if p["s"] else []
            if act in ("up", "down") and found:
                p["sel"] = max(0, min(len(found) - 1, p["sel"] + (-1 if act == "up" else 1))); self.sfx.play("move")
            elif act in ("a", "start") and found:
                addr, name = found[min(p["sel"], len(found) - 1)]
                p["before"] = self.pads_now(); p["s"].pair(addr); self.sfx.play("select")
                self.pair_page("pairing", name=name or addr, addr=addr); log.info("Pairing: %s", name or "a controller")
        elif page in ("fail", "nobluez", "off") and act in ("a", "start") and not (page == "nobluez" and sys.platform == "win32"):
            self.close_pairing(back=False); self.open_pairing()
        elif page in ("done", "blocked") and act in ("a", "start"):
            self.close_pairing()

    def pair_poll(self):
        """Move the pages along as Bluetooth answers and pads come and go (called every frame)."""
        p = self.pair; s = p.get("s"); page = p["page"]; waited = time.time() - p["t"]
        if s and s.powered is False and page in ("ps3_plug", "search", "pairing"):
            s.close(); self.pair_page("off"); return
        if page == "ps3_plug":
            wired = self.wired_now()
            p["wired"] = p.get("wired", set()) & wired              # pads that were in at the start and still are
            if s.authorized: self.ps3_approved(wired - p["wired"]); log.info("Pairing: PS3 controller approved")
            elif wired - p["wired"]:                                # plugged in while this page waited
                p.setdefault("wired_at", time.time())
                if time.time() - p["wired_at"] > PS3_WAIT:           # and not asked about: this computer knew it already,
                    old = self.stale_record(wired - p["wired"])     # but the pad may point to another computer now
                    if old:                                         # forget it; plugged in again, it counts as new
                        s.forget(old); p.setdefault("cleared", set()).add(old)
                        p["wired"] = wired; p.pop("wired_at", None)
                        log.info("Pairing: forgot this computer's old record of a PS3 controller; asked to plug it in again")
                    else:
                        self.ps3_approved(wired - p["wired"]); log.info("Pairing: PS3 controller known already")
            else: p.pop("wired_at", None)
        elif page == "ps3_press":
            if not p.get("trusted") and time.time() >= p.get("settle", 0):
                for a in p.get("addrs", ()): s.trust(a)
                p["trusted"] = True
            new = self.new_wireless(p.get("before", {}))
            if new: return self.paired_now(new)
            if waited > PRESS_WAIT:
                if pairing.bonded_only(): self.pair_page("blocked"); log.info("Pairing: PS3 controller blocked by ClassicBondedOnly")
                else: self.pair_page("fail", msg="The controller didn't connect. Try again, and press PS after unplugging it")
        elif page == "pairing":
            new = self.new_wireless(p.get("before", {}))
            if s.connected and new: return self.paired_now(new)
            if s.error and s.error != "pin":
                self.pair_page("fail", msg=f"Pairing didn't work ({s.error}). Put the controller in pairing mode and try again")
            elif s.error == "pin":
                self.pair_page("fail", msg="That device asks for a PIN code, which controllers don't use. Choose your controller")
            elif waited > PAIR_WAIT:
                self.pair_page("fail", msg="The controller didn't connect in time. Put it in pairing mode and try again")

    def ps3_approved(self, keys):
        """On to "unplug it and press PS", after SETTLE seconds; the pad is trusted once those are up."""
        addrs = sorted({str(k).upper() for k in keys if pairing.IS_ADDR.fullmatch(str(k).upper())})
        self.pair_page("ps3_press", before=self.pads_now(), addrs=addrs, settle=time.time() + SETTLE, trusted=False)
        self.pair["t"] += SETTLE                                    # the PS countdown starts after the settle

    def stale_record(self, keys):
        """The Bluetooth address of a newly plugged-in pad this computer has an old record of (not cleared yet)."""
        s = self.pair.get("s")
        for k in sorted(keys):
            a = str(k).upper()
            if s and a in s.known and a not in self.pair.get("cleared", ()): return a
        return None

    def wired_now(self):
        return {k for k, (_, link, _) in self.pads_now().items() if link == "wired"}

    def new_wireless(self, before):
        now = self.pads_now()
        return next(((k, v) for k, v in now.items() if v[1] == "wireless" and (k not in before or before[k][1] != "wireless")), None)

    def paired_now(self, new):
        key, (name, _, num) = new
        s = self.pair.get("s")
        if s and s.mode == "ps3" and pairing.IS_ADDR.fullmatch(str(key).upper()): s.trust(str(key).upper())
        self.close_pairing(back=False); self.remember_players()
        self.pair_page("done", name=name, num=num); self.sfx.play("select")
        log.info("Pairing: %s connected as Player %d", name, num)

    def draw_pair(self):
        self.pair_poll()
        p = self.pair; page = p["page"]
        self.draw_background((60, 70, 100))
        self.draw_header("Pair a controller", "Connect a wireless controller to this computer")
        def lines(rows, y=300, size=34, color=(225, 228, 238)):
            for ln in rows:
                text(self.screen, self.fonts(size), ln, (W / 2, y), color, anchor="midtop", maxw=1500); y += size + 22
            return y
        def buttons(labels, sel, y):
            for k, lbl in enumerate(labels):
                r = pygame.Rect(0, 0, 900, 74); r.center = (W / 2, y + k * 92)
                rrect(self.screen, (230, 232, 240) if k == sel else (55, 58, 75), r, 20)
                text(self.screen, self.fonts(30, True), lbl, r.center, (20, 22, 30) if k == sel else (230, 232, 240),
                     anchor="center", shadow=False, maxw=860)
        dots = "." * (int(time.time() * 2) % 4)
        hints = [("b", "Back")]
        if page == "choose":
            lines(["Which controller?"]); buttons(CHOOSE, p["sel"], 470); hints = [("a", "Choose"), ("b", "Back")]
        elif page == "ps3_plug":
            if p.get("wired") and p.get("cleared"):
                lines(["This computer remembered that controller from before,", "and it may belong to another computer now.",
                       "That's cleared: unplug the USB cable, then plug it back in"], color=(225, 228, 238))
            elif p.get("wired"):
                lines(["Unplug the PS3 controller's USB cable,", "then plug it back in", "",
                       "Insert Coin can only approve it at the moment it's plugged in"], color=(225, 228, 238))
            else:
                lines(["Plug the PS3 controller into this computer", "with its USB cable", "", "Waiting for it" + dots])
        elif page == "ps3_press":
            if time.time() < p.get("settle", 0):
                lines(["Approved", "", "Keep the cable in for a moment" + dots], color=(255, 255, 255))
            else:
                left = max(0, min(PRESS_WAIT, int(PRESS_WAIT - (time.time() - p["t"]) + 0.99)))
                lines(["Now unplug the cable", "and press the controller's PS button", "",
                       f"Waiting for it to connect{dots}  {left}"], color=(255, 255, 255))
        elif page == "search":
            found = p["s"].candidates() if p["s"] else []
            y = lines(["Put your controller in pairing mode:",
                       "PS4: hold Share + PS · PS5: hold Create + PS · Xbox: hold the pair button on top",
                       "Switch Pro: hold the sync button · 8BitDo: see its manual"], 230, 28, (200, 205, 220))
            if not found: lines(["Searching" + dots], y + 60)
            else:
                p["sel"] = min(p["sel"], len(found) - 1)
                buttons([name or addr for addr, name in found[:5]], p["sel"], y + 70)
                hints = [("a", "Pair"), ("b", "Back")]
        elif page == "pairing":
            lines([f"Pairing {p['name']}" + dots, "", "Leave it in pairing mode until it connects"])
        elif page == "done":
            lines([f"{p['name']} is connected", f"It plays as Player {p['num']}", "",
                   "Next time, just switch it on"]); hints = [("a", "Done")]
        elif page == "blocked":
            y = lines(["The controller was approved, but this computer's Bluetooth won't let it in.",
                       "Many PS3-style controllers can't make the secure link Linux asks for by default.",
                       "To allow them, open a terminal once and type:"], 230, 28)
            text(self.screen, self.fonts(40, True), "insert-coin --allow-ps3-controllers", (W / 2, y + 20), (245, 200, 80),
                 anchor="midtop")
            lines(["It says what it changes and asks first. Then restart the computer,",
                   "and pair the controller again here."], y + 120, 26, (200, 205, 220))
            hints = [("a", "OK")]
        elif page == "nobluez":
            if sys.platform == "win32":                     # Windows pairs controllers itself
                lines(["On Windows, pair the controller in Windows itself:",
                       "Settings > Bluetooth & devices > Add device. It then shows up here."], 330, 30)
            else:
                lines(["Bluetooth pairing needs BlueZ's bluetoothctl, which isn't installed.",
                       "Install the 'bluez' package, or pair the controller in your system's Bluetooth settings."], 330, 30)
            hints = [("b", "Back")] if sys.platform == "win32" else [("a", "Try again"), ("b", "Back")]
        elif page == "off":
            lines(["Bluetooth is switched off.", "Switch it on in your system settings, then try again."], 330, 30)
            hints = [("a", "Try again"), ("b", "Back")]
        elif page == "fail":
            lines([p["msg"]], 360, 30); hints = [("a", "Try again"), ("b", "Back")]
        self.draw_hints(hints)


def padinfo_link(app, iid):
    return app.pad_details(iid)["link"]
