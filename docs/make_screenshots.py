#!/usr/bin/env python3
"""Render the README screenshots from a made-up demo library.

Every game here is fictional and all artwork (box art, snapshots, title screens) is drawn by this
script, so the screenshots contain no third-party artwork and nothing from a real game collection.
Your own setup is never read: every folder Insert Coin uses (also Windows' %APPDATA% and %LOCALAPPDATA%) points
into a throwaway home folder, and nothing is saved unless that holds and only the demo systems are shown.

    python3 docs/make_screenshots.py            # writes docs/screenshots/*.png
    python3 docs/make_screenshots.py --gif DIR  # writes the frames of docs/demo.gif into DIR (see make_gif below)
    python3 docs/make_screenshots.py --social FILE   # the 1280 x 640 picture GitHub shows when the repo is shared

Render on Linux with the Ubuntu / DejaVu fonts, so new images match the others.
"""
import hashlib, json, os, random, runpy, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "screenshots")
APP = os.path.join(HERE, "..", "insert_coin.py")
SIZE = (1280, 720)                                     # README images are scaled down to keep the repo small

# Fictional systems too, so the public images name no real consoles or companies.
# playlist name -> (shown name, maker line, colour, fictional games)
SYSTEMS = {
    "Pixel Forge - Arcade Cabinet": ("Arcade Cabinet", "Coin-op classics", (226, 64, 64),
        ["Blaze Fist", "Cosmo Raiders", "Metal Moth", "Neon Brawlers", "Rocket Rally",
         "Sky Lancer", "Star Pilot X", "Thunder Alley", "Turbo Tanks", "Volt Viper"]),
    "Pixel Forge - 16-Bit Console": ("16-Bit Console", "Pixel Forge", (110, 90, 200),
        ["Aether Knights", "Bubble Brigade", "Crystal Lanterns", "Dune Runners", "Ember Quest", "Frostbite Falls",
         "Gearworks Rally", "Harbor Heroes", "Iron Lotus", "Jade Comet", "Kite Wars", "Lunar Harvest",
         "Moss Temple", "Nimbus Racer", "Orbit Odyssey"]),
    "Pixel Forge - Mega 16": ("Mega 16", "Pixel Forge", (30, 110, 210),
        ["Coral Kingdom", "Puzzle Pagoda", "Rogue Comet", "Sunset Striker", "Thunder Circuit", "Wavebreaker"]),
    "Pixel Forge - Pocket Handheld": ("Pocket Handheld", "Pixel Forge", (140, 160, 60),
        ["Block Garden", "Pocket Planet", "Tiny Towers", "Lantern Lane"]),
    "Pixel Forge - 32-Bit Disc System": ("32-Bit Disc System", "Pixel Forge", (110, 120, 140),
        ["Chrome Horizon", "Echo Protocol", "Glass Labyrinth", "Night Courier"]),
    "Pixel Forge - 8-Bit Home Computer": ("8-Bit Home Computer", "Pixel Forge", (170, 110, 60),
        ["Comet Catch", "Space Snake", "Warp Fox"]),
}
LIBRARY = {pl: v[3] for pl, v in SYSTEMS.items()}
REGIONS = ["World", "USA", "Japan", "Europe"]
FAVORITES = ["Ember Quest", "Neon Brawlers", "Chrome Horizon", "Coral Kingdom"]
# extra copies of a game, to show the Versions list (a region, a fan translation, a revision)
VERSIONS = {"Ember Quest": ["Japan", "Europe", "USA) (Rev 1", "Japan) (Translated En"]}
RECENT = ["Star Pilot X", "Ember Quest", "Tiny Towers", "Rogue Comet", "Echo Protocol"]


def palette(name):
    r = random.Random(hashlib.md5(name.encode()).hexdigest())
    base = [r.randint(40, 220) for _ in range(3)]
    return r, tuple(base), tuple(min(255, c + 70) for c in base), tuple(c // 3 for c in base)


def draw_art(pygame, font, name, root):
    """Box art, an in-game 'snapshot' and a title screen, all drawn from the game's name."""
    r, base, light, dark = palette(name)
    # box art 600x800
    box = pygame.Surface((600, 800))
    for y in range(800):
        t = y / 800; pygame.draw.line(box, tuple(int(light[i] * (1 - t) + dark[i] * t) for i in range(3)), (0, y), (600, y))
    for _ in range(14):
        pygame.draw.circle(box, tuple(min(255, c + r.randint(20, 90)) for c in base),
                           (r.randint(0, 600), r.randint(160, 640)), r.randint(20, 120), r.choice([0, 6]))
    pygame.draw.rect(box, (20, 20, 28), (0, 0, 600, 90)); pygame.draw.rect(box, (20, 20, 28), (0, 700, 600, 100))
    box.blit(font(34).render("PIXEL FORGE", True, light), (30, 26))
    words, lines, cur = name.upper().split(), [], ""
    for w in words:
        if font(84).size((cur + " " + w).strip())[0] < 540: cur = (cur + " " + w).strip()
        else: lines.append(cur); cur = w
    lines.append(cur)
    for k, ln in enumerate(lines):
        img = font(84).render(ln, True, (255, 255, 255)); sh = font(84).render(ln, True, (0, 0, 0))
        y = 470 + k * 90 - len(lines) * 45
        box.blit(sh, (300 - img.get_width() / 2 + 5, y + 5)); box.blit(img, (300 - img.get_width() / 2, y))
    box.blit(font(28).render("1 - 2 PLAYERS", True, (220, 220, 230)), (30, 740))
    # snapshot: a tiny pixel-art scene, scaled up with hard edges
    s = pygame.Surface((160, 120))
    for y in range(80):
        t = y / 80; pygame.draw.line(s, tuple(int(light[i] * (1 - t) + base[i] * t) for i in range(3)), (0, y), (160, y))
    pygame.draw.circle(s, (255, 230, 150), (r.randint(20, 140), r.randint(12, 34)), 9)
    for x in range(0, 160, 8):
        h = r.randint(4, 30); pygame.draw.rect(s, dark, (x, 80 - h, 8, h))
    pygame.draw.rect(s, tuple(c // 2 for c in base), (0, 80, 160, 40))
    for x in range(0, 160, 8):
        pygame.draw.rect(s, dark, (x, 80, 8, 8), 1)
    pygame.draw.rect(s, (255, 255, 255), (40, 64, 8, 16)); pygame.draw.rect(s, (230, 60, 60), (40, 60, 8, 6))
    snap = pygame.transform.scale(s, (640, 480))
    # title screen
    t = pygame.Surface((160, 120)); t.fill((8, 8, 20))
    for _ in range(40): t.set_at((r.randint(0, 159), r.randint(0, 119)), (200, 200, 255))
    f = pygame.font.Font(None, 22); img = f.render(name.upper(), False, light)
    t.blit(pygame.transform.scale(img, (min(150, img.get_width()), img.get_height())), (80 - min(150, img.get_width()) / 2, 40))
    t.blit(pygame.font.Font(None, 12).render("PUSH START", False, (255, 255, 255)), (58, 86))
    title = pygame.transform.scale(t, (640, 480))
    return box, snap, title


def build_home(pygame, root):
    ra = os.path.join(root, ".config", "retroarch")
    for d in ("playlists", "cores", "roms"): os.makedirs(os.path.join(ra, d), exist_ok=True)
    core = os.path.join(ra, "cores", "demo_libretro.so"); open(core, "w").close()
    fontpath = pygame.font.match_font("dejavusans,notosans,ubuntu", bold=True)
    fonts = {}
    font = lambda n: fonts.setdefault(n, pygame.font.Font(fontpath, n))
    items = {}
    for pl, games in LIBRARY.items():
        sysdir = "MAME" if pl.startswith("MAME") else pl
        for kind in ("Named_Boxarts", "Named_Snaps", "Named_Titles"):
            os.makedirs(os.path.join(ra, "thumbnails", sysdir, kind), exist_ok=True)
        entries = []
        for k, g in enumerate(games):
            label = f"{g} ({REGIONS[k % len(REGIONS)]})"
            rom = os.path.join(ra, "roms", g.replace(" ", "_") + ".zip"); open(rom, "w").close()
            box, snap, title = draw_art(pygame, font, g, root)
            for kind, img in (("Named_Boxarts", box), ("Named_Snaps", snap), ("Named_Titles", title)):
                pygame.image.save(img, os.path.join(ra, "thumbnails", sysdir, kind, label + ".png"))
            e = {"path": rom, "label": label, "core_path": core, "core_name": "Demo", "crc32": "00000000|crc", "db_name": pl + ".lpl"}
            entries.append(e); items[g] = e
            for reg in VERSIONS.get(g, []):
                vl = f"{g} ({reg})"; vrom = os.path.join(ra, "roms", vl.replace(" ", "_") + ".zip"); open(vrom, "w").close()
                for kind, img in (("Named_Boxarts", box), ("Named_Snaps", snap), ("Named_Titles", title)):
                    pygame.image.save(img, os.path.join(ra, "thumbnails", sysdir, kind, vl + ".png"))
                entries.append(dict(e, path=vrom, label=vl))
        json.dump({"version": "1.5", "default_core_path": core, "items": entries}, open(os.path.join(ra, "playlists", pl + ".lpl"), "w"))
    json.dump({"version": "1.5", "items": [items[g] for g in FAVORITES]}, open(os.path.join(ra, "content_favorites.lpl"), "w"))
    json.dump({"version": "1.5", "items": [items[g] for g in RECENT]}, open(os.path.join(ra, "content_history.lpl"), "w"))


def sealed_home():
    """A throwaway home folder that every folder Insert Coin uses points into (Linux and Windows), with a stand-in
    `retroarch` command on PATH so the demo library is read from its RetroArch-style playlists."""
    root = tempfile.mkdtemp(prefix="insert-coin-demo-")
    bindir = os.path.join(root, "bin"); os.makedirs(bindir)
    for name in ("retroarch", "retroarch.bat"):                  # only looked up, never run
        with open(os.path.join(bindir, name), "w") as f: f.write("exit 0\n")
        os.chmod(os.path.join(bindir, name), 0o755)
    os.environ.update(HOME=root, USERPROFILE=root, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
                      APPDATA=os.path.join(root, ".config"),                 # Windows: RetroArch = %APPDATA%/RetroArch
                      LOCALAPPDATA=os.path.join(root, ".local", "share"),
                      XDG_CONFIG_HOME=os.path.join(root, ".config"), XDG_DATA_HOME=os.path.join(root, ".local", "share"),
                      XDG_CACHE_HOME=os.path.join(root, ".cache"), XDG_STATE_HOME=os.path.join(root, ".local", "state"),
                      INSERT_COIN_CONFIG=os.path.join(root, ".config", "insert-coin"),
                      INSERT_COIN_REGISTRY="Software\\Insert Coin demo",
                      PATH=bindir + os.pathsep + os.environ.get("PATH", ""))
    for k in ("INSERT_COIN_SAVES", "INSERT_COIN_STATES", "INSERT_COIN_SYSTEM"): os.environ.pop(k, None)
    return root


def check_sealed(app, root):
    """Refuse to go on unless every folder is in the throwaway home and only demo systems are in the library."""
    import paths
    top = paths.slash(root).rstrip("/") + "/"
    outside = [n for n in ("HOME", "RA", "APPDIR", "CACHE", "LOGDIR", "CONFDIR", "SAVES", "STATES", "SYSTEM",
                           "THUMBNAILS", "LIBRARY") if not (getattr(paths, n, top) + "/").startswith(top)]
    real = [s["id"] for s in app.lib.systems if not s["special"] and s["id"] not in SYSTEMS]
    if outside or real or not app.lib.systems:
        sys.exit(f"Not sealed off from the real setup (folders outside: {outside}; other systems: {real}): nothing saved")


def main():
    root = sealed_home()
    import pygame
    pygame.init()
    build_home(pygame, root)
    m = runpy.run_path(APP, run_name="insert_coin_demo")
    for k, (pl, (name, maker, colour, _)) in enumerate(SYSTEMS.items()):   # friendly names + order for the demo systems
        m["FRIENDLY"][pl] = (name, maker, colour); m["ORDER"][pl] = k
    app = m["App"](shot=OUT); app.running = True
    check_sealed(app, root)
    real_strftime = time.strftime                          # a fixed clock, so re-renders don't differ
    time.strftime = lambda fmt, *a: real_strftime(fmt, *a) if a else "20:15"   # (dates of given times stay)
    if "--gif" in sys.argv: return make_gif(app, pygame, sys.argv[sys.argv.index("--gif") + 1])
    if "--social" in sys.argv: return make_social(app, pygame, sys.argv[sys.argv.index("--social") + 1])
    os.makedirs(OUT, exist_ok=True)

    def save(name):
        for _ in range(45): app.draw()                     # let the animations settle
        pygame.image.save(pygame.transform.smoothscale(app.screen, SIZE), os.path.join(OUT, name + ".png"))
        print("wrote", os.path.join("docs", "screenshots", name + ".png"))

    def go_system(pl):
        app.si = next(i for i, s in enumerate(app.lib.systems) if s["id"] == pl); app.spos = float(app.si)

    app.style = "xbox"
    go_system("Pixel Forge - Arcade Cabinet"); save("home")
    go_system("Pixel Forge - 16-Bit Console"); app.screen_mode = "games"
    app.gi[app.sys["id"]] = next(k for k, g in enumerate(app.games()) if g.title == "Ember Quest")
    app.gpos = float(app.cur_gi()); save("games")
    app.open_versions(); app.vsel = 1; save("versions"); app.screen_mode = "games"
    go_system("favorites"); app.screen_mode = "games"; app.gpos = 0.0; save("favorites")
    app.screen_mode = "systems"; app.open_search(); app.kpos = (3, 6)
    for ch in "comet": app.type_key(ch)
    save("search"); app.screen_mode = "systems"
    app.screen_mode = "systems"; go_system("Pixel Forge - 32-Bit Disc System"); app.screen_mode = "quit"; app.quit_sel = 1; save("menu")
    # the built-in player's pause menu, over a demo game's picture
    eng = runpy.run_path(os.path.join(HERE, "..", "engine.py"), run_name="engine_demo")
    p = eng["Player"].__new__(eng["Player"]); p.screen = app.screen; p.menu_sel = 0; p.name = "MAME (demo)"; p.core_path = ""
    fp = pygame.font.match_font("ubuntu,notosans,dejavusans", bold=True); fc = {}
    p.font = lambda n: fc.setdefault(n, pygame.font.Font(fp, n))
    _, snap, _ = draw_art(pygame, lambda n: pygame.font.Font(fp, n), "Star Pilot X", root)
    W, H = app.screen.get_size(); app.screen.fill((0, 0, 0))
    g = pygame.transform.scale(snap, (H * 4 // 3, H)); app.screen.blit(g, ((W - g.get_width()) // 2, 0))
    p.mode = "pause"; p.draw_menu()
    pygame.image.save(pygame.transform.smoothscale(app.screen, SIZE), os.path.join(OUT, "game_menu.png"))
    print("wrote", os.path.join("docs", "screenshots", "game_menu.png"))
    # ... and its Controls screen, with made-up button names and one button moved
    E = eng
    p.descs = {E["B_"]: "Fire", E["A_"]: "Jump", E["Y_"]: "Bomb", E["X_"]: "Shield", E["L_"]: "Turn left",
               E["R_"]: "Turn right", E["SELECT"]: "Coin", E["START"]: "Start"}
    p.remap = {E["B_"]: E["R_"], E["R_"]: E["B_"]}; p.title = "Star Pilot X"; p.game_name = "Star Pilot X"
    p.style = "xbox"; p.mode = "controls"; p.ctl_sel = 0
    app.screen.fill((0, 0, 0)); app.screen.blit(g, ((W - g.get_width()) // 2, 0)); p.draw_menu()
    pygame.image.save(pygame.transform.smoothscale(app.screen, SIZE), os.path.join(OUT, "game_controls.png"))
    print("wrote", os.path.join("docs", "screenshots", "game_controls.png"))
    # ... and its Save state screen: three used slots (made-up moments, fixed dates) and an empty one
    _, snap2, title2 = draw_art(pygame, lambda n: pygame.font.Font(fp, n), "Star Pilot X", root)
    p.name = "Demo"; p.slot_pics = {}; p.slot_sel = 1; p.slot_action = "save"; p.mode = "slots"
    for slot, img, when in ((1, title2, (2026, 3, 14, 18, 5)), (2, snap2, (2026, 3, 15, 20, 41)),
                            (3, pygame.transform.flip(snap2, True, False), (2026, 3, 16, 9, 12))):
        sp = p.state_path(slot); os.makedirs(os.path.dirname(sp), exist_ok=True)
        open(sp, "wb").close(); pygame.image.save(pygame.transform.scale(img, (480, 360)), sp[:-6] + ".png")
        t = time.mktime(when + (0, 0, 0, -1)); os.utime(sp, (t, t))
    app.screen.fill((0, 0, 0)); app.screen.blit(g, ((W - g.get_width()) // 2, 0)); p.draw_menu()
    pygame.image.save(pygame.transform.smoothscale(app.screen, SIZE), os.path.join(OUT, "game_states.png"))
    print("wrote", os.path.join("docs", "screenshots", "game_states.png"))
    app.raw[1] = None
    app.start_setup(1, name="USB Gamepad", guid="demo", baseline={})
    app.setup["step"] = 4; save("controller_setup")
    # first-run setup: the folders found, then the steps (fictional folders)
    from paths import HOME as DEMO_HOME
    app.setup = None; app.start_firstrun()
    app.fr.update(page="folders", found=[(f"{DEMO_HOME}/Games", 4210, True), ("/media/player/USB Drive/Retro", 1388, True),
                                         (f"{DEMO_HOME}/Downloads", 12, False)], pick={0, 1}, sel=1)
    save("setup_folders")
    app.fr.update(page="working", line="1,240 of 4,210", steps=[
        ["databases", "Game databases", "done", "151 downloaded"], ["cores", "Emulator cores", "done", "16 ready"],
        ["bios", "BIOS files", "done", "2 files (2 found with your games)"],
        ["scan", "Finding your games", "done", "5,598 games in 9 systems"],
        ["add", "Adding the games the databases recognise", "running", ""], ["art", "Box art", "waiting", ""]])
    save("setup_working")
    # the button-hint bar in each controller style
    app.setup = None; go_system("Pixel Forge - 16-Bit Console"); app.screen_mode = "games"
    W, H = app.screen.get_size(); strips = []
    for st in ("xbox", "playstation", "nintendo", "keyboard"):
        app.style = st
        for _ in range(3): app.draw()
        strips.append(app.screen.subsurface((0, H - 100, W, 100)).copy())
    sheet = pygame.Surface((W, 100 * len(strips)))
    for k, s in enumerate(strips): sheet.blit(s, (0, 100 * k))
    pygame.image.save(pygame.transform.smoothscale(sheet, (SIZE[0], int(SIZE[0] * sheet.get_height() / W))),
                      os.path.join(OUT, "button_hints.png"))
    print("wrote", os.path.join("docs", "screenshots", "button_hints.png"))


def make_gif(app, pygame, folder):
    """The frames of docs/demo.gif (960 x 540, 15 per second): home, a few systems, into the games, through them,
    the versions list, back, and a search. Encode them with ffmpeg (two passes for a good 256-colour palette):
        ffmpeg -framerate 15 -i DIR/%04d.png -vf "palettegen=stats_mode=diff" pal.png
        ffmpeg -framerate 15 -i DIR/%04d.png -i pal.png -lavfi "paletteuse=dither=bayer:bayer_scale=4" -loop 0 docs/demo.gif"""
    os.makedirs(folder, exist_ok=True)
    n = [0]
    def frames(seconds):                               # the app draws 60 times a second; every 4th is kept
        for _ in range(round(seconds * 15)):
            for _ in range(4): app.draw()
            pygame.image.save(pygame.transform.smoothscale(app.screen, (960, 540)), os.path.join(folder, f"{n[0]:04d}.png"))
            n[0] += 1
    def press(*acts, wait=0.45):
        for a in acts: app.press(a); frames(wait)
    app.style = "xbox"
    app.si = next(i for i, s in enumerate(app.lib.systems) if s["id"] == "Pixel Forge - Arcade Cabinet")
    app.spos = float(app.si); frames(1.2)
    press("right", "right", "right", wait=0.5); press("left", "left", wait=0.5); frames(0.4)   # back to 16-Bit Console
    press("a", wait=0.9)
    press("right", "right", "right", "right", wait=0.4); frames(0.6)
    press("x", wait=1.4); press("b", wait=0.5); press("b", wait=0.6)
    app.open_search(); frames(0.5)
    for ch in "comet": app.type_key(ch); frames(0.2)
    frames(1.6)
    print("wrote", n[0], "frames into", folder)


def make_social(app, pygame, path):
    """The repository's social preview (1280 x 640): logo, name and tagline beside the demo game screen.
    Uploaded by hand: GitHub > Settings > General > Social preview."""
    W, H = 1280, 640
    app.style = "xbox"
    app.si = next(i for i, s in enumerate(app.lib.systems) if s["id"] == "Pixel Forge - 16-Bit Console")
    app.spos = float(app.si); app.screen_mode = "games"
    app.gi[app.sys["id"]] = next(k for k, g in enumerate(app.games()) if g.title == "Ember Quest")
    app.gpos = float(app.cur_gi())
    for _ in range(45): app.draw()
    card = pygame.Surface((W, H))
    for y in range(H):                                          # deep blue to near black
        t = y / H; card.fill((int(28 - 18 * t), int(24 - 14 * t), int(64 - 40 * t)), (0, y, W, 1))
    shot = pygame.transform.smoothscale(app.screen, (720, 405))
    frame = pygame.Rect(0, 0, 732, 417); frame.midright = (W - 40, H // 2)
    pygame.draw.rect(card, (232, 182, 60), frame, border_radius=14)
    card.blit(shot, shot.get_rect(center=frame.center))
    logo = pygame.image.load(os.path.join(HERE, "..", "packaging", "insert-coin.png")).convert_alpha()
    logo = pygame.transform.smoothscale(logo, (150, 150)); card.blit(logo, (60, 92))
    fp = pygame.font.match_font("ubuntu,notosans,dejavusans", bold=True)
    fr = pygame.font.match_font("ubuntu,notosans,dejavusans")
    def text(s, size, y, colour, bold=True):
        img = pygame.font.Font(fp if bold else fr, size).render(s, True, colour); card.blit(img, (60, y))
    text("Insert Coin", 64, 262, (255, 255, 255))
    for k, line in enumerate(("A console-style game player", "made for the controller")):
        text(line, 30, 350 + 40 * k, (215, 220, 235), bold=False)
    text("Linux  ·  Windows  ·  open source", 24, 470, (232, 182, 60))
    pygame.image.save(card, path)
    print("wrote", path)


if __name__ == "__main__":
    main()
