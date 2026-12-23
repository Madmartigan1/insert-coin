#!/usr/bin/env python3
"""Draws Insert Coin's small icon (packaging/insert-coin-small.png, 256 x 256): a gold coin with a play sign.
Original artwork made in code, so it can be redrawn at any size: python3 packaging/make_icon.py [SIZE]

It is shown at 32 pixels and below and in the taskbar, where its plain play sign is easy to read. The bigger sizes
use packaging/insert-coin.png, a richer version that Google's Gemini made from this script (see README, Credits)."""
import math, os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

HERE = os.path.dirname(os.path.abspath(__file__))


def coin(size=256):
    big = size * 4                                                     # drawn large, then scaled down smoothly
    s = pygame.Surface((big, big), pygame.SRCALPHA)
    c, r = big // 2, big // 2 - big // 32
    for k in range(r, 0, -1):                                          # gold, lighter towards the top left
        t = k / r
        col = (int(150 + 95 * (1 - t) ** 0.6), int(105 + 85 * (1 - t) ** 0.6), int(20 + 40 * (1 - t)))
        pygame.draw.circle(s, col, (c - (r - k) // 5, c - (r - k) // 5), k)
    pygame.draw.circle(s, (120, 80, 10), (c, c), r, big // 40)          # rim
    pygame.draw.circle(s, (255, 226, 120), (c, c), int(r * 0.80), big // 64)   # inner ring
    pygame.draw.circle(s, (150, 100, 15), (c, c), int(r * 0.80) - big // 64, big // 128)
    w = r * 0.62                                                       # the play sign, with a soft shadow
    def tri(dx, dy):
        return [(c - w * 0.40 + dx, c - w * 0.55 + dy), (c - w * 0.40 + dx, c + w * 0.55 + dy), (c + w * 0.55 + dx, c + dy)]
    pygame.draw.polygon(s, (120, 78, 8), tri(big / 90, big / 90))
    pygame.draw.polygon(s, (255, 240, 190), tri(0, 0))
    shine = pygame.Surface((big, big), pygame.SRCALPHA)               # a highlight across the top
    pygame.draw.ellipse(shine, (255, 255, 255, 46), (c - r * 0.75, c - r * 0.92, r * 1.5, r * 0.8))
    s.blit(shine, (0, 0))
    return pygame.transform.smoothscale(s, (size, size))


if __name__ == "__main__":
    size = int(sys.argv[1]) if len(sys.argv) > 1 else 256
    pygame.init()
    out = os.path.join(HERE, "insert-coin-small.png" if size == 256 else f"insert-coin-small-{size}.png")
    pygame.image.save(coin(size), out)
    print(out)
