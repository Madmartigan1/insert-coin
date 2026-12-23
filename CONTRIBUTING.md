# Contributing to Insert Coin

Thanks for your interest! Insert Coin is a small hobby project, and bug reports, ideas and
pull requests are all welcome.

## Ground rules

- **Never share games, BIOS files or links to them** — not in issues, pull requests,
  screenshots or comments. Such posts will be removed.
- Be kind and constructive. Assume good intentions.
- Insert Coin **stands on its own**: every feature has to work on a computer without RetroArch. The
  emulation itself stays in the libretro cores; Insert Coin doesn't emulate anything.
- **RetroArch is optional, and respected**: when a user has RetroArch, features should work *with* their
  setup (playlists, cores, core options, remaps, saves) and never break it or change it behind their back.

## Reporting a bug

Open an issue and include:

1. **What happened** and **what you expected**.
2. **Steps to reproduce**, as precisely as you can.
3. **Your setup**:
   - The Insert Coin version (`insert-coin --version`), and whether you use the AppImage
     or run it from the source code
   - Linux distribution and version, desktop environment, X11 or Wayland
   - `retroarch --version`, if you use RetroArch
   - From the source code only: Python version (`python3 --version`) and pygame-ce version
     (`~/.local/share/insert-coin/venv/bin/python -c "import pygame; print(pygame.version.ver)"`)
   - Controller model, if input is involved
4. **Logs**: `insert-coin --log` prints the end of `~/.local/state/insert-coin/insert-coin.log` and the last
   game's errors (from `engine-last.log` or `retroarch-last.log` beside it). They list your game names and paths, so trim anything you'd rather not share.
5. For game-launch problems: the **system**, the **game's playlist label**, and the **core** —
   and, if you have RetroArch, whether the game works when started from RetroArch directly.

## Suggesting a feature

Open an issue describing the problem it solves and how it should feel with a controller in hand.
Mock-ups or sketches are very welcome.

## Development setup

```bash
git clone https://github.com/Madmartigan1/insert-coin.git
cd insert-coin
python3 -m venv .venv
.venv/bin/pip install pygame-ce
```

On Windows (PowerShell), the same with `py -m venv .venv` and `.venv\Scripts\pip install pygame-ce`; use
`.venv\Scripts\python` wherever this page says `.venv/bin/python`. The tests run the same way there; 7-Zip
from [7-zip.org](https://www.7-zip.org/) lets the `.7z` tests run instead of being skipped.

Run it in a window while developing:

```bash
.venv/bin/python insert_coin.py --windowed
```

With RetroArch installed, Insert Coin reads your real RetroArch setup in `~/.config/retroarch`. Without it,
Insert Coin opens its setup and asks for a folder with games; a folder with a few games is enough. To try the
no-RetroArch route on a computer that has RetroArch, use a throwaway home folder:
`HOME=/tmp/ic-test .venv/bin/python insert_coin.py --windowed`.

### Checking your changes without a display

`--shot` renders the main screens to PNG files without opening a window — handy for checking
layout changes, and in headless environments:

```bash
.venv/bin/python insert_coin.py --shot /tmp/insert-coin-shots
```

Please look at the screenshots before submitting UI changes, and attach before/after images to
your pull request.

### Running the tests

The tests check the rules that are easy to break without noticing: hiding copies and choosing
which version leads, names and A–Z sorting, the core table, favorites and history files, the
Flash button setup, and picture loading. They use only the standard library's `unittest`, run in
a second or two, and need no RetroArch, controller or display:

```bash
.venv/bin/python -m unittest discover -s tests
```

Every test runs in a temporary home folder with a small made-up library (`tests/support.py`), so
your real RetroArch setup is never read or changed. Keep it that way: tests use fictional games
only, never names from a real collection.

### Testing game launches safely

Launching a game starts the real RetroArch with your real configuration, saves and history.
To experiment without touching them, test with a throwaway RetroArch config
(`retroarch --config=/path/to/test.cfg`) that points its save, state and system directories
somewhere temporary.

### Building the AppImage

```bash
packaging/build-appimage.sh
```

builds `dist/Insert-Coin-<version>-x86_64.AppImage` (about 40 MB, in under a minute): a standalone Python,
pygame-ce, 7-Zip's `7zz` and Insert Coin, packed with appimagetool. Each download is pinned by its SHA-256 in
the script and cached in `~/.cache/insert-coin-build`, so rebuilding needs no network. Never put emulator cores,
games, BIOS files or box art in it. Try a build in a throwaway home folder before sharing it:

```bash
mkdir -p /tmp/ic-home && HOME=/tmp/ic-home dist/Insert-Coin-*-x86_64.AppImage --setup ~/Games
```

The icon comes in two versions: `packaging/insert-coin.png` for the big sizes (made with Google's Gemini) and
`packaging/insert-coin-small.png` for 32 pixels and below and the taskbar (drawn by `packaging/make_icon.py`).

### Building the Windows installer

In Git Bash on Windows, with [Inno Setup 6](https://jrsoftware.org/isdl.php) installed:

```bash
packaging/build-windows.sh
```

builds `dist/Insert-Coin-<version>-Setup.exe` (about 20 MB, in about a minute): a standalone Python (a real one,
not a packed program, because Insert Coin starts its own Python again for games and test starts), pygame-ce,
7-Zip's `7za.exe` and Insert Coin, made into a per-user installer by `packaging/insert-coin.iss`. Downloads are
pinned and cached as for the AppImage. Try it with the smoke test below: it installs into a throwaway folder,
uses a throwaway profile and uninstalls again.

### Making a release

Set `__version__` in `insertcoin/__init__.py`, give `CHANGELOG.md` a `## [X.Y.Z]` section, commit, then push an
annotated tag `vX.Y.Z`. **Release** (`.github/workflows/release.yml`) builds the AppImage and the Windows
installer, smoke-tests each on a fresh machine, and only then publishes the GitHub Release with both files and
their `.sha256`, the CHANGELOG section as its notes (a version with `-`, like `1.2.0-rc.1`, becomes a
pre-release). GitHub adds the source code to every release. *Actions → Release → Run workflow* builds and tests
both without publishing.

### Automatic checks on GitHub

- **Tests** (`.github/workflows/tests.yml`) run the whole test suite on every push and pull request, on Linux and
  on Windows.
- **Release** (above): both smoke tests before anything is published. `packaging/smoke/smoke-windows.ps1` is the
  Windows one: silent install, `--version`, `--help`, `--setup` in a throwaway profile, the test game added,
  `--scan`, `--options`, `--log`, start on login, then a silent uninstall that must keep the player's files and
  take its folder off PATH again.
- **Release smoke test** (`.github/workflows/release-smoke-test.yml`) runs when a release is published by hand: a fresh
  Ubuntu machine downloads the release's AppImage, checks its SHA-256, and runs `packaging/smoke/smoke.sh`,
  which does what a new player does in a throwaway home folder: `--version`, `--help`, `--setup` (game
  databases and all 15 emulators from the libretro buildbot), then checks that the test game was test-started
  and added, and that `--scan`, `--options` and `--log` work. The only game is a tiny colour-screen NES program
  written for this test by `packaging/smoke/make_test_rom.py`, so no game from anywhere is involved. Run it
  yourself with `packaging/smoke/smoke.sh dist/Insert-Coin-*-x86_64.AppImage` (it needs the network), or start
  it on GitHub for any release under *Actions → Release smoke test → Run workflow*.

## Code guidelines

- **Small modules, few dependencies.** `insert_coin.py` starts the app; the code lives in the
  `insertcoin/` package, one module per job (listed in `insertcoin/__init__.py`): the library,
  the screens, controllers, launching games, browser games and so on. `engine.py` is the built-in
  player. Every file and folder they use is defined once in `paths.py`. The only third-party
  dependency is pygame-ce. `sync_thumbnails.py` uses only the Python standard library.
  Please discuss before adding dependencies.
- **Python 3.10+**, standard library first.
- **Never block the main loop.** Disk and network work (images, databases) goes on background
  threads; the menu should stay at 60 fps while scrolling.
- **Controller first.** Every feature must be usable with a controller alone; keyboard support
  is a bonus.
- **Don't write to RetroArch's files while RetroArch is running**, and write them atomically
  (write a temporary file, then `os.replace`).
- **Never overwrite user data** — saves, favorites, playlists or artwork — without being asked.
- Follow the style of the surrounding code; keep functions small and names descriptive.

## Pull requests

1. Fork the repository and create a branch: `git checkout -b fix/short-description`.
2. Make focused commits with clear messages (what changed and why).
3. Make sure the tests pass (`.venv/bin/python -m unittest discover -s tests`), both scripts
   still start (`python3 -m compileall -q insert_coin.py engine.py paths.py insertcoin`), and
   render the screenshots with `--shot`.
4. Update the docs if you change controls, options, requirements or files written: `docs/GUIDE.md` is the
   full reference; `README.md` is the short guide for players (keep it short: link to the guide for details).
5. **Credit other people's work.** If your change uses, follows or adapts code, data, formats or
   ideas from another project, name the project, its authors and its license in the file's header
   comment and in the [Credits](README.md#credits) section of the README. Don't copy code whose
   license doesn't allow it in an MIT project.
6. Open a pull request describing the change, how you tested it, and screenshots for UI changes.

## Versioning

Insert Coin uses [semantic versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.
Before 1.0, minor versions (0.2, 0.3, …) may add features and change behaviour;
patch versions (0.1.1, …) are fixes only. The version lives in `__version__` in `insertcoin/__init__.py`.
Every release gets an entry in [CHANGELOG.md](CHANGELOG.md).

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
