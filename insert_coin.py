#!/usr/bin/env python3
"""Insert Coin - a console-style game player for Linux, made for the controller.

It finds your games, keeps its own library, box art, favorites and history, and
plays them in its built-in player (engine.py). RetroArch is optional: when it is
installed, its playlists can be the library and its player can run the games
(B menu > Player / Library).

Controls (Xbox-style pad; keyboard in brackets)
  D-pad / left stick  move            [arrows]
  A                   open / play     [Enter]
  B                   back            [Backspace / Esc]
  Y                   toggle favorite [F]
  X                   versions of a game [V]
  LB / RB             previous / next letter   [PageUp / PageDown]
  Menu sounds can be switched off in the B menu (saved in ~/.config/insert-coin/settings.json).
  In a game: Select+Start opens the game menu (Resume / Quit game, or RetroArch's Quick Menu).
  Browser and Flash games (~/.config/insert-coin/browser_games.json): Select+Start returns here.

Options: --windowed   run in a window (for testing)
         --shot DIR   render sample screens to PNG files and exit (no display needed)
         --bios       check the BIOS files (and give Insert Coin its own BIOS folder, copied from RetroArch's)
         --copy-art   copy RetroArch's box art into Insert Coin's own art folder, and check every picture
         --cores      copy the built-in player's emulator cores into Insert Coin's own folder
         --scan       look through your game folders and report games not listed yet (changes nothing)
         --scan --add test-start the games found and add those that start to Insert Coin's library
         --scan --add --retry  the same, giving games left out for a black screen more starts
         --help, -h   list the options (an unknown option is refused; it never opens the app)
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)                    # also when loaded with runpy (docs/make_screenshots.py)
if __name__ == "__main__":
    from paths import utf8_mode; utf8_mode()                         # Windows: in UTF-8, as on Linux

from insertcoin import __version__
# Every name the app defines stays reachable as insert_coin.<name>, as before the code moved into insertcoin/
from insertcoin.logs import *  # noqa: F401,F403
from insertcoin.systems import *  # noqa: F401,F403
from insertcoin.cores import *  # noqa: F401,F403
from insertcoin.controllers import *  # noqa: F401,F403
from insertcoin.names import *  # noqa: F401,F403
from insertcoin.retroarch import *  # noqa: F401,F403
from insertcoin.ownlib import *  # noqa: F401,F403
from insertcoin.games import *  # noqa: F401,F403
from insertcoin.web import *  # noqa: F401,F403
from insertcoin.flashinput import *  # noqa: F401,F403
from insertcoin.library import *  # noqa: F401,F403
from insertcoin.meta import *  # noqa: F401,F403
from insertcoin.media import *  # noqa: F401,F403
from insertcoin.settings import *  # noqa: F401,F403
from insertcoin.draw import *  # noqa: F401,F403
from insertcoin.pads import *  # noqa: F401,F403
from insertcoin.launch import *  # noqa: F401,F403
from insertcoin.screens import *  # noqa: F401,F403
from insertcoin.meta import _rdb_load  # noqa: F401
from insertcoin.app import App, main  # noqa: F401

if __name__ == "__main__":
    main()
