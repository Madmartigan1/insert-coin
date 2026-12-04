"""Disc games: .cue rips, game IDs read from the disc, several discs as one game, disc lists (discs.py, scanner)."""
import os, shutil, unittest, zlib
import support as S
from insertcoin import discs, scanner

PS1, PS2 = "Sony - PlayStation", "Sony - PlayStation 2"
ROOT = f"{S.TMP}/disc-roms"


def crc(data): return f"{zlib.crc32(data) & 0xffffffff:08x}"


def disc_image(boot, filler=b"", ps2=False, raw=True):
    """A tiny PlayStation disc as a raw image (2,352-byte Mode 2 sectors, data at byte 24): the volume descriptor at
    sector 16 says PLAYSTATION, the root folder (sector 18) holds SYSTEM.CNF (sector 19), which names the boot file."""
    def sector(data):
        if not raw: return bytes(data).ljust(2048, b"\0")             # an .iso: 2,048-byte sectors, data only
        s = bytearray(2352); s[0:12] = b"\0" + b"\xff" * 10 + b"\0"; s[15] = 2; s[24:24 + len(data)] = data
        return bytes(s)
    pvd = bytearray(2048); pvd[0] = 1; pvd[1:6] = b"CD001"; pvd[8:40] = b"PLAYSTATION".ljust(32)
    pvd[156] = 34; pvd[158:162] = (18).to_bytes(4, "little"); pvd[166:170] = (2048).to_bytes(4, "little")
    name = b"SYSTEM.CNF;1"
    rec = bytearray(33 + len(name)); rec[0] = len(rec); rec[2:6] = (19).to_bytes(4, "little"); rec[32] = len(name)
    rec[33:] = name
    cnf = (f"BOOT2 = cdrom0:\\{boot};1\r\nVER = 1.00\r\nVMODE = NTSC\r\n" if ps2 else f"BOOT = cdrom:\\{boot};1\r\nTCB = 4\r\n").encode()
    out = [sector(b"")] * 16 + [sector(bytes(pvd)), sector(b""), sector(bytes(rec)), sector(cnf + filler)]
    return b"".join(out)


def rip(rel, boot, filler=b"", ps2=False):
    """A .bin + .cue rip, as cdrdao and toc2cue make it; returns (cue path, the image's bytes)."""
    folder = os.path.join(ROOT, os.path.dirname(rel)); os.makedirs(folder, exist_ok=True)
    base = os.path.basename(rel); data = disc_image(boot, filler, ps2)
    with open(os.path.join(folder, base + ".bin"), "wb") as f: f.write(data)
    cue = os.path.join(folder, base + ".cue")
    with open(cue, "w") as f: f.write(f'FILE "{base}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
    return cue, data


class Discs(unittest.TestCase):
    def setUp(self):
        S.sample_library()
        shutil.rmtree(ROOT, ignore_errors=True); shutil.rmtree(discs.DISC_LISTS, ignore_errors=True)
        self.star, star = rip("ps1/star pilot", "SLUS_123.45", b"star")
        self.d1, one = rip("ps1/comet dash (Disc 1)", "SLUS_299.99", b"comet 1")
        self.d2, _ = rip("ps1/comet dash (Disc 2)", "SLUS_200.02", b"comet 2")
        self.dbs = ({crc(star): [(PS1, "Star Pilot (USA)")], crc(one): [(PS1, "Comet Dash (USA) (Disc 1)")],
                     "serial:SLUS-20002": [(PS1, "Comet Dash (USA) (Disc 2) (Rev 1)")],
                     "serial:SLUS-30003": [(PS1, "Wavebreaker (USA)")]}, {})

    def scan(self, listed=()):
        return scanner.scan(roots=[ROOT], dbs=self.dbs, listed=list(listed))

    def new(self, r):
        return {x["path"]: x["name"] for x in r["systems"].get(PS1, scanner._empty())["new"]}

    def test_the_disc_names_its_system_and_game(self):
        self.assertEqual(discs.disc_id(self.star[:-4] + ".bin", "MODE2/2352"), (PS1, "SLUS-12345"))
        c = discs.read_cue(self.star)
        self.assertEqual((c["system"], c["serial"], c["parts"]), (PS1, "SLUS-12345", [self.star[:-4] + ".bin"]))

    def test_a_rip_is_one_game_and_its_bin_is_not(self):
        r = self.scan()
        self.assertEqual(self.new(r).get(self.star), "Star Pilot (USA)")             # by its checksum
        self.assertNotIn(".bin", str(r["systems"]) + str(r["unknown"]))             # the track file isn't a game
        self.assertEqual(r["unreadable"], [])

    def test_known_by_the_id_on_the_disc_when_the_checksum_is_not(self):
        cue, _ = rip("ps1/wavebreaker", "SLUS_300.03", b"a pressing the database doesn't list")
        self.assertEqual(self.new(self.scan()).get(cue), "Wavebreaker (USA)")

    def test_the_discs_of_one_game_are_one_game(self):
        r = self.scan()
        lst = os.path.join(discs.DISC_LISTS, "Comet Dash (USA).m3u")
        self.assertEqual(self.new(r).get(lst), "Comet Dash (USA)")                   # disc 1's name, no disc number
        self.assertNotIn(self.d1, str(r["systems"])); self.assertNotIn(self.d2, str(r["systems"]))
        self.assertEqual(discs.m3u_entries(lst), [self.d1, self.d2])                 # in disc order
        self.assertFalse(any(f.endswith(".m3u") for f in os.listdir(f"{ROOT}/ps1")))  # nothing written beside the games

    def test_the_disc_list_is_only_rewritten_when_the_discs_change(self):
        self.scan(); lst = os.path.join(discs.DISC_LISTS, "Comet Dash (USA).m3u")
        os.utime(lst, (1, 1)); self.scan()
        self.assertEqual(os.stat(lst).st_mtime, 1)                                   # same discs: kept as it was
        d3, _ = rip("ps1/comet dash (Disc 3)", "SLUS_200.03", b"comet 3"); self.scan()
        self.assertEqual(discs.m3u_entries(lst), [self.d1, self.d2, d3])

    def test_a_listed_disc_game_is_listed_and_a_copy_is_a_copy(self):
        lst = os.path.join(discs.DISC_LISTS, "Comet Dash (USA).m3u")
        listed = [(PS1, lst), (PS1, self.star)]
        rip("copies/comet dash (Disc 1)", "SLUS_299.99", b"comet 1")                # the same discs again
        rip("copies/comet dash (Disc 2)", "SLUS_200.02", b"comet 2")
        r = self.scan(listed)
        self.assertEqual(r["systems"][PS1]["listed"], 2)
        self.assertEqual(self.new(r), {})
        self.assertEqual(len(r["systems"][PS1]["copies"]), 1)
        self.assertEqual(sorted(os.listdir(discs.DISC_LISTS)), ["Comet Dash (USA).m3u"])   # no list for the copy

    def test_a_disc_list_of_your_own_is_used_as_it_is(self):
        mine = os.path.join(ROOT, "ps1", "comet.m3u")
        with open(mine, "w") as f: f.write("# my discs\ncomet dash (Disc 1).cue\ncomet dash (Disc 2).cue\n")
        r = self.scan()
        self.assertEqual(self.new(r), {self.star: "Star Pilot (USA)", mine: "Comet Dash (USA) (Disc 1)"})
        self.assertFalse(os.path.isdir(discs.DISC_LISTS) and os.listdir(discs.DISC_LISTS))

    def test_a_rip_missing_its_bin_is_unreadable(self):
        os.remove(self.star[:-4] + ".bin")
        r = self.scan()
        self.assertIn(self.star, [u["path"] for u in r["unreadable"]])

    def test_setup_counts_disc_rips_as_games(self):
        from insertcoin import setup
        self.assertEqual(setup.count_game_files(f"{ROOT}/ps1"), 3)                    # three .cue sheets, no .bin

    def test_a_playstation_2_disc(self):
        cue, data = rip("ps2/comet dash 2", "SLUS_299.99", b"a ps2 cd", ps2=True)
        c = discs.read_cue(cue)
        self.assertEqual((c["system"], c["serial"]), (PS2, "SLUS-29999"))                # BOOT2: a PS2 disc
        self.assertEqual(discs.read_cue(self.star)["system"], PS1)                       # BOOT: still PS1
        self.dbs[0][crc(data)] = [(PS2, "Comet Dash 2 (USA)")]
        r = self.scan()
        self.assertEqual({x["path"]: x["name"] for x in r["systems"][PS2]["new"]}, {cue: "Comet Dash 2 (USA)"})

    def test_a_playstation_2_dvd_as_an_iso(self):
        os.makedirs(f"{ROOT}/ps2", exist_ok=True); iso = f"{ROOT}/ps2/Byte Runner (USA).iso"
        with open(iso, "wb") as f: f.write(disc_image("SLUS_212.34", b"a dvd", ps2=True, raw=False))
        self.assertEqual(discs.read_iso(iso), {"crc": None, "system": PS2, "serial": "SLUS-21234"})
        self.dbs[0]["serial:SLUS-21234"] = [(PS2, "Byte Runner (USA)")]
        r = self.scan()
        self.assertEqual([x["name"] for x in r["systems"][PS2]["new"]], ["Byte Runner (USA)"])
        with open(iso, "wb") as f: f.write(b"\0" * 40000)                             # not a PlayStation disc
        r = self.scan()
        self.assertNotIn(PS2, r["systems"]); self.assertIn(iso, [x["path"] for x in r["unknown"]])

    def test_the_database_finds_games_by_their_disc_id(self):
        """A tiny .rdb with one record {name, crc, serial}: the ID is a key as well as the checksum."""
        folder = f"{S.TMP}/disc-rdb"; os.makedirs(folder, exist_ok=True)
        name, serial = b"Star Pilot (USA)", b"SLUS-12345GH"
        rec = (bytes([0x83]) + b"\xa4name" + bytes([0xa0 | len(name)]) + name + b"\xa3crc" + b"\xc4\x04" + bytes.fromhex("1234abcd")
               + b"\xa6serial" + b"\xc4" + bytes([len(serial)]) + serial)
        with open(f"{folder}/{PS1}.rdb", "wb") as f: f.write(b"RARCHDB\0" + b"\0" * 8 + rec + b"\xc0")
        by_crc, _ = scanner.load_databases(folder)
        self.assertEqual(by_crc.get("serial:SLUS-12345"), [(PS1, "Star Pilot (USA)")])
        self.assertEqual(by_crc.get("1234abcd"), [(PS1, "Star Pilot (USA)")])

    def test_ids_from_the_database(self):
        self.assertEqual(scanner.serial_key("SLUS-01234GH".encode().hex()), "serial:SLUS-01234")
        self.assertEqual(scanner.serial_key("SLUS-04567P3-0".encode().hex()), "serial:SLUS-04567")
        self.assertIsNone(scanner.serial_key(None))
        self.assertEqual((discs.disc_number("Game (Disc 2)"), discs.without_disc("Game (USA) (Disc 1) (Rev 1)")),
                         (2, "Game (USA) (Rev 1)"))


if __name__ == "__main__":
    unittest.main()
