#!/usr/bin/env bash
# Builds Insert Coin's Windows installer: dist/Insert-Coin-<version>-Setup.exe (+ .sha256)
#
#   packaging/build-windows.sh            (Git Bash on Windows; needs Inno Setup 6)
#
# Inside it (installed per user, no administrator needed, in %LOCALAPPDATA%\Programs\Insert Coin):
#   - Python 3.12 from python-build-standalone (https://github.com/astral-sh/python-build-standalone,
#     Astral; Python itself is under the PSF license), the "stripped" build, trimmed of what Insert Coin doesn't use.
#     A real Python rather than one packed program (PyInstaller): Insert Coin starts its own Python again for games,
#     test starts and box-art downloads.
#   - pygame-ce (https://github.com/pygame-community/pygame-ce, LGPL 2.1) with the SDL libraries its wheel carries
#   - 7-Zip's stand-alone console program, 7za.exe (https://7-zip.org, Igor Pavlov; GNU LGPL), for .7z games; its
#     archive is unpacked with 7-Zip's own 7zr.exe
#   - Insert Coin (MIT), a Start menu entry, and insert-coin.cmd for the terminal (its folder goes on the user's PATH)
# The installer is made with Inno Setup (https://jrsoftware.org/isinfo.php, Jordan Russell and Martijn Laan; its
# own free license): packaging/insert-coin.iss.
# Emulator cores are NOT inside (several have non-commercial licenses): the setup downloads them.
#
# Every download is checked against the SHA-256 below and kept in ~/.cache/insert-coin-build, as for the AppImage
# (packaging/build-appimage.sh). Python's checksum is the one the project publishes (SHA256SUMS), pygame-ce's is
# PyPI's, and 7-Zip's are the ones GitHub lists for its release files.
set -euo pipefail

PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261124/cpython-3.12.16%2B20261124-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
PY_SHA="96694b50dcfde13d56e40346ddaa552a9cd650290e9b933cecf83c1d82226960"
PYGAME_URL="https://files.pythonhosted.org/packages/81/13/2bba0ebe563047ae9de68dc05656dc0bfa9394c60970548b06d2f2e106c5/pygame_ce-2.5.8-cp312-cp312-win_amd64.whl"
PYGAME_SHA="2cfe8afe1e7955780f0bd4f01d65f1b4903f561407052081cfcec31e80957c3c"
SEVENZIP_URL="https://github.com/ip7z/7zip/releases/download/26.06/7z2606-extra.7z"
SEVENZIP_SHA="396c180f12d2247c24b0b1fcd482c6fc2a2700f61211ffede1061dd971f5e104"
SEVENZR_URL="https://github.com/ip7z/7zip/releases/download/26.06/7zr.exe"
SEVENZR_SHA="e80db2dad715a6c5adabe292d31ed54e11f4e9b99ca349827b50573b175891bc"

REPO="$(cd "$(dirname "$0")/.." && pwd)"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/insert-coin-build"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/insertcoin/__init__.py")"
OUT="$REPO/dist/Insert-Coin-$VERSION-Setup.exe"
BUILD="$(mktemp -d "${TMPDIR:-/tmp}/insert-coin-windows.XXXXXX")"
trap 'rm -rf "$BUILD"' EXIT
APP="$BUILD/app"                                                    # what the installer puts in place

get() {   # get URL SHA256 -> path of the checked file in the cache
    local url="$1" sha="$2" file="$CACHE/$(basename "${1//%2B/+}")"
    mkdir -p "$CACHE"
    if [ ! -f "$file" ] || ! echo "$sha  $file" | sha256sum -c --quiet - 2>/dev/null; then
        echo "Downloading $(basename "$file")..." >&2
        curl -fL --retry 3 -o "$file.part" "$url"
        mv "$file.part" "$file"
    fi
    if ! echo "$sha  $file" | sha256sum -c --quiet -; then
        echo "Checksum mismatch for $(basename "$file"): not using it." >&2; rm -f "$file"; exit 1
    fi
    echo "$file"
}

iscc() {   # Inno Setup's compiler: $ISCC, or where its installer puts it (for everyone, or just this user)
    local c
    for c in "${ISCC:-}" "/c/Program Files (x86)/Inno Setup 6/ISCC.exe" "/c/Program Files/Inno Setup 6/ISCC.exe" \
             "$(cygpath -u "${LOCALAPPDATA:-C:/nowhere}")/Programs/Inno Setup 6/ISCC.exe"; do
        [ -n "$c" ] && [ -f "$c" ] && { echo "$c"; return; }
    done
    echo "Inno Setup 6 isn't installed (https://jrsoftware.org/isdl.php)" >&2; exit 1
}

echo "Insert Coin $VERSION"
ISCC_EXE="$(iscc)"
PY_TAR="$(get "$PY_URL" "$PY_SHA")"
PYGAME_WHL="$(get "$PYGAME_URL" "$PYGAME_SHA")"
SEVENZIP_7Z="$(get "$SEVENZIP_URL" "$SEVENZIP_SHA")"
SEVENZR="$(get "$SEVENZR_URL" "$SEVENZR_SHA")"

echo "Python..."
mkdir -p "$APP"
(cd "$APP" && tar -xzf "$(cygpath -u "$PY_TAR")" --force-local)    # -> python/
PY="$APP/python/python.exe"
"$PY" -m pip install --quiet --no-index --no-deps --disable-pip-version-check "$(cygpath -w "$PYGAME_WHL")"
LIB="$APP/python/Lib"
rm -rf "$LIB"/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3,pydoc_data,unittest/test} "$LIB"/site-packages/pip* \
       "$APP"/python/DLLs/{_tkinter.pyd,tcl86t.dll,tk86t.dll,_test*.pyd,_ctypes_test.pyd} \
       "$APP"/python/{tcl,include,libs,Scripts,share}
find "$APP/python" -name "__pycache__" -prune -exec rm -rf {} +

echo "7-Zip..."
mkdir -p "$APP/7-Zip" "$BUILD/7z"
"$SEVENZR" x -y -bd "-o$(cygpath -w "$BUILD/7z")" "$(cygpath -w "$SEVENZIP_7Z")" >/dev/null
cp "$BUILD/7z/x64/7za.exe" "$APP/7-Zip/"

echo "Insert Coin..."
SRC="$APP/insert-coin"
mkdir -p "$SRC/packaging"
cp -r "$REPO"/{insert_coin.py,engine.py,paths.py,sync_thumbnails.py,insertcoin,LICENSE,README.md,CHANGELOG.md} "$SRC/"
cp "$REPO"/packaging/{insert-coin.png,insert-coin-small.png} "$SRC/packaging/"
find "$SRC" -name "__pycache__" -prune -exec rm -rf {} +
# Compiled now, and never checked against the .py files: Python then writes nothing in the program's folder.
"$PY" -m compileall -q --invalidation-mode unchecked-hash "$(cygpath -w "$LIB")" "$(cygpath -w "$SRC")" >/dev/null
printf '%s\r\n' \
    '@echo off' \
    'rem Insert Coin in a terminal: insert-coin --help lists what it does. (The Start menu entry runs it without one.)' \
    'setlocal' \
    'set PYTHONUTF8=1' \
    'set PYTHONNOUSERSITE=1' \
    'set PYTHONHOME=' \
    'set PYTHONPATH=' \
    '"%~dp0python\python.exe" "%~dp0insert-coin\insert_coin.py" %*' > "$APP/insert-coin.cmd"

echo "Icon..."                                                       # the coin, at the sizes Windows shows (a plainer one up to 32)
"$PY" - "$(cygpath -w "$REPO/packaging/insert-coin.png")" "$(cygpath -w "$REPO/packaging/insert-coin-small.png")" \
    "$(cygpath -w "$APP/insert-coin.ico")" <<'PY'
import io, os, struct, sys
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame
large, small = pygame.image.load(sys.argv[1]), pygame.image.load(sys.argv[2])
pngs = []
for n in (16, 24, 32, 48, 64, 256):
    src = small if n <= 32 else large
    b = io.BytesIO(); pygame.image.save(pygame.transform.smoothscale(src, (n, n)), b, "icon.png"); pngs.append((n, b.getvalue()))
head, data, at = struct.pack("<HHH", 0, 1, len(pngs)), b"", 6 + 16 * len(pngs)
for n, png in pngs:
    head += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(png), at + len(data)); data += png
open(sys.argv[3], "wb").write(head + data)
PY

echo "Licenses..."
L="$APP/licenses"; mkdir -p "$L/python" "$L/pygame-ce" "$L/7-zip" "$L/insert-coin"
cp "$APP/python/LICENSE.txt" "$L/python/"
find "$LIB/site-packages" -path "*pygame_ce-*.dist-info*" -iname "*licen*" -exec cp {} "$L/pygame-ce/" \;
cp "$BUILD/7z/License.txt" "$BUILD/7z/readme.txt" "$L/7-zip/"
cp "$REPO/LICENSE" "$L/insert-coin/"

echo "Installer..."
NUMERIC="$(echo "$VERSION" | sed 's/[^0-9.].*//')"                  # 1.2.0-rc.1 -> 1.2.0 (Windows' file version)
mkdir -p "$REPO/dist"
"$ISCC_EXE" -Q "-DAppVersion=$VERSION" "-DNumericVersion=$NUMERIC" "-DPayload=$(cygpath -w "$APP")" \
    "-O$(cygpath -w "$REPO/dist")" "-FInsert-Coin-$VERSION-Setup" "$(cygpath -w "$REPO/packaging/insert-coin.iss")"
(cd "$REPO/dist" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256")
echo "Built $OUT ($(du -h "$OUT" | cut -f1))"
