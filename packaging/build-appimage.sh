#!/usr/bin/env bash
# Builds Insert Coin as one AppImage: dist/Insert-Coin-<version>-x86_64.AppImage
#
#   packaging/build-appimage.sh
#
# Inside it:
#   - Python 3.12 from python-build-standalone (https://github.com/astral-sh/python-build-standalone,
#     Astral; Python itself is under the PSF license), the "stripped" build, trimmed of what Insert Coin doesn't use
#   - pygame-ce (https://github.com/pygame-community/pygame-ce, LGPL 2.1) with the SDL libraries its wheel carries
#   - 7-Zip's own Linux program, 7zz (https://7-zip.org, Igor Pavlov; LGPL 2.1 + unRAR restriction), for .7z games
#   - Insert Coin (MIT)
# Built with appimagetool (https://github.com/AppImage/appimagetool, MIT), whose runtime needs no libfuse2.
# Emulator cores are NOT inside (several have non-commercial licenses): the setup downloads them.
#
# Every download is checked against the SHA-256 below and kept in ~/.cache/insert-coin-build, so a rebuild needs
# no network. To move to a newer version, change its URL and checksum together. Python's checksum is the one the
# project publishes (SHA256SUMS); 7-Zip and appimagetool publish none, so theirs were taken when first downloaded.
set -euo pipefail

PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261124/cpython-3.12.16%2B20261124-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
PY_SHA="7e1adaea26c959d13aa1120be1ae62a1ea1bb52adcb382679fffe9217e22adff"
PYGAME_URL="https://files.pythonhosted.org/packages/1e/07/e139faa8911d48991e161e356e652be2a642303f3baf6a57c7ba4a1f0f49/pygame_ce-2.5.8-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl"
PYGAME_SHA="bf9c8b4376077efec6ae31443172ae98545f278d0e4426852e81c28ab1f5d7c2"
SEVENZIP_URL="https://github.com/ip7z/7zip/releases/download/26.06/7z2606-linux-x64.tar.xz"
SEVENZIP_SHA="2b539cf067b2ad48e1baa5093dbaa8818b73542d1222a0ffde9dc5f2922ea62e"
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
TOOL_SHA="e8c1169c4af66c3184d7ee110713d4be04befe671fa358e2c1591ee840553b03"

REPO="$(cd "$(dirname "$0")/.." && pwd)"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/insert-coin-build"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/insertcoin/__init__.py")"
OUT="$REPO/dist/Insert-Coin-$VERSION-x86_64.AppImage"
BUILD="$(mktemp -d "${TMPDIR:-/tmp}/insert-coin-appimage.XXXXXX")"
trap 'rm -rf "$BUILD"' EXIT
APP="$BUILD/AppDir"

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

echo "Insert Coin $VERSION"
PY_TAR="$(get "$PY_URL" "$PY_SHA")"
PYGAME_WHL="$(get "$PYGAME_URL" "$PYGAME_SHA")"
SEVENZIP_TAR="$(get "$SEVENZIP_URL" "$SEVENZIP_SHA")"
TOOL="$(get "$TOOL_URL" "$TOOL_SHA")"; chmod +x "$TOOL"

echo "Python..."
mkdir -p "$APP/usr"
tar -xzf "$PY_TAR" -C "$APP/usr"                                   # -> usr/python
PY="$APP/usr/python/bin/python3"
"$PY" -m pip install --quiet --no-index --no-deps --disable-pip-version-check "$PYGAME_WHL"
LIB="$APP/usr/python/lib/python3.12"
rm -rf "$LIB"/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3,pydoc_data,unittest/test} \
       "$LIB"/site-packages/pip* "$LIB"/lib-dynload/_tkinter* \
       "$APP"/usr/python/lib/{libtcl,libtk,tcl,tk,itcl,thread}* "$APP"/usr/python/{include,share} \
       "$APP"/usr/python/bin/{idle3*,pydoc3*,pip*,2to3*}
find "$APP/usr/python" -name "__pycache__" -prune -exec rm -rf {} +

echo "7-Zip..."
mkdir -p "$APP/usr/bin" "$BUILD/7z"
tar -xJf "$SEVENZIP_TAR" -C "$BUILD/7z"
install -m 755 "$BUILD/7z/7zz" "$APP/usr/bin/7zz"

echo "Insert Coin..."
SRC="$APP/usr/share/insert-coin"
mkdir -p "$SRC/packaging"
cp -r "$REPO"/{insert_coin.py,engine.py,paths.py,sync_thumbnails.py,insertcoin,LICENSE,README.md,CHANGELOG.md} "$SRC/"
cp "$REPO"/packaging/{insert-coin.png,insert-coin-small.png} "$SRC/packaging/"
find "$SRC" -name "__pycache__" -prune -exec rm -rf {} +
"$PY" -m compileall -q "$APP/usr/python/lib" "$SRC" >/dev/null       # the AppImage is read-only: compile now

echo "Licenses..."
L="$APP/usr/share/licenses"; mkdir -p "$L/python" "$L/pygame-ce" "$L/7-zip" "$L/insert-coin"
cp "$LIB/LICENSE.txt" "$L/python/" 2>/dev/null || find "$APP/usr/python" -maxdepth 3 -iname "LICENSE*" -exec cp {} "$L/python/" \;
find "$LIB/site-packages" -path "*pygame_ce-*.dist-info*" -iname "*licen*" -exec cp {} "$L/pygame-ce/" \;
cp "$BUILD/7z/License.txt" "$L/7-zip/"
cp "$REPO/LICENSE" "$L/insert-coin/"

echo "AppImage..."
cat > "$APP/AppRun" <<'EOF'
#!/bin/sh
# Insert Coin's AppImage: its own Python and 7-Zip, the rest from the computer (graphics drivers, sound, pads).
HERE="$(dirname "$(readlink -f "$0")")"
export PATH="$HERE/usr/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH
exec "$HERE/usr/python/bin/python3" "$HERE/usr/share/insert-coin/insert_coin.py" "$@"
EOF
chmod +x "$APP/AppRun"
cat > "$APP/insert-coin.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Insert Coin
Comment=Browse and play your retro games with a controller
Exec=insert-coin
Icon=insert-coin
Terminal=false
Categories=Game;
StartupWMClass=insert-coin
EOF
cp "$REPO/packaging/insert-coin.png" "$APP/insert-coin.png"
ln -s insert-coin.png "$APP/.DirIcon"

mkdir -p "$REPO/dist"
ARCH=x86_64 "$TOOL" --appimage-extract-and-run --no-appstream "$APP" "$OUT" >"$BUILD/appimagetool.log" 2>&1 \
    || { cat "$BUILD/appimagetool.log"; exit 1; }
echo "Built $OUT ($(du -h "$OUT" | cut -f1))"
