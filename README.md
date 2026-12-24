<div align="center">

<img src="packaging/insert-coin.png" width="128" alt="Insert Coin's logo: a gold coin with a play sign">

<h1>Insert Coin</h1>

<p><b>A console-style game player for Linux and Windows, made for the controller.</b><br>
Point it at your game folders: it sets itself up, then plays your games.</p>

<p>
<a href="https://github.com/Madmartigan1/insert-coin/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/Madmartigan1/insert-coin?label=release&color=e8b63c"></a>
<img alt="Platforms: Linux and Windows" src="https://img.shields.io/badge/platforms-Linux%20%7C%20Windows-1f6feb">
<a href="https://github.com/Madmartigan1/insert-coin/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/Madmartigan1/insert-coin/tests.yml?branch=main&label=tests"></a>
<a href="https://github.com/Madmartigan1/insert-coin/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/Madmartigan1/insert-coin/total?color=8957e5"></a>
<a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/github/license/Madmartigan1/insert-coin?color=2ea043"></a>
<img alt="Status: stable" src="https://img.shields.io/badge/status-stable-2ea043">
</p>

<p>
<a href="https://github.com/Madmartigan1/insert-coin/releases/latest/download/Insert-Coin-Setup.exe"><img alt="Download for Windows" src="https://img.shields.io/badge/Download_for-Windows-0078D4?style=for-the-badge&logo=data:image/svg%2bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0id2hpdGUiPjxwYXRoIGQ9Ik0xIDMuNWw5LTEuMlYxMUgxek0xMSAyLjJMMjMgLjVWMTFIMTF6TTEgMTJoOXY4LjdsLTktMS4yek0xMSAxMmgxMnYxMS41bC0xMi0xLjd6Ii8+PC9zdmc+"></a>
<a href="https://github.com/Madmartigan1/insert-coin/releases/latest/download/Insert-Coin-x86_64.AppImage"><img alt="Download for Linux" src="https://img.shields.io/badge/Download_for-Linux-FCC624?style=for-the-badge&logo=linux&logoColor=black"></a>
<a href="#run-from-source"><img alt="Source code" src="https://img.shields.io/badge/Source-code-24292F?style=for-the-badge&logo=github&logoColor=white"></a>
</p>

<img src="docs/demo.gif" width="800" alt="Insert Coin in motion: scrolling through the systems, opening one, browsing its box art, the Versions list, and a search, all from a made-up demo library">

</div>

Pick a system, scroll through the box art, press **A** to play. No keyboard, no settings menus: just your
games, the way a console shows them.

> **Status: 1.2.4**, now for Windows too. Tested on Linux Mint 22.3, Zorin OS 18 and Windows 11 with
> Xbox-style and PlayStation controllers.
> Found a rough edge? Please [report it](CONTRIBUTING.md).

## Contents

- [Features](#features)
- [What it plays](#what-it-plays)
- [Get started](#get-started)
- [Playing](#playing)
- [Controllers](#controllers)
- [Commands](#commands)
- [Troubleshooting](#troubleshooting)
- [Updating and uninstalling](#updating-and-uninstalling)
- [More](#more)
- [Credits](#credits) · [Legal](#legal) · [License](#license)

---

<a id="features"></a>

## ✨ Features

- 🎮 **Made for the couch:** everything works from the controller, from the first setup to the last save.
- 🧭 **Sets itself up:** finds your game folders, downloads the emulators and box art, and tests what it can't recognise.
- 🕹️ **Plays the classics:** NES to PlayStation and N64, plus thousands of arcade games.
- 💾 **Never lose your place:** battery saves, 4 save-state slots per game, and *Continue where you left off*.
- 👥 **Two players:** connect a second controller and play; Bluetooth pairing right from the pad on Linux.
- 🔓 **Open source and private:** MIT licensed, no account, no tracking; your games stay on your computer.

---

<a id="what-it-plays"></a>

## 🕹️ What it plays

| | |
|---|---|
| **Nintendo** | NES / Famicom, Super Nintendo, Nintendo 64, Game Boy, Game Boy Color, Game Boy Advance |
| **Sega** | Mega Drive / Genesis, 32X |
| **Sony** | PlayStation (`.pbp`, or your own disc rips: `.cue` + `.bin`, `.chd`, `.m3u`) |
| **Others** | PC Engine / TurboGrafx-16, Neo Geo Pocket / Color, Atari 2600 |
| **Arcade** | Neo Geo, Capcom CPS1 / CPS2 / CPS3, and thousands of classic arcade games |
| **MUGEN** | Fan-made fighting games, each with its own program (Windows) |

Insert Coin includes **no games, BIOS files or box art**: you bring your own games. It runs on 64-bit
(x86_64) Linux and on Windows 10 and 11 (64-bit). The emulation is done by libretro *cores*, open-source emulators that the setup downloads
for you and Insert Coin runs itself.

---

<a id="get-started"></a>

## 🚀 Get started

**On Linux:**

1. Download `Insert-Coin-<version>-x86_64.AppImage` from the
   [releases page](https://github.com/Madmartigan1/insert-coin/releases).
2. Make it executable: *Properties → Allow executing file as program*, or `chmod +x Insert-Coin-*.AppImage`.
3. Double-click it (or run `./Insert-Coin-*.AppImage`). Prefer the terminal? `./Insert-Coin-*.AppImage --setup`
   runs the whole setup there.

It adds **Insert Coin** to your applications menu and an `insert-coin` command for the terminal.

**On Windows:**

1. Download `Insert-Coin-<version>-Setup.exe` from the
   [releases page](https://github.com/Madmartigan1/insert-coin/releases).
2. Run it. The installer isn't signed, so Windows may say *Windows protected your PC*: choose **More info →
   Run anyway**. It installs for you only, with no administrator rights needed.
3. Start **Insert Coin** from the Start menu. Prefer the terminal? Open a new one: `insert-coin --setup` runs
   the whole setup there.

On a computer with two graphics chips, Insert Coin asks Windows once to run it on the stronger one; change it
any time in *Settings → System → Display → Graphics*, and your choice there stays.

Keep your games on the computer's own disk, outside OneDrive (for example `C:\Games`): Insert Coin doesn't
look in OneDrive, whose files may not even be on the computer.

With no games yet, the **setup** opens, all on the controller:

| | |
|---|---|
| ![Setup: the folders with game files, two of three ticked, and Continue](docs/screenshots/setup_folders.png) | ![Setup: databases, cores, BIOS and the scan done, adding the recognised games](docs/screenshots/setup_working.png) |

1. **Where are your games?** It looks through your home folder and plugged-in drives and ticks the folders
   that hold games. **Choose another folder…** opens a folder browser if yours isn't listed.
2. **Getting ready:** it downloads the game databases and emulator cores, picks up BIOS files lying among your
   games, and adds every game it recognises. You can play within minutes.
3. **Box art:** it says how much there is for your games and asks before downloading.
4. **Ready.** Games it doesn't recognise (and arcade games) are test-started in the background while you play,
   and the ones that work appear as it goes. For a big collection that takes an hour or more (several on a
   small laptop). Closing Insert Coin or restarting the computer doesn't lose its place.
5. It asks once whether to **start Insert Coin when you log in**, like switching on a console.

Added more games later? **B** on the home screen → **Find games**. Prefer the terminal? `insert-coin --setup`
does the same there.

<a id="run-from-source"></a>

### Run from source

Insert Coin is plain Python: you can run it straight from the source code, with Python 3.12 or newer and
[pygame-ce](https://pyga.me/).

**1. Get the code** with git:

```bash
git clone https://github.com/Madmartigan1/insert-coin.git
```

or without git: download the [latest version as a .zip](https://github.com/Madmartigan1/insert-coin/archive/refs/heads/main.zip)
and unpack it (its folder is called `insert-coin-main`: use that name in the `cd` below).

**2. Run it.**

**On Linux** (Debian, Ubuntu and Mint need `sudo apt install python3-venv` first, and `p7zip-full` for
`.7z` games):

```bash
cd insert-coin
python3 -m venv .venv
.venv/bin/pip install pygame-ce
.venv/bin/python insert_coin.py
```

**On Windows** (Python from [python.org](https://www.python.org/downloads/windows/), and
[7-Zip](https://www.7-zip.org/) for `.7z` games), in PowerShell:

```powershell
cd insert-coin
py -m venv .venv
.venv\Scripts\pip install pygame-ce
.venv\Scripts\python insert_coin.py
```

Every command in this README works the same way: `.venv/bin/python insert_coin.py --setup`, and so on. The
[full guide](docs/GUIDE.md#from-the-source-code) adds a launcher command and a menu entry on Linux, and
[CONTRIBUTING](CONTRIBUTING.md) has the tests and the builds.

---

<a id="playing"></a>

## 🎮 Playing

| | |
|---|---|
| ![Home screen: a carousel of systems, each with a fan of its box art](docs/screenshots/home.png) | ![A system's games: a box-art carousel over a blurred in-game snapshot, with the title screen in a side panel](docs/screenshots/games.png) |
| **Home**: every system, plus Search, Favorites and Recently Played | **Games**: box art, title screen and snapshot |
| ![Search: an on-screen keyboard, with the matching games listed as you type](docs/screenshots/search.png) | ![The Versions list: one game in five versions, the best one first](docs/screenshots/versions.png) |
| **Search**: by name, year, decade or company | **Versions**: regions, revisions and translations under one game |
| ![The built-in player's pause menu: Resume, Save state, Load state, Picture, Controls, Quit game](docs/screenshots/game_menu.png) | ![Save state slots: four slots, three used, each with a picture and the date](docs/screenshots/game_states.png) |
| **Game menu**: Select + Start during a game | **Save states**: 4 slots per game, with a picture and the date |

| Controller (Xbox names) | Keyboard | Action |
|---|---|---|
| D-pad / left stick | Arrow keys | Move (up/down in a list skips 10 games) |
| **A** or Start | Enter | Open a system · play a game |
| **B** | Esc | Back · on the home screen: the menu |
| **Y** | F | Add to / remove from Favorites |
| **X** | V | Choose a version (region, revision, translation) |
| **LB / RB** | Page Up / Down | Jump to the previous / next letter |
| **R3** (click the right stick) | / | Search |
| **Select + Start** in a game | Esc | The game menu |

The hints on screen show your own controller's buttons: ✕ ○ △ □ on PlayStation, A B X Y on Xbox and Switch.

**In a game**, **Select + Start** opens the game menu:
- **Save state / Load state**: 4 slots per game, each with a picture and the date.
- **Continue**: quitting a game keeps your place, and the next start asks *Continue where you left off?*
- **Picture**: sharp, smoothed or scanlines, for each system.
- **Controls** (arcade games): choose which button does what, for that game.
- **Disc** (games on several discs): when the game asks for the next disc, pick it with ‹ › and press A.
- **Quit game** goes back to the menus. Battery saves are kept automatically, as on the real console.

**Search** (the Search tile, or **R3**): type part of a name ("ninja", "nin gai"), a year ("1991"), a decade
("1990s") or a company ("capcom"), or mix them ("capcom 1991"). Results appear as you type.

**The menu** (**B** on the home screen): **Sound** on/off, **Games: One per game / Show all** (copies and
versions grouped, or every file listed), **Find games**, **Download box art**, **Controllers**, and **Exit**.
(If RetroArch is installed too, two more rows, **Player** and **Library**, choose between it and Insert Coin:
see the [full guide](docs/GUIDE.md#built-in-player).)

---

<a id="controllers"></a>

## 🎛️ Controllers

Xbox, PlayStation, Switch and most other pads are recognised as soon as they're plugged in or switched on,
wired or Bluetooth. Two players? Just connect two controllers.

**B → Controllers** shows every controller: its player number, wired or wireless, battery and player light.
Press a button on a pad to find its row. From there:

- **Change player numbers:** select a pad and press left/right. Pads keep their numbers however they
  reconnect, and a single pad is always Player 1.
- **Pair a controller** over Bluetooth, on the pad:
  - *A PS3 controller:* with that page open, plug it in with its USB cable (already plugged in? unplug it and
    plug it back in), then unplug it and press PS. A PS3 controller belongs to the last computer it was
    plugged into, so after using it on another computer, pair it here again the same way.
  - *Another wireless controller* (PS4, PS5, Xbox, Switch Pro, 8BitDo…): put it in pairing mode (PS4: hold
    Share + PS; PS5: Create + PS; Xbox: the pair button on top) and pick it from the list.
  - Many PS3-style controllers need a one-time change before Linux lets them in. If yours is approved but
    never connects, type `insert-coin --allow-ps3-controllers` in a terminal (it explains and asks first),
    then restart the computer.
- **Set up a controller:** for a pad that isn't recognised, press the button you want for each action. It's
  remembered for next time.

If a controller drops out during a game (switched off, flat battery), the game pauses until it's back. The
other players keep their places.

Like a console, Insert Coin switches a wireless controller off after 10 minutes without use, to save its
battery. Press its home button (PS, Xbox…) to wake it. A game being played never loses a controller this way;
a paused one does. Change the time with `insert-coin --controller-timeout MINUTES` (or `off`).

---

<a id="commands"></a>

## ⌨️ Commands

Everything works from the controller, but the `insert-coin` command has a few handy extras:

| Command | What it does |
|---|---|
| `insert-coin --setup` | The setup, in the terminal |
| `insert-coin --art` | Download the box art your games are missing (says how much first) |
| `insert-coin --autostart on` / `off` | Start Insert Coin when you log in, or not |
| `insert-coin --allow-ps3-controllers` | Let PS3-style Bluetooth controllers connect (asks first; then restart the computer) |
| `insert-coin --controller-timeout 20` | Switch unused wireless controllers off after 20 minutes instead of 10 (`off`: never) |
| `insert-coin --windowed` | Run in a window instead of full screen |
| `insert-coin --backup` | Save your saves, save states, settings, library and BIOS files in one `.zip` file in your home folder (or `--backup FOLDER`) |
| `insert-coin --restore FILE` | Put a backup back, here or on another computer (asks before replacing anything newer) |
| `insert-coin --log` | Show the end of the log and the last game's errors, for a bug report |
| `insert-coin --options` | For experienced players: the emulators' own settings (see below) |
| `insert-coin --version` | Which version this is |
| `insert-coin --help` | Every option, including the advanced ones in the [full guide](docs/GUIDE.md#usage) |

**Emulator settings (for experienced players).** Each emulator has its own settings: region, palette,
the N64's resolution and renderer, and many more. They are left out of the menus on purpose, and games
play fine without them. To change them, use the terminal:

```
insert-coin --options                                   # the emulators, and what you changed
insert-coin --options mesen                             # every setting of one emulator, with its choices
insert-coin --options mesen mesen_region=PAL            # change it for every game of that emulator
insert-coin --options mesen mesen_region=NTSC --game "Star Pilot (USA)"    # or for one game only
insert-coin --options mesen mesen_region=               # back to the default
```

A change takes effect the next time a game starts. The arcade emulators (FBNeo, MAME) list their
settings only after you have played one of their games once. More in the
[full guide](docs/GUIDE.md#emulator-settings---options).

---

<a id="troubleshooting"></a>

## 🛠️ Troubleshooting

| Problem | What to try |
|---|---|
| **"The game stopped with an error"** | The game crashed. `insert-coin --log` shows what the emulator reported. If the same game keeps doing it, please [report it](CONTRIBUTING.md). |
| **A game is missing after the setup** | The ones that didn't start are listed, with the reason, in `~/.local/share/insert-coin/scan-not-added.json`. Damaged files, incomplete arcade sets and sets made for another emulator version can't start; complete, up-to-date copies would. |
| **A game needs a BIOS** (Neo Geo, Famicom Disk System, some Super Nintendo games) | Put the BIOS files among your games and run **Find games**, or see `insert-coin --bios`. |
| **No box art for a game** | **B → Download box art**. Hacks, prototypes and translations often have none and get a name card. |
| **A PS3 controller won't pair** | See [Controllers](#controllers): open the pairing page first, then plug the controller in. |
| **A controller does nothing** | Press a button on it: a controller that isn't recognised opens the set-up screen. The keyboard always works. |
| **Fewer games than files** | Copies and versions are grouped: press **X** on a game, or **B → Games: Show all**. |

More answers in the [full guide](docs/GUIDE.md#troubleshooting).

---

<a id="updating-and-uninstalling"></a>

## 🔄 Updating and uninstalling

**To update**, download the new AppImage, delete the old one and start the new one once. On Windows, run the
new installer. Your library, box art, saves and settings stay.

**To remove Insert Coin on Linux** completely, close it, then:

```bash
rm -f ~/.local/share/applications/insert-coin.desktop ~/.config/autostart/insert-coin.desktop
rm -f ~/.local/bin/insert-coin ~/.local/share/icons/hicolor/256x256/apps/insert-coin.png
rm -rf ~/.local/share/insert-coin ~/.config/insert-coin ~/.local/state/insert-coin ~/.cache/insert-coin ~/.cache/retroarch-thumb-sync
```

and delete the AppImage. This deletes your saves and save states too: run `insert-coin --backup` first to keep
them. Your games are never touched.

**On Windows**, uninstall it in *Settings → Apps → Installed apps*. That removes the program but keeps your
saves, settings, library and box art, so installing it again carries on where you left off. To remove those
too, delete the `Insert Coin` folders in `%LOCALAPPDATA%` and `%APPDATA%` (run `insert-coin --backup` first to
keep your saves).

**To move to another computer**, run `insert-coin --backup`, set Insert Coin up on the new one, then
`insert-coin --restore` the file there. Box art, emulators and game databases aren't in the backup: the setup
gets them again.

---

<a id="more"></a>

## 📚 More

- **[The full guide](docs/GUIDE.md)**: every option and file, the built-in player in detail, browser and Flash
  games, using Insert Coin together with RetroArch, and running it from the source code.
- **[What's new](CHANGELOG.md)** in each version.
- **[Contributing](CONTRIBUTING.md)**: reporting problems, the tests, building the AppImage and the Windows
  installer.
- **Earlier versions:** each release has the README of its time, for example
  [1.0.3](https://github.com/Madmartigan1/insert-coin/blob/v1.0.3/README.md) or
  [0.8.2](https://github.com/Madmartigan1/insert-coin/blob/v0.8.2/README.md)
  (all of them on the [releases page](https://github.com/Madmartigan1/insert-coin/releases)).

---

<a id="credits"></a>

## 🙏 Credits

Insert Coin stands on the work of many other people. Thank you to all of them.

**Emulator cores.** Insert Coin doesn't include any cores. The setup downloads them from the libretro
buildbot (or copies RetroArch's, if you have it), and each keeps its own license:

| Core | Systems | Authors | License |
|---|---|---|---|
| Mesen | NES / Famicom | M. Bibaud (Sour) | GPLv3 |
| Mesen-S | SNES / Super Famicom | M. Bibaud (Sour) | GPLv3 |
| Snes9x | SNES games with DSP / ST01x chips | Snes9x Team | Non-commercial |
| VBA-M | Game Boy, Game Boy Color, Game Boy Advance | Forgotten, VBA-M Team | GPLv2 |
| BlastEm | Mega Drive / Genesis | Mike Pavone | GPLv3 |
| PicoDrive | 32X, Mega Drive (interleaved files) | notaz, fdave, irixxxx | MAME |
| Beetle SuperGrafx | PC Engine | Mednafen Team | GPLv2 |
| Beetle NeoPop | Neo Geo Pocket | neopop_uk, Mednafen Team | GPLv2 |
| PCSX ReARMed | PlayStation | PCSX Team, notaz, Exophase | GPLv2 |
| Stella | Atari 2600 | Stephen Anthony, Bradford Mott, Eckhard Stolberg, Brian Watson | GPLv2 |
| FinalBurn Neo | Arcade, Neo Geo | Team FBNeo | Non-commercial |
| MAME 2003 / MAME 2003-Plus | Arcade | MAMEdev, MAME 2003-Plus Team | MAME (non-commercial) |
| FB Alpha 2012 CPS-3 | Arcade (CPS-3) | Team FB Alpha | Non-commercial |
| Mupen64Plus-Next | Nintendo 64 (with GLideN64 graphics) | m4xw, Hacktarux, gonetz, GLideN64 contributors, Mupen64Plus Team | GPLv2 |

**Icon.** The gold coin was first drawn in code (`packaging/make_icon.py`); Google's
[Gemini](https://gemini.google.com) made the detailed version, used at the bigger sizes, from that code.

**MUGEN games** run on engines that come with each game, never with Insert Coin:
[M.U.G.E.N](https://en.wikipedia.org/wiki/Mugen_(game_engine)) by Elecbyte (freeware) and
[Ikemen GO](https://github.com/ikemen-engine/Ikemen-GO) by Suehiro, K4thos and contributors (MIT).

**Interfaces and libraries:**
- [libretro API](https://github.com/libretro/libretro-common) (MIT, © The RetroArch team). The built-in
  player's structures and numbers follow `libretro.h`; no code is copied.
- [RetroArch](https://www.retroarch.com) (GPLv3, © The RetroArch team). When it's installed, Insert Coin can
  read its playlists, favorites, history, core options, button remap files (their format and numbers, see
  `insertcoin/raremap.py`) and game databases, and launch games in it. No RetroArch code is included.
- [pygame-ce](https://github.com/pygame-community/pygame-ce) (LGPL 2.1) and [SDL](https://www.libsdl.org)
  (zlib license): window, picture, sound and controllers.
- [BlueZ](https://www.bluez.org) (GPLv2, © the BlueZ project), Linux's Bluetooth system. **Pair a
  controller** talks to its `bluetoothctl` tool (run as a separate program, nothing included), and relies on
  its sixaxis plugin for PS3 controllers. The Controllers screen reads what the Linux kernel's input, HID
  and battery drivers publish under `/sys` (see `insertcoin/padinfo.py`).
- [Khronos EGL and OpenGL](https://registry.khronos.org) function names and values, used to give N64 games a
  window-less OpenGL context through your system's graphics driver (on Linux usually
  [Mesa](https://mesa3d.org), whose `EGL_MESA_platform_surfaceless` extension makes this possible). On Windows
  the context comes from Microsoft's [WGL](https://learn.microsoft.com/windows/win32/opengl/wgl-and-windows-reference)
  on a window that is never shown, with the Khronos `WGL_ARB_create_context` extension. Microsoft's
  [DXGI](https://learn.microsoft.com/windows/win32/direct3ddxgi/dx-graphics-dxgi) lists the graphics chips, and
  Windows' own per-program graphics setting (`UserGpuPreferences`) picks the one Insert Coin runs on.
- [Ruffle](https://ruffle.rs) (MIT / Apache 2.0): plays Flash games.
- [7-Zip](https://www.7-zip.org) (© Igor Pavlov; LGPL 2.1 with the unRAR restriction) / p7zip: reads `.7z` archives.
  The AppImage carries 7-Zip's own Linux program, `7zz`, and the Windows installer its stand-alone `7za.exe`,
  each with its license.
- [python-build-standalone](https://github.com/astral-sh/python-build-standalone) (© Gregory Szorc and Astral;
  MPL 2.0 for the build scripts, Python under the PSF license and each bundled library under its own): the
  Python of the AppImage and of the Windows version. The licenses are inside the AppImage under
  `usr/share/licenses` and `usr/python`, and in the `licenses` folder where Windows installs Insert Coin.
- [Inno Setup](https://jrsoftware.org/isinfo.php) (© Jordan Russell and Martijn Laan; Inno Setup License):
  makes the Windows installer.
- [appimagetool](https://github.com/AppImage/appimagetool) and its type 2 runtime (MIT, © the AppImage project):
  packs and starts the AppImage.

**Data and file formats:**
- The [libretro database](https://github.com/libretro/libretro-database) by the libretro team and its
  contributors (`.rdb` files from the libretro buildbot, or RetroArch's): checksums, years and publishers for
  recognising games and showing their details.
- The [libretro thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails) project: box art,
  title screens and snapshots (from thumbnails.libretro.com, or from the project's repositories on GitHub
  when that server doesn't answer).
- Game file headers (iNES, the SNES cartridge and copier headers, the Super Magic Drive interleave) are read as
  described in public community documentation such as the [NESdev](https://www.nesdev.org/wiki/) and
  [SNESdev](https://snes.nesdev.org/wiki/) wikis.
- PlayStation disc rips are read by their cue sheets (the CDRWIN format), the CD sector layout (ECMA-130), the
  ISO 9660 file system (ECMA-119) and the disc's `SYSTEM.CNF`, as documented publicly (for example the
  [psx-spx](https://psx-spx.consoledev.net) pages). Disc lists (`.m3u`) follow the libretro convention.

---

<a id="legal"></a>

## ⚖️ Legal

Insert Coin is an independent project and is not affiliated with or endorsed by RetroArch, libretro, or any
game or console maker. All product names and trademarks belong to their owners.

Insert Coin does not include, download or distribute games, BIOS files or copyrighted artwork. Only use games
you are legally entitled to. Box art comes from the libretro thumbnails project and remains subject to its
owners' rights.

---

<a id="license"></a>

## 📄 License

[MIT](LICENSE) © 2026 Aleksandar Kamber

Insert Coin uses [pygame-ce](https://github.com/pygame-community/pygame-ce), which is licensed under the LGPL
2.1, as an installed library. The built-in player talks to emulator cores through the MIT-licensed
[libretro API](https://github.com/libretro/libretro-common); it does not include any cores. The cores you
install keep their own licenses.
