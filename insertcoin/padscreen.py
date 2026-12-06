"""The Controllers screen (B menu > Controllers): every connected pad with its player number, wired or wireless,
battery and player light; pressing a button on a pad lights up its row. On a pad's row, left/right (or A) changes its
player number, swapping with the pad that had it; the order is remembered (players.py) and the built-in player uses
it. Its actions: pair a Bluetooth controller (pairscreen.py) and set up an unrecognised pad."""
import time, pygame
from insertcoin.logs import log
from pygame._sdl2 import controller as sdlc
from insertcoin import padinfo, players
from insertcoin.draw import H, W, rrect, text

INFO_EVERY = 2.0                                                    # seconds between battery/light re-reads
FLASH = 1.0                                                         # how long a row stays lit after a press


def player_order(names=None):
    """[(instance id, name)] of the pads the built-in player gives players to, in its order (engine.open_pads: every
    pad SDL recognises, by device index; player 1 also has the keyboard). `names`: instance id -> the name of the
    controller the app already has open (SDL's tidy name, e.g. "PS3 Controller"); pads aren't opened again here."""
    names = names or {}; out = []
    for i in range(sdlc.get_count()):
        if not sdlc.is_controller(i): continue
        try:
            j = pygame.joystick.Joystick(i)
            iid = j.get_instance_id(); out.append((iid, names.get(iid) or j.get_name()))
        except Exception: pass
    return out


class PadScreen:
    PAD_ACTIONS = ("Pair a controller", "Set up a controller")

    def open_pads_screen(self):
        self.screen_mode = "pads"; self.pads_sel = 0; self.pad_info = {}; self.pad_info_at = 0.0; self.pad_flash = {}
        self.sfx.play("select")

    def players_now(self):
        """[(instance id, name, lasting id)] of the connected players' pads, in player order."""
        names = {}
        for c in self.pads.values():
            try: names[c.as_joystick().get_instance_id()] = c.name
            except Exception: pass
        keyed = [((iid, name), self.pad_details(iid)["id"]) for iid, name in player_order(names)]
        return [(iid, name, key) for (iid, name), key in players.arrange(keyed, players.load())]

    def remember_players(self):
        """New pads join the remembered order behind the ones already known (not while rendering sample screens)."""
        if getattr(self, "shot", None): return
        try:
            order = players.load(); ids = [key for _, _, key in self.players_now()]
            new = players.remember(ids, order)
            if new != order: players.save(new)
        except Exception as e: log.warning("Could not remember the player order: %s", e)

    def change_player(self, k, step):
        """Give the pad on player row k the next (step=1) or previous number, swapping with the pad that has it."""
        now = self.players_now()
        if len(now) < 2: self.err("Only one controller is connected: it is Player 1"); return
        j = (k + step) % len(now)
        ids = [key for _, _, key in now]
        if not ids[k] or not ids[j]: self.err("This controller can't be told apart from others, so its number can't be kept"); return
        try: players.save(players.moved(ids, players.load(), k, j))
        except Exception as e: self.err(f"Could not save the player order: {e}"); return
        self.sfx.play("move"); self.pad_flash[now[k][0]] = time.time() + FLASH
        self.say(f"{now[k][1]} is Player {j + 1} now, {now[j][1]} is Player {k + 1}")

    def pad_rows(self):
        """[(player number or None, instance id, name)]: players first, then pads used only in the menus."""
        names = {}
        for c in self.pads.values():
            try: names[c.as_joystick().get_instance_id()] = c.name
            except Exception: pass
        rows = [(n + 1, iid, name) for n, (iid, name, _) in enumerate(self.players_now())]
        rows += [(None, iid, j.get_name()) for iid, j in self.raw.items()]
        return rows

    def pad_details(self, iid):
        now = time.time()
        if not hasattr(self, "pad_info"): self.pad_info, self.pad_info_at = {}, now
        if now - self.pad_info_at > INFO_EVERY: self.pad_info = {}; self.pad_info_at = now
        if iid not in self.pad_info: self.pad_info[iid] = padinfo.of(iid)
        return self.pad_info[iid]

    def pad_pressed(self, iid):
        if self.screen_mode == "pads" and iid is not None: self.pad_flash[iid] = time.time() + FLASH

    def pads_press(self, act):
        if act == "start": act = "a"
        n = len(self.players_now())                                # player rows first, then the actions
        self.pads_sel = min(self.pads_sel, n + len(self.PAD_ACTIONS) - 1)
        if act in ("up", "down"):
            k = max(0, min(n + len(self.PAD_ACTIONS) - 1, self.pads_sel + (-1 if act == "up" else 1)))
            if k != self.pads_sel: self.pads_sel = k; self.sfx.play("move")
        elif self.pads_sel < n and act in ("left", "right", "a"):
            self.change_player(self.pads_sel, -1 if act == "left" else 1)
        elif act == "a":
            choice = self.PAD_ACTIONS[self.pads_sel - n]
            if choice == "Set up a controller": self.sfx.play("select"); self.setup_from_menu()
            elif choice == "Pair a controller": self.open_pairing()
        elif act == "b":
            self.screen_mode = "quit"; self.quit_sel = self.POWER_MENU.index("Controllers"); self.sfx.play("back")

    def draw_pads(self):
        self.draw_background((60, 70, 100))
        rows = self.pad_rows()
        self.draw_header("Controllers", "Press a button on a controller to find it here" if rows
                         else "No controller connected - plug one in or switch it on")
        y, now = 200, time.time()
        n = sum(1 for num, _, _ in rows if num)
        for k, (num, iid, name) in enumerate(rows[:6]):
            d = self.pad_details(iid)
            lit = self.pad_flash.get(iid, 0) > now
            r = pygame.Rect(W / 2 - 600, y, 1200, 104)
            rrect(self.screen, (230, 232, 240) if lit else (40, 44, 60), r, 24)
            chosen = num is not None and self.pads_sel == k
            if chosen: rrect(self.screen, (245, 200, 80), r, 24, 4)
            ink, soft = ((20, 22, 30), (70, 75, 95)) if lit else ((240, 242, 248), (175, 180, 200))
            label = (f"‹ Player {num} ›" if chosen and n > 1 else f"Player {num}") if num else "Menus only"
            text(self.screen, self.fonts(34, True), label, (r.x + 30, r.centery),
                 ink, anchor="midleft", shadow=False)
            text(self.screen, self.fonts(30), name, (r.x + 300, r.centery - 18), ink, anchor="midleft", maxw=520, shadow=False)
            sub = "Set up in Insert Coin's menus; games don't use it yet" if num is None and iid in self.raw_map \
                else "Not set up yet: choose Set up a controller" if num is None else \
                ("The keyboard plays as Player 1 too" if num == 1 else "")
            if sub: text(self.screen, self.fonts(22), sub, (r.x + 300, r.centery + 22), soft, anchor="midleft", maxw=520, shadow=False)
            facts = [{"wired": "Wired", "wireless": "Wireless"}.get(d["link"])]
            if d["battery"] is not None: facts.append(f"Battery {d['battery']}%" + (", charging" if d["charging"] else ""))
            elif d["charging"]: facts.append("Charging")
            if d["light"]: facts.append(f"Light {d['light']}")
            text(self.screen, self.fonts(26), "  ·  ".join(f for f in facts if f), (r.right - 40, r.centery), soft,
                 anchor="midright", shadow=False)
            y += 122
        if len(rows) > 6: text(self.screen, self.fonts(24), f"and {len(rows) - 6} more", (W / 2, y), (175, 180, 200), anchor="midtop")
        for k, lbl in enumerate(self.PAD_ACTIONS):
            r = pygame.Rect(0, 0, 480, 70); r.center = (W / 2, H - 190 - (len(self.PAD_ACTIONS) - 1 - k) * 86)
            on = self.pads_sel == n + k
            rrect(self.screen, (230, 232, 240) if on else (55, 58, 75), r, 20)
            text(self.screen, self.fonts(32, True), lbl, r.center, (20, 22, 30) if on else (230, 232, 240), anchor="center", shadow=False)
        self.draw_hints([("a", "Change player number"), ("b", "Back")] if self.pads_sel < n and n > 1
                        else [("a", "Choose"), ("b", "Back")])
