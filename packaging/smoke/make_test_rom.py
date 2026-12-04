#!/usr/bin/env python3
"""Write a tiny NES program for the release smoke test: it fills the screen with one colour and loops.

Written for Insert Coin (MIT, like the rest of the repo), so the smoke test needs no game from anywhere. It is a
16 KB NROM cartridge in the iNES format (header "NES\\x1a", one 16 KB program bank, one 8 KB blank graphics bank):
the program waits for the picture chip to warm up, sets the background colour (palette entry 0) to light blue,
turns the background on and loops forever. With blank graphics every tile shows that colour, so the whole
screen is lit, which is what Insert Coin's test start looks for.

Usage: make_test_rom.py OUT.nes
"""
import sys

ORG = 0xC000                                   # the 16 KB bank sits at $C000 (and is mirrored at $8000)


def program():
    code, labels, fixups = bytearray(), {}, []
    def op(*b): code.extend(b)
    def label(n): labels[n] = ORG + len(code)
    def jmp(n): op(0x4C); fixups.append((len(code), n)); op(0, 0)
    label("reset")
    op(0x78)                                   # SEI          no interrupts
    op(0xD8)                                   # CLD
    op(0xA2, 0x40); op(0x8E, 0x17, 0x40)       # LDX #$40 / STX $4017   no APU frame interrupt
    op(0xA2, 0xFF); op(0x9A)                   # LDX #$FF / TXS          the stack
    op(0xE8)                                   # INX                     X = 0
    op(0x8E, 0x00, 0x20)                       # STX $2000               no NMI
    op(0x8E, 0x01, 0x20)                       # STX $2001               picture off
    op(0x8E, 0x10, 0x40)                       # STX $4010               no DMC interrupt
    for _ in range(2):                         # wait for two vertical blanks: the PPU is ready after that
        op(0x2C, 0x02, 0x20)                   # BIT $2002
        op(0x10, 0xFB)                         # BPL back to the BIT
    op(0xA9, 0x3F); op(0x8D, 0x06, 0x20)       # LDA #$3F / STA $2006    PPU address $3F00: palette entry 0
    op(0xA9, 0x00); op(0x8D, 0x06, 0x20)       # LDA #$00 / STA $2006
    op(0xA9, 0x21); op(0x8D, 0x07, 0x20)       # LDA #$21 / STA $2007    light blue
    op(0xA9, 0x00)                             # LDA #$00
    op(0x8D, 0x05, 0x20); op(0x8D, 0x05, 0x20) # STA $2005 twice         scroll 0, 0
    op(0x8D, 0x00, 0x20)                       # STA $2000               nametable 0
    op(0xA9, 0x0A); op(0x8D, 0x01, 0x20)       # LDA #$0A / STA $2001    background on, left column too
    label("loop"); jmp("loop")                 # JMP loop
    label("rti"); op(0x40)                     # RTI          (NMI / IRQ, never enabled)
    for at, n in fixups: code[at:at + 2] = labels[n].to_bytes(2, "little")
    return code, labels


def rom():
    code, labels = program()
    prg = bytearray(b"\xff" * 0x4000)
    prg[:len(code)] = code
    for at, n in ((0x3FFA, "rti"), (0x3FFC, "reset"), (0x3FFE, "rti")):     # NMI, RESET, IRQ vectors
        prg[at:at + 2] = labels[n].to_bytes(2, "little")
    header = b"NES\x1a" + bytes([1, 1, 0, 0]) + bytes(8)                     # 1 x 16 KB program, 1 x 8 KB graphics
    return header + bytes(prg) + bytes(0x2000)


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    with open(sys.argv[1], "wb") as f: f.write(rom())
