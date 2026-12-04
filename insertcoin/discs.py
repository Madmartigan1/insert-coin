"""Disc games (PlayStation, PlayStation 2): rips as .cue + .bin, .iso, .chd, and disc lists (.m3u).

- A .cue sheet names the image file(s) holding the disc's tracks; those files are parts of the game, not games.
- The disc says which game it is: its ISO 9660 volume carries the system ("PLAYSTATION") and SYSTEM.CNF names the
  boot file, which is the game's ID (BOOT = cdrom:\\SLUS_012.34;1 -> SLUS-01234; a PlayStation 2 disc says
  BOOT2 = cdrom0:\\SLUS_299.99;1 instead, which is how the two are told apart). The ID finds a game the database
  lists under another pressing (a "Rev 1" or a reprint) whose checksum differs; the checksum of the first track's
  file is tried first, since it names the exact pressing.
- A game on several discs ("Game (Disc 1)", "Game (Disc 2)" in one folder) becomes one game: Insert Coin writes a
  disc list (.m3u, one disc per line) in its own folder (DISC_LISTS), never in the game folders. A disc list the
  player made is used as it is. Both discs then share one memory card, named after the list.

Sources: the cue sheet format (CDRWIN), the raw CD sector layout (ECMA-130: 2,352-byte sectors, Mode 1 data at
byte 16, Mode 2 Form 1 at byte 24), ISO 9660 (ECMA-119: the primary volume descriptor at sector 16, directory
records) and the PlayStation's SYSTEM.CNF, as documented publicly (e.g. the psx-spx "CDROM File Formats" pages,
https://psx-spx.consoledev.net). The .m3u disc list is the libretro convention
(https://docs.libretro.com/library/pcsx_rearmed/). No code was copied."""
import os, re, zlib
from paths import APPDIR

PS1 = "Sony - PlayStation"
PS2 = "Sony - PlayStation 2"
DISC_LISTS = f"{APPDIR}/discs"                                         # the disc lists Insert Coin writes
DISC_TAG = re.compile(r"\s*\((?:Disc|CD)\s*(\d+)(?:\s*of\s*\d+)?\)", re.I)
SERIAL = re.compile(r"([A-Z]{4})[_-]?(\d{3})\.?(\d{2})")
# a track's mode -> (bytes per sector, where its 2,048 bytes of data start)
MODES = {"MODE1/2048": (2048, 0), "MODE1/2352": (2352, 16), "MODE2/2352": (2352, 24), "MODE2/2336": (2336, 8)}


class DiscError(OSError):
    pass


def disc_number(name):
    """The disc number in a name ("Game (Disc 2)" -> 2), or None."""
    m = DISC_TAG.search(name or "")
    return int(m.group(1)) if m else None


def without_disc(name):
    """The name without its disc number: "Game (USA) (Disc 1)" -> "Game (USA)"."""
    return re.sub(r"\s{2,}", " ", DISC_TAG.sub("", name or "")).strip()


def cue_tracks(path):
    """[(image file, mode of its first track)] from a .cue sheet, files in the order the sheet names them."""
    out, folder = [], os.path.dirname(path)
    try:
        with open(path, encoding="utf-8", errors="replace") as f: lines = f.read().splitlines()
    except OSError as e:
        raise DiscError(f"can't read the cue sheet: {e}") from e
    for ln in lines:
        m = re.match(r'\s*FILE\s+(?:"([^"]+)"|(\S+))', ln, re.I)
        if m: out.append([os.path.join(folder, m.group(1) or m.group(2)), None]); continue
        m = re.match(r"\s*TRACK\s+\d+\s+(\S+)", ln, re.I)
        if m and out and out[-1][1] is None: out[-1][1] = m.group(1).upper()
    if not out: raise DiscError("the cue sheet names no image file")
    for p, _ in out:
        if not os.path.isfile(p): raise DiscError(f"the cue sheet's file is missing: {os.path.basename(p)}")
    return [tuple(t) for t in out]


def checksum(path):
    crc = 0
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""): crc = zlib.crc32(block, crc)
    return f"{crc & 0xffffffff:08x}"


def disc_id(image, mode):
    """(system, game ID) read from a disc image's file system: (PS1, "SLUS-01234") or (PS2, "SLUS-29999"), (PS1, None)
    for a PlayStation disc without a SYSTEM.CNF (some early games), (None, None) when it isn't a PlayStation disc."""
    size, at = MODES.get(mode or "", (2352, 24) if os.path.getsize(image) % 2352 == 0 else (2048, 0))
    try:
        with open(image, "rb") as f:
            def sector(n):
                f.seek(n * size + at); return f.read(2048)
            pvd = sector(16)
            if pvd[1:6] != b"CD001" or b"PLAYSTATION" not in pvd[8:40]: return None, None
            root = pvd[156:190]
            lba, length = int.from_bytes(root[2:6], "little"), int.from_bytes(root[10:14], "little")
            for n in range(lba, lba + max(1, (length + 2047) // 2048)):
                d, i = sector(n), 0
                while i < len(d) and d[i]:
                    name = d[i + 33:i + 33 + d[i + 32]].decode("ascii", "replace").upper()
                    if name.startswith("SYSTEM.CNF"):
                        cnf = sector(int.from_bytes(d[i + 2:i + 6], "little")).split(b"\0")[0].decode("ascii", "replace")
                        m = re.search(r"BOOT(2?)\s*=\s*\S*?([^\\:/]+?)(?:;\d+)?\s*$", cnf, re.I | re.M)
                        s = SERIAL.search((m.group(2) if m else "").upper())
                        return (PS2 if m and m.group(1) else PS1), (f"{s.group(1)}-{s.group(2)}{s.group(3)}" if s else None)
                    i += d[i]
            return PS1, None
    except OSError:
        return None, None


def read_cue(path):
    """What the scanner keeps about a .cue rip: the checksum of its first file, the system and game ID on the disc,
    and the files it is made of. May raise DiscError."""
    tracks = cue_tracks(path)
    first, mode = tracks[0]
    system, serial = disc_id(first, mode)
    return {"crc": checksum(first), "system": system, "serial": serial, "parts": [p for p, _ in tracks]}


def read_iso(path):
    """What the scanner keeps about an .iso (2,048-byte sectors; PlayStation 2 DVD games come this way): the system
    and game ID on the disc. No checksum: a DVD image is gigabytes, and the ID finds the game."""
    system, serial = disc_id(path, "MODE1/2048")
    return {"crc": None, "system": system, "serial": serial}


def m3u_entries(path):
    """The discs a disc list names (lines that aren't comments), as full paths."""
    folder, out = os.path.dirname(path), []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f.read().splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("#"): out.append(os.path.normpath(os.path.join(folder, ln)))
    return out


def read_m3u(path, read=None):
    """A disc list the player made: known by its first disc; every disc it names (and their files) are parts of it."""
    discs = m3u_entries(path)
    if not discs: raise DiscError("the disc list names no disc")
    for d in discs:
        if not os.path.isfile(d): raise DiscError(f"the disc list's disc is missing: {os.path.basename(d)}")
    parts = list(discs)
    info = {"crc": None, "system": None, "serial": None}
    for i, d in enumerate(discs):
        if d.lower().endswith(".cue"):
            c = (read or read_cue)(d)
            parts += c.get("parts", [])
            if i == 0: info.update(crc=c.get("crc"), system=c.get("system"), serial=c.get("serial"))
    return dict(info, parts=parts)


def list_name(label):
    """A file name for a disc list, from the game's name (it also names the game's memory card)."""
    return re.sub(r'[/\\:*?"<>|\0]', "_", label).strip(" .") or "Disc game"


def write_list(label, discs, folder=None):
    """Write (or keep) Insert Coin's disc list for a game; returns its path. Only rewritten when the discs change,
    so a game already tested isn't tested again."""
    folder = folder or DISC_LISTS
    os.makedirs(folder, exist_ok=True)
    p = os.path.join(folder, list_name(label) + ".m3u")
    text = "".join(d + "\n" for d in discs)
    try:
        with open(p, encoding="utf-8") as f:
            if f.read() == text: return p
    except OSError:
        pass
    with open(p + ".tmp", "w", encoding="utf-8") as f: f.write(text)
    os.replace(p + ".tmp", p)
    return p
