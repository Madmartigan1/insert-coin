# Changelog

All notable changes to Insert Coin. Versions follow [semantic versioning](https://semver.org/);
minor versions add features and patch versions fix bugs (before 1.0, minor versions could also change how
things work).
Each version is also a [GitHub Release](https://github.com/Madmartigan1/insert-coin/releases).

## [Unreleased]

### Added
- **MUGEN games** have their own playlist (Windows): put each game's folder in a `MUGEN` folder in your
  Documents and it shows up by itself, with favorites, Recently Played and search. Select + Start comes back.
  With an Xbox-type controller, Player 1's D-pad and six arcade buttons are set for you.

### Fixed
- Recently Played was not up to date right after a browser game on Windows.

## [1.2.4] — 2026-12-23

### Fixed
- Flash games ignored the keyboard, so a game played without a controller could get stuck at a screen
  like "Press space bar to continue". The game now gets the keyboard as soon as it has loaded.
- A browser game stayed on the screen when Insert Coin was ended in Task Manager (or killed). The browser
  that Insert Coin opened for it now closes too; your own browser windows are never touched.
- Insert Coin crashed when a game was started while one left over from before was still open (Windows).
- Leaving a browser game with Select + Start took about 5 seconds on Windows; now it's almost at once.

### Added
- **Esc** closes a Flash game and comes back to Insert Coin (Alt + F4 still works in every browser game).

### Changed
- A more detailed gold coin as Insert Coin's icon at the bigger sizes (desktop, menus); small sizes and the
  taskbar keep the plainer coin, which is easier to read there.

## [1.2.3] — 2026-12-22

### Fixed
- The `--windowed` window can be resized now (drag its edges or maximise it); the picture keeps its
  shape. It never could be, though the guide said so.
- The window has Insert Coin's own icon in the taskbar, in the menus and in games (it was pygame's on
  Windows and a plain gear on some Linux desktops).

## [1.2.2] — 2026-12-20

### Fixed
- `--windowed` now always opens at three quarters of the screen. On a 4K screen the window used to fill
  the whole screen (pygame doubles the picture there), and on other big screens it could come out bigger or
  smaller than that.

### Changed
- A new look for the README: download buttons, badges, a short demo, and how to run Insert Coin from
  the source code on Linux and Windows.

## [1.2.1] — 2026-12-20

### Fixed
- `insert-coin --backup` and `--restore` said "1 files" and "1 were already the same" when a count was one.

### Changed
- Each release also has `Insert-Coin-Setup.exe` and `Insert-Coin-x86_64.AppImage`, the same files without the
  version in their names, so a download link to the latest one never changes.

## [1.2.0] — 2026-12-19 · "New Challenger"

Insert Coin 1.2 runs on Windows too: the same console-style player, installed with one file.

What 1.2 brings, from 1.1.9 (the details are in the release candidates below):
- **Insert Coin for Windows** (10 and 11, 64-bit): `Insert-Coin-1.2.0-Setup.exe` installs it for your user only,
  no administrator needed. Everything works as on Linux: the setup on the controller, the built-in player for
  every system including N64, save states and the Continue point, arcade button layouts, browser and Flash games,
  backups and start on login. Controllers are paired in Windows' own Bluetooth settings. On a laptop with two
  graphics chips, Insert Coin asks Windows for the stronger one.
- **Games and the menu take the controller straight away** on Windows, with no click needed.
- **Better folder suggestions** in the setup: game folders one by one instead of a whole Documents folder, and a
  folder you choose by hand unticks the ones it overlaps.
- **Mega Drive `.smd` games** that stayed black are test-started and moved to the emulator that shows them; on a
  library set up before, B menu > Find games checks them once.
- **Every release is built and tried** on a fresh Linux and Windows machine by GitHub before it is published.
- The Controllers screen says just "Charging" for a PS3 controller on its cable (it never reports its real level
  there).

## [1.2.0-rc.3] — 2026-12-19 (release candidate)

The third try of Insert Coin 1.2, for one more check of the Windows installer.

### Fixed since rc.2
- Windows: started from the installer's last page, Insert Coin's menu opened behind the taskbar and the controller
  did nothing until the window was clicked (also after clicking File Explorer while it started). The menu now asks
  for the front of the screen whenever it opens, and a window that had to be brought forward is activated properly.

## [1.2.0-rc.2] — 2026-12-18 (release candidate)

The second try of Insert Coin 1.2 with the Windows version, with what the first one's tests found.

### Fixed since rc.1
- Windows: a game started from the menu opened behind the taskbar, and the controller's presses went to Windows
  (opening the Start menu) until the window was clicked. Insert Coin and the game now hand the front of the screen
  to each other, so the game takes the controller straight away, and the menu does again afterwards.
- Find games (and `insert-coin --setup`) on a library from before 1.2 said there was nothing to do, so the `.smd`
  Mega Drive games an earlier setup had added untested were never checked, and those that stay black in the usual
  emulator stayed black. It now counts them as games to test-start (checked once, then moved to the emulator that
  shows them).
- The setup suggested a whole everyday folder (such as Documents) when the games in it sat in several of its
  subfolders, and choosing it took in everything else in there too. It now suggests those game folders one by one.
  And a folder chosen by hand now unticks a ticked one it is inside (or that is inside it), so only the folder you
  meant is looked through.

## [1.2.0-rc.1] — 2026-12-18 (release candidate)

Insert Coin for Windows, to try before 1.2.0: the same player, installed with one file.

### Added
- **Insert Coin for Windows** (10 and 11, 64-bit): `Insert-Coin-<version>-Setup.exe` installs it for your user
  only (no administrator needed), with a Start menu entry and the `insert-coin` command for new terminals. It
  is the same Insert Coin: the setup on the controller, the built-in player for every system including N64,
  save states and the Continue point, arcade button layouts, browser and Flash games (in Chrome, Edge, Brave,
  Chromium or Firefox), backups, and start on login (Windows' own Startup apps switch is respected). Settings
  live in `%APPDATA%\Insert Coin`, everything else in `%LOCALAPPDATA%\Insert Coin`; uninstalling keeps them.
  Controllers are paired in Windows' own Bluetooth settings, and the Linux-only options say so. On a computer
  with two graphics chips (a laptop's built-in one and a separate card), Insert Coin asks Windows once for the
  stronger one, so N64 games run on it; a choice you made in Windows' graphics settings is always kept.
- Every release is now built, and tried on a fresh Linux and Windows machine, by GitHub itself before it is
  published.

### Fixed
- A PS3 controller on its USB cable showed "Battery 100%, charging" even when its battery was flat: on the cable it
  never reports its real level. The Controllers screen now just says "Charging" for it.
- Some Mega Drive games in the `.smd` format stayed on a black screen: a first setup added them without a test
  start because their checksum was known, but the usual emulator (BlastEm) can't read some of these files. They
  are now always test-started, which picks the emulator that shows them (PicoDrive). A library set up before
  is checked once at the next `insert-coin --scan --add` or B menu > Find games, and such games move to PicoDrive.

## [1.1.9] — 2026-12-05

### Added
- Like a console, Insert Coin switches a wireless controller off after 10 minutes without use, to save its
  battery (Linux keeps Bluetooth pads connected until they go flat). In the menus, and while a game in the
  built-in player is paused; never while a game is being played. `insert-coin --controller-timeout MINUTES`
  changes the time, `off` turns it off.

## [1.1.8] — 2026-12-05

### Added
- Games added from a terminal (`insert-coin --scan --add`) while Insert Coin is open now show up by themselves
  on the home screen ("1 more game added"); no restart needed. Games taken out show the same way.
- `insert-coin --backup`: your saves, save states, settings, library and BIOS files in one checked `.zip` file;
  `insert-coin --restore FILE` puts it back, here or on another computer (it asks before replacing anything
  newer, and keeps a copy of what it replaces).
- An N64 game that crashes the usual graphics (GLideN64) as it starts is tried again with the safe software graphics
  (angrylion), and they're kept for that game if it then runs. Before, it went to RetroArch, which crashed the same
  way.

### Fixed
- A PlayStation 2 disc ripped by mistake (some early PS2 games are on CDs that look like PlayStation ones) was taken
  for a PlayStation game, test-started with the PlayStation emulator and listed as not starting. Insert Coin now
  leaves PlayStation 2 discs alone.

## [1.1.7] — 2026-12-04

### Added
- An automatic check on GitHub for every release: a fresh machine downloads the AppImage, sets it up and starts
  a test game (a tiny colour-screen program written for it), and the tests run on every change.

### Fixed
- "Test-starting 1 more game", "Scanned 1 file" (were "games", "files"), and no "the rest from earlier runs"
  when every game was just tested.

## [1.1.6] — 2026-12-04

### Changed
- The setup and `insert-coin --scan` now say which of the "new" games were already test-started and didn't
  start (with nothing changed since, so they aren't tried again), and where the reasons are listed. Before,
  they looked like games still waiting to be added.
- The setup's BIOS step says how many files the BIOS folder holds, not only how many it just added
  ("0 files" looked like an empty folder).

### Fixed
- Games that failed a test start before 1.0.1 could have a reason that read like `%-12s NOT FOUND` (the
  emulator's message without its values). Those games are tested once more, to get the real reason.

## [1.1.5] — 2026-12-04

### Added
- **Emulator settings on the command line**, for experienced players: `insert-coin --options` lists the
  built-in player's emulators, `insert-coin --options mesen` shows every setting of one (its value, choices,
  default and explanation), and `insert-coin --options mesen mesen_region=PAL` changes it for every game of
  that emulator, or for one game with `--game NAME`; `KEY=` goes back to the default. They stay out of the
  menus on purpose. Settings chosen in RetroArch still count until you change them here.

### Changed
- The game log (`insert-coin --log`) now says which sound system a game plays through and how much of its sound
  the sound card actually played, so a silent game shows where the sound stopped.

### Fixed
- The Picture message named the playlist file ("every FBNeo - Arcade Games.lpl game") instead of the system ("every Arcade game").

## [1.1.4] — 2026-12-02

### Added
- **PlayStation discs you ripped yourself**: Insert Coin finds `.cue` + `.bin` rips, `.chd` files and disc
  lists (`.m3u`). A rip is recognised by its checksum, or by the game ID on the disc when the database lists
  another pressing, so it gets its real name and box art; the `.bin` files a `.cue` names are never listed
  as games of their own. The discs of one game (`Game (Disc 1)`, `Game (Disc 2)`) become one game, through a
  disc list Insert Coin writes in its own folder. First-run setup counts disc rips as game files too.
- **Changing discs in the built-in player**: games on several discs get a **Disc** row in the game menu
  (*Disc 1 of 2*). Pick a disc with ‹ › and press A, and Insert Coin swaps it in, like opening the lid.
  All the discs share one memory card, and save states and Continue bring back the disc that was in.

### Fixed
- `insert-coin --scan --add` says "Test-started 1 game", not "1 games".

## [1.1.3] — 2026-11-30

### Fixed
- **A PS3 controller that was used on another computer can be paired here again from the pad.** This
  computer remembered it, so Linux didn't ask about it when it was plugged in, and the controller kept
  connecting to the other computer. Insert Coin now forgets that one old record and asks you to plug it in
  once more; before, it took `bluetoothctl remove` in a terminal.
- **A PS3 controller paired on the pad is now trusted**, so PS reconnects it after a restart, and plugging it
  in later to charge it no longer makes Linux forget it. Before, it stayed connected only until then.
- **After approving a PS3 controller, the page says to keep the cable in for a moment** before it asks you to
  unplug it: many PS3-style controllers ask to be approved twice, and Linux forgets the controller if the cable
  comes out while it is still asking.
- **If Linux's Bluetooth service restarts while the pairing page is open**, Insert Coin becomes the one that
  answers its questions again; before, the page waited for a question that went nowhere.

## [1.1.2] — 2026-11-30

### Changed
- **Insert Coin describes itself as what it is: a console-style game player for Linux**, made for the
  controller, with RetroArch optional. `insert-coin --help` and the code's opening notes no longer call it a
  launcher or a front end for RetroArch.

## [1.1.1] — 2026-11-30

### Changed
- **README**: a short guide for players; the full reference is now [docs/GUIDE.md](docs/GUIDE.md).
- **Without RetroArch, the menu has no Player or Library rows**: they only chose between Insert Coin and
  RetroArch. Insert Coin also always uses its own library then, even if "Library: RetroArch" was chosen while
  RetroArch was installed (that choice is kept for when it's back).

## [1.1.0] — 2026-11-30 · "Player Two"

Insert Coin 1.1 is about controllers: see them, pair them on the pad, keep everyone in their place.

What 1.1 brings, from 1.0.3 (the details are in the release candidates below):
- **Controllers screen** (B menu > Controllers): every controller with its player number, wired or wireless,
  battery and player light; press a button on a pad to find its row.
- **Steady player numbers**: pads keep their numbers however they reconnect, a single pad is always Player 1,
  and you can swap numbers on the Controllers screen. The built-in player uses the same order.
- **Pair a controller** on the pad: PS3 controllers with their USB cable, others (PS4, PS5, Xbox, Switch Pro,
  8BitDo...) in pairing mode. PS3-style controllers that Linux won't let in get a one-command fix,
  `insert-coin --allow-ps3-controllers`.
- **A dropped controller pauses the game** until it's back, or you carry on without it.

### Fixed
- When a controller disconnected during a game, the remaining pads moved up a place, so Player 2's pad
  suddenly controlled Player 1. Players now keep their places for the whole game.
- **"1 more game added" at every start.** When Insert Coin started, it announced the last setup run's games
  again, even if that run had finished days before and had been announced already. Now a finished run is
  announced once.
- Pairing: the note under "unplug it and plug it back in" read as if it said the opposite; it now says why.

## [1.1.0-rc.2] — 2026-11-30 (release candidate)

### Fixed since rc.1
- **Pairing a PS3 controller that was already plugged in never worked.** Linux asks about a PS3 controller
  the moment it is plugged in, before the pairing page could answer, so the question went unanswered and
  the controller was turned away (while the page went on as if it had been paired before). The page now
  asks you to unplug it and plug it in again.
- **The wait for a PS3 controller to connect looked frozen**: it now counts down (30 seconds).
- **The fix for PS3-style controllers was two long commands to copy from the screen**, which can't be done
  from a full-screen console. It is one short command now: `insert-coin --allow-ps3-controllers`.

## [1.1.0-rc.1] — 2026-11-30 (release candidate)

Controllers: a screen to see them, steady player numbers, pairing on the pad, and a pause when one drops out.

### Added
- **Controllers screen** (B menu > Controllers, which replaces *Set up controller*): every connected
  controller with its player number, wired or wireless, battery level and player light. Press a button on a pad
  to light up its row. *Set up a controller* for unrecognised pads lives there now.
- **Steady player numbers**: pads keep their player numbers however they reconnect (remembered by their
  Bluetooth address or serial); a single pad is always Player 1. Swap numbers on the Controllers screen
  (left/right on a pad's row). The built-in player uses the same order.
- **Pair a controller** (Controllers screen): pair a Bluetooth controller on the pad. PS3 controllers with
  their USB cable (Insert Coin approves them), others (PS4, PS5, Xbox, Switch Pro, 8BitDo...) by searching
  while they're in pairing mode. For PS3-style controllers Linux won't let in, it explains the one-time fix.
- **A dropped controller pauses the game** in the built-in player ("Player 2's controller disconnected"):
  switch it back on to take your place again, or carry on without it.

### Fixed
- When a controller disconnected during a game, the remaining pads moved up a place, so Player 2's pad
  suddenly controlled Player 1. Players now keep their places for the whole game.

## [1.0.3] — 2026-11-29

### Added
- **`insert-coin --version`** (or `-V`) shows which version of Insert Coin this is, and nothing else.

## [1.0.2] — 2026-11-29

### Fixed
- **Box art now shows up as it arrives.** The setup downloads box art at the same time as the test starts, but
  the screen only looked for new pictures when the whole run was done, so for hours it looked as if nothing had
  come. During a run with box art, Insert Coin now looks again every minute.
- **README, Setting up**: 1.0.1 said box art downloads once the test starts are done. It doesn't wait: it
  downloads alongside them, then once more at the end for the games that passed.
- **A box-art-only download (B menu > Download box art) is logged as one**: "Box art download started / done",
  instead of an empty folder list and "0 added, 0 not added".

## [1.0.1] — 2026-11-29

### Changed
- **Test starts step aside for your games.** They now run at a lower priority, so a game you're playing and
  the desktop always come first while the setup's background run works; with nothing else going on, they
  still use the whole processor and take no longer.
- **The desktop names Insert Coin.** While it keeps the screen on, the desktop lists it as "Insert Coin:
  Browsing games" (or "Playing" the game) instead of "My SDL application: Playing a game", and sound settings
  show "Insert Coin" too.

### Fixed
- **A whole system could end up with no box art** (the Arcade system did, on a test computer): GitHub sometimes
  fails to send the picture list of its biggest repositories, and three tries weren't enough. Insert Coin now
  waits a little longer between tries, then asks for each picture folder on its own (much smaller lists, which
  GitHub sends readily). If a list still doesn't come, the end of the download names the system ("Box art
  downloaded, except for Arcade") and says that *Download box art* in the B menu tries again.
- **Emulator messages showed as "…" in the logs** with newer emulator builds (FinalBurn Neo, Stella), which send
  their text as a separate part of the message. Insert Coin now fills it in, so the logs and `insert-coin --log`
  say what the emulator said, for example which file an arcade game is missing ("ROM … with name
  star-pilot.key … is required").
- **The setup's background run now writes each batch to the log** ("Scan: tested 400 of 2,500 so far; 380
  added to the library so far"), so `insert-coin --log` shows how far it has got; before, only the end of the
  run was logged.
- **When games from the background run arrive, the log says so** ("Background run: 40 more games added to the
  library"), instead of a bare "Library: Insert Coin" line every two minutes.
- The log said "1 folders with game files found", and the home screen "1 more games added".
- **README, Setting up**: box art downloads once the test starts are done (so it covers the games that pass),
  how to check how far the background run has got from a terminal, and how long a large first setup takes
  (several hours on a small laptop).

## [1.0.0] — 2026-11-28 · "Game On"

Insert Coin 1.0: it no longer needs RetroArch. Download one file, point it at your game folders, and it sets
itself up and plays your games in its own built-in player. RetroArch still works with it, if you have it.

What 1.0 brings, from 0.8.2 (the details are in the release candidates below):
- **The AppImage**: one file with everything Insert Coin needs to run, no RetroArch, Python or other installs.
- **Setup on the controller**, or `insert-coin --setup` in a terminal: it finds your game folders and gets
  the game databases, emulator cores and BIOS files. It adds the games the databases recognise straight away,
  and test-starts the rest in the background while you play.
- **Box art downloads** from the setup, the B menu (*Download box art*) or `insert-coin --art`, quick even
  for large collections.
- **Background runs that carry on** after a restart, save as they go, and never run twice at once.
- **Start on login**, asked once during the setup.
- **Search in version brackets** ("hack", "beta", a hack's name).

### Changed since 1.0.0-rc.3
- **README and contribution notes**: describe Insert Coin as standing on its own, with RetroArch optional.
- **The built-in player and Insert Coin's own library are no longer marked "beta"** in the B menu and the README.

### Added since 1.0.0-rc.3
- **`insert-coin --log`** shows the end of Insert Coin's log and the last game's errors, ready to paste into a
  bug report, and `insert-coin --help` now says where the logs are.

### Fixed since 1.0.0-rc.3
- **A game that crashed after its first few seconds went back to the menu without a word.** Insert Coin now
  says "The game stopped with an error", honestly adds that it can't fix that from here, points to
  `insert-coin --log`, and invites anyone up for a challenge to help fix it on GitHub. Two-line messages
  like this one stay on screen for 10 seconds, and never cover the B menu.
- **Games the setup couldn't add now say plainly when Insert Coin can't fix them**: games that could not be
  loaded or have missing ROM files need complete, up-to-date copies of their files. The README's
  Troubleshooting section explains both.

## [1.0.0-rc.3] — 2026-11-28 (release candidate)

### Fixed
- **Games the setup test-started in the background only appeared once the box art had downloaded too.** The
  games that pass now go into the library every two minutes while the test starts run, and the home screen
  shows them as they come ("12 more games added; more to come"), never while you're in a list of games.
- **Find games during a background run started a second one**, which tested the same games again and could
  write the library and the pictures over the first one's. Only one runs at a time now: Find games, Download
  box art, `insert-coin --setup`, `--art` and `--scan --add` say what it is doing and wait.
- **A background run cut short by a restart or a log-out was never finished.** Insert Coin now carries it on
  at its next start (also when it starts on login): test starts from where they were, then the box art.
  Box-art downloads that rc.1 or rc.2 started are carried on too.
- **The setup counted games that had already failed a test start as still to test** ("2,124 more games are
  being test-started") when it was run again. Only games that are new or changed count now.
- **README, Uninstall**: now lists every folder Insert Coin uses (settings, logs and the box-art list cache
  were missing), says that removing its data folder also removes the built-in player's saves and save
  states, and explains that moving to a newer AppImage needs no uninstall.

## [1.0.0-rc.2] — 2026-11-28 (release candidate)

### Fixed
- **The box-art check on a new computer took 10 minutes or more with no sign of progress.** The lists of
  pictures are now fetched several at a time, the art server is no longer asked once it clearly isn't
  answering, and a slow duplicate check is gone: about 15 seconds for a large collection. The setup shows
  which system it is looking up ("3 of 15 systems").
- **Box art for whole systems could be missing** when GitHub answered a list request with an error (it does
  that now and then for the largest lists): such requests are tried again, and a failure is no longer saved
  as "no pictures" for a day. Lists saved empty by rc.1 are asked for again.

## [1.0.0-rc.1] — 2026-11-28 (release candidate)

A test build of 1.0, for trying the AppImage on other computers before the release.

### Added
- **The AppImage.** One file, `Insert-Coin-<version>-x86_64.AppImage`, with everything Insert Coin needs to
  run: no RetroArch, Python or other installs. On its first start it adds itself to the applications menu
  and puts an `insert-coin` command on your path; every command-line option works the same through it.
- **Setup on the controller.** When there are no games yet, Insert Coin sets itself up: it finds the
  folders with game files (home folder, plugged-in drives, disks under `/mnt`), you tick the ones to use or
  choose another folder in a folder browser, then it gets the game databases, the emulator cores and BIOS
  files, adds the games the databases recognise straight away and asks before downloading box art. Games
  that need a test start carry on in the background while you play. **B** on the last page goes back to add
  a forgotten folder; **Find games** in the B menu runs it again. `insert-coin --setup` does the same in a
  terminal.
- **Start on login**: the setup asks once (off unless you say yes); `insert-coin --autostart on|off`
  changes it.
- **Download box art** in the B menu, and `insert-coin --art`: says what's missing and how much, and
  downloads it in the background.
- **Search finds words in a version's brackets** too ("hack", "beta", a hack's name), apart from regions
  and languages, and lists that version itself.

### Changed
- Box art comes from the libretro-thumbnails repositories on GitHub when the thumbnail server doesn't
  answer, and checking what's missing takes about a second instead of minutes.
- The scanner follows linked folders, and finds 7-Zip under any of its names.

## [0.8.2] — 2026-11-25

### Added
- **Insert Coin's own game databases.** `insert-coin --databases` downloads the libretro game
  databases (which game a file is, its year and publisher) into Insert Coin's own folder. RetroArch's
  databases are still read first when they're there, so no name, year or publisher changes; the new
  copy only fills the gaps.
- **No RetroArch needed.** On a computer without RetroArch, Insert Coin starts with its own (empty)
  library and plays every game in the built-in player with its own cores, and never writes into
  RetroArch's folders. `insert-coin --scan --add FOLDER` builds the library from your game folders:
  console games the databases recognise by checksum go straight in; the rest are test-started first.
- `--scan` and `--scan --add` take one or more folders to look through.
- **Favorites from the search screen.** In the results list beside the keyboard, **Y** adds or removes
  the chosen game, and a star marks your favorites.

### Changed
- `--scan --add` places a `.bin` file (loose, or alone in a zip) by the games beside it, test-starts
  arcade zips no database names (added under their set name if they start), and tries more cores:
  Snes9x for Super Nintendo games Mesen-S can't start, and FB Alpha 2012 CPS-3 last for arcade sets.
  A game that started stays tested when a core is added later in the list.

### Fixed
- `--scan --add` no longer adds arcade sets that FinalBurn Neo doesn't know: for those it shows its own
  "Romset is unknown" screen, which counted as a game. Games added that way by earlier runs are tested
  again and taken out of Insert Coin's library (their files stay where they are).
- The built-in player opens zips that Python's zip reader refuses ("Corrupt extra field", written by
  some old zip tools), using 7-Zip; such games used to open in RetroArch instead.

## [0.8.1] — 2026-11-24

### Fixed
- The progress line of `--cores`, `--scan`, `--scan --add` and `--copy-art` no longer leaves bits
  of longer text behind (e.g. "Copied from RetroArch: 1tro.so").

## [0.8.0] — 2026-11-24 · "Third Dimension"

### Added
- **Nintendo 64 in the built-in player.** N64 games now play in Insert Coin itself, like every
  other system. Their core (Mupen64Plus-Next with GLideN64) draws on the graphics card: the
  built-in player gives it a hidden OpenGL context and shows each finished frame like any other,
  so the pause menu, save states, Continue and the picture looks all work for N64 too. It uses the
  core settings you chose in RetroArch; a setting that needs Vulkan (the ParaLLEl-RDP plugin) opens
  the game in RetroArch instead. `--cores` now installs the N64 core, and `--scan --add` can
  test-start N64 games.
- **Button layouts made in RetroArch work in the built-in player.** RetroArch's remap files (for
  one game, a folder or a whole core) are read for every system, e.g. swapped sticks for an N64
  shooter. An arcade game's own **Controls** layout still comes first.
- **Credits** section in the README: every core with its authors and license, and the libraries,
  data and documentation Insert Coin relies on.

### Changed
- The **Continue** question has a third choice, **Not now**: back to Insert Coin without starting
  the game, keeping the Continue point. **B** now means Not now (it used to start over), and
  Select + Start no longer answers the question by accident.
- On the N64 the left stick is only the stick (on other systems it also works as the d-pad), as in
  RetroArch: N64 games use the d-pad for other things.

### Notes
- An N64 Continue point runs a fifth of a second of the game out of sight before loading (the core
  takes a state back only after its first frame).
- A few N64 games may crash with the GLideN64 graphics plugin in RetroArch as well; changing the
  core's RDP plugin to angrylion in RetroArch's core options lets them run.

## [0.7.0] — 2026-11-24 · "Continue?"

### Added
- **Save states in the built-in player.** Select + Start → **Save state** keeps the whole game at
  that moment in one of 4 slots per game, each shown with a picture and the date; saving over a
  used slot asks first. **Load state** puts the game back to that moment. States are kept in
  `~/.local/share/insert-coin/states/`.
- **Continue where you left off.** Quitting a game after at least 10 seconds of play keeps a
  Continue point; the next time you start it, Insert Coin asks **Continue** (with a picture of
  where you were) or **Start over**.
- **Picture look per system.** Select + Start → **Picture** switches between **Sharp**,
  **Smoothed** and **Scanlines**, live behind the menu; the choice is kept for every game of
  that system.

### Notes
- Some MAME 2003-Plus games only take a state back once their start-up is over, so loading one
  early in a game first runs the start-up out of sight (a second or two, with *Loading…*). A few
  arcade games still don't take a state back. CPS-3 games (FB Alpha 2012) have no save states.
- Games played in RetroArch keep RetroArch's own save states.

## [0.6.2] — 2026-11-23

### Changed
- The search screen's hint line also mentions decades: "Type a game name, a year (1991), a
  decade (1990s) or a company (Capcom)".

## [0.6.1] — 2026-11-23

### Added
- **Search by year and company.** Type a year ("1991") to find the games released that year, a
  decade ("1990s"), or a developer's or publisher's name ("capcom"; from the 4th letter, so
  "capc" is enough). Mix them with words of the name to narrow it down ("capcom 1991",
  "capcom street"). Years and companies come from RetroArch's databases.
- **Browse the games beside the keyboard.** Press right at the keyboard's right edge to move onto
  the games found: up / down choose, LB / RB page, A plays, Start opens the full results list at
  that game, and left or B goes back to the keyboard.

### Changed
- The search screen says what you can type: a game name, a year or a company.

## [0.6.0] — 2026-11-20 · "Power On"

### Added
- **Insert Coin's own cores.** `insert-coin --cores` puts a copy of every core the built-in
  player uses in Insert Coin's own folder: copied from RetroArch's when it has them, downloaded
  from libretro's build server when it doesn't, and test-loaded before use. The built-in player
  then runs on these copies; RetroArch keeps its own.
- **BIOS check and Insert Coin's own BIOS folder.** `insert-coin --bios` copies RetroArch's BIOS
  folder the first time (later runs only add what's missing, never replacing a file) and reports,
  system by system, which BIOS files are there, which are the known good ones, and which games
  need the missing ones. When a Famicom Disk System or Neo Geo game won't start for lack of a
  BIOS, Insert Coin now says so.
- **Super Nintendo games with an enhancement chip** (DSP or ST01x) play in Snes9x in the built-in
  player when the chip's files aren't in the BIOS folder; before, they stopped at the start-up
  logo. `insert-coin --cores` installs Snes9x.
- **Insert Coin's own box-art folder.** The menus read pictures from Insert Coin's folder first,
  and `sync_thumbnails.py` downloads new art into it. `insert-coin --copy-art` copies RetroArch's
  art into it and checks the copy two ways (every file byte for byte, and every game's box art,
  title screen and snapshot), ending with "All checks passed."
- **Turbo buttons** in the built-in player: on two-button systems (PC Engine, NES / Famicom,
  Game Boy, Game Boy Color, Neo Geo Pocket), holding LB / RB presses the bottom / right button
  about 15 times a second. On the PC Engine the left / top face buttons are turbo buttons too.
  Games that need LB / RB themselves keep them (Famicom Disk System, Game Boy Advance, the
  Atari 2600, the PC Engine in 6-button mode).

### Changed
- `insert-coin --help` lists the new options.
- README: how to add new games, an optional link so `insert-coin` works as a terminal command,
  and sections for the cores, BIOS and art commands.

## [0.5.1] — 2026-11-20

### Added
- `insert-coin --help` (or `-h`) lists the command-line options.

### Fixed
- An option Insert Coin doesn't know (a typo such as `--hlep`, or `--help` before this
  version) opened the full-screen app. It is now refused with a message, and so are options
  that only work together (`--add` and `--retry` go with `--scan`).

## [0.5.0] — 2026-11-16 · "Game select"

### Added
- **Search.** Press **R3** (or `/` on a keyboard) to type with the pad on an on-screen keyboard;
  every word you type must start a word of the game's name, and Roman numerals match digits
  ("2" finds "II"). Results from every system appear on a Search tile at the start of the
  carousel.
- **Insert Coin's own library (beta).** In the **B** menu, *Library: Insert Coin* copies your
  RetroArch playlists into Insert Coin's own list the first time, then reads from it. Favorites
  and Recently Played are kept in Insert Coin's own lists too, and still written to RetroArch's,
  so both stay in step whichever library you use. *Library: RetroArch* works as before.
- **Scanning for games (beta).** `insert-coin --scan` looks through your game folders and reports,
  system by system, the games that aren't in your library yet. It recognises them by checksum and
  arcade set name from RetroArch's databases, sets copies and BIOS files apart, and changes
  nothing. Later scans only read what changed.
- `insert-coin --scan --add` test-starts each game found in the built-in player, with no window
  or sound, and adds the ones that start to Insert Coin's own library. RetroArch's playlists are
  not changed, the library as it was is kept beside it, and games left out are listed with the
  reason in `scan-not-added.json` (nothing is deleted). Arcade sets are tried with every arcade
  core, and Mega Drive games with PicoDrive when BlastEm can't read them. `--retry` gives games
  left out for a black screen more starts, since some start only some of the time.
- `sync_thumbnails.py` also fetches box art for the games in Insert Coin's own library.

### Changed
- The Mega Drive tile is now called "Mega Drive / Genesis".

### Fixed
- Games recorded by RetroArch in Recently Played or Favorites had no box art, year or publisher.
- Pressing Ctrl+C in the terminal of a windowed Insert Coin was logged as an error; it now closes
  quietly.

## [0.4.5] — 2026-11-13 · "Extra life"

### Fixed
- **Flash games respond to every pad button again.** Buttons whose keys were sent by the game's
  page (A in some games) stopped reaching the game on some systems, while the other buttons kept
  working. Ruffle now presses the key for every button itself, as in the first version of Flash
  support. Each button presses one key, and shortcuts a game reads as typed letters (such as
  "P = pause") don't respond to the pad.
- **Box art could stop loading for the rest of a session.** A game's background, blown up to
  cover the screen, could come out one pixel short; cutting it to size then failed and stopped
  one of the threads that load pictures. After three such games no more art appeared. The
  background now always fits, and a picture that can't be loaded no longer stops anything.
- Switching on the built-in player in the **B** menu now says which systems it covers: every
  system except Nintendo 64 (the message still named only three).

### Under the hood
- The code is split into one module per job (`insertcoin/`), with every folder defined once
  (`paths.py`), one table of emulator cores (`insertcoin/cores.py`) and a library layer that is
  the only code reading RetroArch's files (`insertcoin/retroarch.py`): groundwork for Insert
  Coin's own game library.
- **Automatic tests** (`tests/`, run with `python -m unittest discover -s tests`): names and
  sorting, copies and versions, the core table, favorites and history, Flash buttons and picture
  loading, all on a small made-up library.

## [0.4.4] — 2026-11-09 · "Free play"

### Added
- **Browser and Flash games.** Playlists of games that run in a web browser — your own HTML5
  games or old Flash (`.swf`) games — listed in `~/.config/insert-coin/browser_games.json`. They
  open full-screen in their own browser profile, served only to this computer, and
  **Select + Start** brings you back. Flash games play through Ruffle; the pad becomes the keyboard
  and mouse they expect (keys set per game), with the right stick moving a pointer for mouse-only
  menus and A to click, as in Insert Coin's menus. The keyboard and mouse keep working alongside the
  pad; a few Flash screens only react to the real keyboard. Favorites and Recently Played work for
  them too. To play Flash games, install Ruffle as described in the README.

### Fixed
- A list with a single game says "1 game", not "1 games".
- If a browser game's window was left open, the next browser game no longer closes straight away:
  the old window is closed first.

## [0.4.3] — 2026-11-04 · "Message received"

### Changed
- **Controls** in the built-in player's pause menu is now offered for arcade and Neo Geo games
  only. Home-console games have their own button settings in their menus, so their pause menu is
  back to **Resume / Quit game**.

### Fixed
- **Messages from the emulator now appear on screen** in the built-in player, as they do in
  RetroArch. Without them there was no way to know that **LT** had switched the PC Engine pad
  to 6-button mode, in which some older games can't walk left or right.

## [0.4.2] — 2026-11-04 · "Clean exit"

### Fixed
- **The built-in player could freeze while closing a game**, leaving a blank desktop as if
  Insert Coin had quit (it was still running underneath). Closing the sound device could
  deadlock with the sound thread, and the 8-second safety exit from 0.4.1 couldn't step in. The
  player no longer closes the sound device itself: it writes the save, shuts the emulator down
  and exits, and the system releases the sound device.

## [0.4.1] — 2026-11-04 · "Button masher"

Set up the buttons for each game — handy for fighting games — and MAME's own Tab menu is back.

### New
- **Controls for each game** in the built-in player. **Select + Start** → **Controls** lists
  the game's buttons by the names the emulator gives them, with the controller button that does
  each one, shown as printed on your pad. Choose a game button, then press the one you want for
  it; the two swap, so no button is lost. Saved for that game only; **Reset to standard layout**
  undoes it.
- **The keyboard reaches the game** in the built-in player, so emulators that use it work as in
  RetroArch — **Tab** opens MAME's own menu in arcade games, including *Input (this game)*.

### Fixed
- The built-in player can no longer get stuck while closing a game: once the save is written,
  it leaves after 8 seconds even if the emulator doesn't finish shutting down.

## [0.4.0] — 2026-11-04 · "Player One"

Insert Coin can now play games itself, and big collections are much tidier to browse.

### New
- **Built-in player** *(beta)*. Insert Coin can run games without RetroArch's window. It
  loads the same emulator cores RetroArch uses and shows the picture with sharp, correctly
  proportioned pixels, plays the sound at the game's own speed and reads every controller.
  Switch it on with **B** on the home screen → **Player: Built-in (beta)**.
  - Plays NES / Famicom, SNES, Game Boy, Game Boy Color, Game Boy Advance, Mega Drive /
    Genesis, 32X, PC Engine, Neo Geo Pocket, PlayStation, Atari 2600, arcade and Neo Geo.
    N64 still opens in RetroArch.
  - **Select + Start** (or Esc) pauses the game with a **Resume / Quit game** menu.
  - Battery saves go to Insert Coin's own folder; the first time you play a game, your
    RetroArch save for it is copied in, so you carry on where you left off.
  - Uses the core options you chose in RetroArch, and RetroArch's BIOS folder.
  - Reads games in `.zip` and `.7z` archives (`.7z` needs the 7-Zip program).
  - If it can't start a game, Insert Coin opens that game in RetroArch instead.
  - Games played here appear in Recently Played.
  - Not there yet: save states, rewind, fast-forward, shaders, core options, disc swapping.
- **One entry per game.** The same game copied into several folders is now shown once, and
  its versions — regions, revisions, fan translations — are grouped under one entry. The
  best version is picked for you: one you have a save for, then a clean dump, then USA /
  World, Europe, Japan. Press **X** to choose another; the note under the game says how many
  there are and shows the button to press on *your* controller.
- **Games: One per game / Show all.** **B** on the home screen → **Games** switches between the
  tidy view and every ROM, instantly.
- **The X button** has its own hint on every controller (blue X on Xbox, pink □ on
  PlayStation, X on Switch / SNES-style, V on the keyboard), and the set-up screen for
  unrecognised pads asks for it too (optional).

### Changed
- **Select + Start now opens a menu in every game** instead of quitting straight away: the
  built-in player's pause menu, or RetroArch's *Quick Menu*, where **Close Content** returns
  you to Insert Coin. Clicking both sticks no longer opens RetroArch's menu.
- **Button hints switch as soon as you plug in a controller**, not only after you press one
  of its buttons, with a short "Controller connected" message.
- `--windowed` now runs games in a window too, RetroArch included (without changing your
  RetroArch settings).

### Fixed
- Controllers swapped while a game was running were ignored afterwards, and the hints kept
  showing the old pad's buttons. The controller list is now refreshed after every game.
- Games inside folders whose names contain `#` (common for fan-translation collections)
  failed to start, and disappeared from Favorites and Recently Played.
- The "game closed straight away" warning no longer appears when you quit a game yourself
  within a few seconds.

## [0.3.1] — 2026-11-04 · "Credit counter"

### Changed
- **A coin-up sound of its own.** Starting a game now plays six quick rising ticks, like the
  credit counter on an arcade cabinet going up, followed by a bell — in place of the two-note
  coin, which sounded too much like a famous console's. Just as arcade cabinets each had their
  own coin sound, this one is Insert Coin's.
- The sound synthesiser can now play rests and several notes at once (the bell is two waveforms
  layered together).

## [0.3.0] — 2026-11-04 · "Sound check"

Insert Coin now sounds like a console, and keeps a record of what happened when something
goes wrong.

### New
- **Menu sound effects.** Every action has its own retro sound:
  - a soft tick as you scroll (a lower one for systems, a higher one for games);
  - a rising "bleep-bloop" to open a system, and the same falling to go back;
  - a quick swoop when jumping by letter with **LB / RB**;
  - a sparkle when a game is added to Favorites, and two falling notes when it's removed;
  - a sweep when the menu opens;
  - a "ding-ding" **coin jingle** when a game starts;
  - a low buzz when something can't be done, such as a game with no core assigned.

  Scrolling stays pleasant when you hold a direction: ticks never pile up, and the ends of a
  list are silent. All sounds are synthesised by Insert Coin itself at start-up, so the
  project ships no audio files.
- **Sound on/off.** **B** on the home screen → **Sound: On / Off**. Your choice is remembered
  in `~/.config/insert-coin/settings.json`.
- **A log for troubleshooting.** `~/.local/state/insert-coin/insert-coin.log` records each
  start-up (versions, controllers, whether audio works), every game launch with its core, how
  RetroArch ended (normally, with an error code, or crashed) and how long it ran, any errors,
  and how Insert Coin itself closed. Hard crashes are recorded too.
- **RetroArch's detailed log for each game.** Games are started with RetroArch's verbose
  logging, kept as `retroarch-last.log` and `retroarch-previous.log` beside Insert Coin's log.
  When a game fails, RetroArch's error lines are copied into `insert-coin.log` as well.

### Changed
- The menu is now **Resume · Sound · Set up controller · Exit Insert Coin**.
- Insert Coin releases the audio device while a game runs and takes it back afterwards, so it
  never competes with RetroArch for sound.
- The "No core assigned", "ROM file not found", "Close RetroArch first" and "The game closed
  straight away" messages now come with the error sound and are written to the log.

### Documentation
- This changelog.
- README: menu sounds, the new files, and troubleshooting entries for crashes, missing sound and
  N64 shooters whose sticks feel swapped.

## [0.2.1] — 2026-11-02

### Fixed
- **PS5 controllers** (DualSense and DualSense Edge): the launch screen now says
  **Create + Options**. PS4 keeps Share + Options and PS3 Select + Start.
- **USB SNES-replica pads** now follow their printed letters like a real Nintendo pad: **A**
  (right) plays, **B** (bottom) goes back, **Y** (left) adds a favorite. Before, SDL's
  position-based mapping made the button printed B act as A. Replicas are recognised by a name
  containing "SNES", "Super Nintendo" or "Super Famicom", or as the iBuffalo Classic pad.
  Nintendo's own pads are unchanged.

### Documentation
- README screenshots use fictional system names, and the Nintendo-layout row of the button
  table is called "Switch / SNES-style".

## [0.2.0] — 2026-11-02 · "Any controller"

### New
- **Button hints match your controller.** PlayStation pads show ✕ ○ △ and L1 / R1, Xbox pads
  A B Y and LB / RB, Nintendo pads A B Y and L / R, and the keyboard shows key caps. The hints
  follow whichever device you used last. The controller family is detected from its USB
  vendor, so it's right even for pads with generic names.
- **Set-up screen for unrecognised controllers.** Press any button on a pad Insert Coin doesn't
  recognise and it walks you through Up, Down, Left, Right, A and B, plus optional Y, LB and RB.
  Buttons, d-pads and sticks all work, and a button can't be given two jobs. Saved per
  controller model in `~/.config/insert-coin/controllers.json`, so it only happens once.
- **Menu on B.** On the home screen, **B** opens Resume · Set up controller · Exit Insert Coin.
- The launch screen names the right quit buttons for your controller, including
  **Select + Start** on PS3 pads.

### Documentation
- README screenshots, made from a fictional demo library with generated artwork
  (`docs/make_screenshots.py`).
- A controller section and a per-controller button table.

## [0.1.1] — 2026-11-02

### Fixed
- No more crash on setups without RetroArch playlists. Insert Coin shows a **"No games found"**
  screen explaining what to do, and **B** exits.
- `--shot` no longer assumes specific playlists or games, so it works on any setup.

### Documentation
- MIT license.
- Full README: prerequisites, step-by-step installation, artwork, usage, files read and
  written, troubleshooting, uninstall.
- Contributing guide.

## [0.1.0] — 2026-11-02 · First release

A controller-driven, console-style game menu for RetroArch on Linux.

- **System carousel** with Favorites and Recently Played, built from your RetroArch playlists.
- **Game carousel** with box art, the game's snapshot blurred in the background and its title
  screen in a side panel; year and publisher from RetroArch's databases.
- **Favorites** with **Y**, shared with RetroArch's own favorites.
- **Jump by letter** with **LB / RB**.
- **Select + Start** quits a game back to the menu; clicking both sticks opens RetroArch's menu.
- **`sync_thumbnails.py`** fills in missing box art, snapshots and title screens from
  thumbnails.libretro.com.

[0.3.1]: https://github.com/Madmartigan1/insert-coin/releases/tag/v0.3.1
[0.3.0]: https://github.com/Madmartigan1/insert-coin/releases/tag/v0.3.0
[0.2.1]: https://github.com/Madmartigan1/insert-coin/releases/tag/v0.2.1
[0.2.0]: https://github.com/Madmartigan1/insert-coin/releases/tag/v0.2.0
[0.1.1]: https://github.com/Madmartigan1/insert-coin/releases/tag/v0.1.1
[0.1.0]: https://github.com/Madmartigan1/insert-coin/releases/tag/v0.1.0
