"""Steady player numbers: Insert Coin remembers the order of your controllers by their lasting id (the Bluetooth
address or serial Linux reports, see padinfo), so pads take the same player numbers however they reconnect.

The order is a priority list in ~/.config/insert-coin/players.json. Connected pads are numbered by it, from Player 1
up with no gaps, so a lone pad is always Player 1; pads with no id follow in SDL's order. Both the app (Controllers
screen) and the built-in player (engine.open_pads) use arrange(), so they always agree.
"""
import json, os
from paths import CONFDIR

FILE = os.path.join(CONFDIR, "players.json")
KEEP = 16                                                          # ids remembered at most


def load(path=None):
    try:
        with open(path or FILE) as f: order = json.load(f).get("order", [])
        return [k for k in order if isinstance(k, str) and k][:KEEP]
    except Exception:
        return []


def save(order, path=None):
    path = path or FILE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f: json.dump({"version": 1, "order": order[:KEEP]}, f, indent=2)
    os.replace(tmp, path)


def arrange(pads, order):
    """pads: [(anything, id or None)] in SDL's order -> the same pads in player order."""
    rank = {k: n for n, k in enumerate(order)}
    known = sorted((p for p in pads if p[1] in rank), key=lambda p: rank[p[1]])
    return known + [p for p in pads if p[1] not in rank]


def remember(ids, order):
    """The order with new ids (in the order given) added after the ones already known."""
    new = [k for k in dict.fromkeys(ids) if k and k not in order]
    if not new: return order
    out = order + new
    while len(out) > KEEP:                                         # forget the last-ranked pad that isn't here now
        out.pop(max(n for n, k in enumerate(out) if k not in ids))
    return out


def moved(ids, order, i, j):
    """The order after the pads now at player positions i and j (0-based, among the connected `ids` in player
    order) swap places. Connected pads go first, the others keep their old ranks behind them."""
    ids = list(ids); ids[i], ids[j] = ids[j], ids[i]
    return [k for k in ids if k] + [k for k in order if k not in ids]
