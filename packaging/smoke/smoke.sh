#!/usr/bin/env bash
# Release smoke test: what a stranger does with a fresh copy of the AppImage, on a machine that has never seen
# Insert Coin. Everything happens in a throwaway home folder; the only game is the colour-screen test program
# made by make_test_rom.py. Needs the network (game databases and emulators come from the libretro buildbot).
#
# Usage: packaging/smoke/smoke.sh Insert-Coin-X.Y.Z-x86_64.AppImage
set -euo pipefail
APP="$(realpath "$1")"; HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"; export HOME="$WORK/home"; mkdir -p "$HOME"
unset XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME XDG_STATE_HOME INSERT_COIN_CONFIG INSERT_COIN_SAVES
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
export APPIMAGE_EXTRACT_AND_RUN=1                    # no FUSE needed (CI machines often have none)
GAME="$HOME/Games/NES/Insert Coin Smoke Test.nes"
mkdir -p "$(dirname "$GAME")"; python3 "$HERE/make_test_rom.py" "$GAME"
ic() { "$APP" "$@"; }
pass=0; fail() { echo "FAILED: $*" >&2; exit 1; }
ok() { echo "ok  $*"; pass=$((pass + 1)); }

echo "== $(basename "$APP") in $HOME"
v="$(ic --version)"; [[ "$v" =~ ^Insert\ Coin\ [0-9]+\.[0-9]+\.[0-9]+ ]] || fail "--version said: $v"; ok "--version: $v"
ic --help | grep -q -- "--options" || fail "--help doesn't list --options"; ok "--help"
if ic --no-such-option 2>/dev/null; then fail "an unknown option was accepted"; fi; ok "unknown options refused"

echo "== insert-coin --setup ~/Games"
ic --setup "$HOME/Games" </dev/null | tr "\r" "\n" | tee "$WORK/setup.log" | grep -v "^  "
grep -q "^ok  Game databases" "$WORK/setup.log" || fail "the game databases weren't fetched"; ok "game databases"
grep -Eq "^ok  Emulator cores: [0-9]+ ready$" "$WORK/setup.log" || fail "not every emulator was installed"; ok "$(grep -o "Emulator cores: [0-9]* ready" "$WORK/setup.log")"
LIB="$HOME/.local/share/insert-coin/library.json"
python3 - "$LIB" "$GAME" <<'PY' || fail "the test game isn't in the library (its test start failed?)"
import json, sys
lib, game = sys.argv[1:]
games = [g for s in json.load(open(lib))["systems"] for g in s.get("games", [])]
sys.exit(0 if any(g["path"] == game for g in games) else 1)
PY
ok "the test game was test-started (screen lit) and added"

echo "== after the setup"
ic --scan | tee "$WORK/scan.log" | tail -3
grep -Eq "^NES +1 " "$WORK/scan.log" || fail "--scan doesn't list the game"; ok "--scan"
ic --options | grep -q "mesen" || fail "--options doesn't list the emulators"; ok "--options"
ic --options mesen | grep -q "mesen_region = " || fail "--options mesen shows no settings"; ok "--options mesen"
ic --options mesen mesen_region=PAL | grep -q "mesen_region = PAL" || fail "a setting couldn't be changed"; ok "--options change"
ic --log >/dev/null || fail "--log failed"; ok "--log"
echo "== all $pass checks passed"
rm -rf "$WORK"
