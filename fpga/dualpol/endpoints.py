"""Construct endpoint transitions from the four issued, unfilled E timing tables.

The target is the direction at the destination pin. This is necessary for a
reported path, and insufficient to establish sensitization of intermediate gates.
"""

import csv
import zlib
from functools import lru_cache
from itertools import product
from pathlib import Path

from manufacturing.records import digest, require

from . import protocol as wire

ROOT = Path(__file__).resolve().parents[2] / "asic/carrytile/bypass/records/timing"
TABLE = "50f85a4924fee80706437636790894a6ad83d00dd30c9c28d1ee82452c81beca"
CORNERS = ("ff", "tt", "ss")


@lru_cache(maxsize=1)
def table():
    raw = zlib.decompress((ROOT / "endpoints.csv.z").read_bytes())
    require(digest(raw) == TABLE, "issued path rows")
    groups = {}
    for r in csv.DictReader(raw.decode("ascii").splitlines()):
        key = r["mode"], r["corner"], int(r["launch"] == "fall")
        if r["query"] == "arithmetic-0":
            lanes = groups.setdefault(key, [[], []])
            lane = lanes[int(r["lane"])]
            lane.append((int(r["period_fs"]), int(r["bit"]), int(r["end_initial"])))
    require(
        set(groups) == set(product(wire.LAYOUTS, CORNERS, range(2)))
        and all(
            [x[1] for x in lane] == list(range(32))
            for pair in groups.values()
            for lane in pair
        ),
        "missing direction or endpoint",
    )
    return groups


def reaches(target, c, k):
    _, bit, initial = target
    return bit <= k and initial == (c ^ (bit < k))


def common(lanes, c):
    """Minimize larger lane deficit among 33 shared operand classes."""
    maxima = [max(row)[0] for row in lanes]
    choices = []
    for k in range(33):
        eligible = [[t for t in row if reaches(t, c, k)] for row in lanes]
        if all(eligible):
            pair = tuple(map(max, eligible))
            losses = [bound - t[0] for bound, t in zip(maxima, pair, strict=True)]
            choices.append((max(losses), sum(losses), k, pair))
    require(choices, "no complete shared class")
    return min(choices)


def separation(best, c):
    """Use a common propagation length if possible. Otherwise split one bit."""
    ks = [{k for k in range(33) if reaches(t, c, k)} for t in best]
    shared = ks[0] & ks[1]
    stops = [max(shared)] * 2 if shared else list(map(max, ks))
    p = (1 << max(stops)) - 1
    # The earlier stop can be followed by ones without changing its target.
    return [p & ~(1 << k) for k in stops]


def margin(a, q):
    """Minimum byte distance to either sum and either constant bypass word."""
    values = (0, wire.MASK, (a + q) & wire.MASK, (a + q + 1) & wire.MASK)
    return min(b.bit_count() for v in values for b in (q ^ v).to_bytes(4, "little"))


@lru_cache(maxsize=128)
def prepare(best, c):
    p0, p1 = separation(best, c)
    bits = sum(1 << b for b in {t[1] for t in best})
    require(bits & 0xFFFFFF == 0 and (p0 & p1 & 0xFFFFFF) == 0xFFFFFF, "new low target")
    # Keep the three propagating bytes balanced. Search all high bytes at
    # these fixed masks. A must equal c at both targets for Q to be correct.
    candidates = []
    for high in range(256):
        a = (high << 24) | 0x696969
        if a & bits != c * bits:
            continue
        x, y = a ^ p0, a ^ p1
        candidates.append((-min(margin(a, x), margin(a, y)), a, x, y))
    neg, a, x, y = min(candidates)
    require((x ^ y).bit_count() <= 1, "excess unequal byte writes")
    return a, x, y, -neg


def schedule(mode):
    """Five requests each, including the reported unselected arithmetic setting."""
    for corner, c in product(CORNERS, range(2)):
        lanes = table()[mode, corner, c]
        best = tuple(map(max, lanes))
        require(
            all(
                sum(t[0] == peak[0] for t in row) == 1
                for peak, row in zip(best, lanes, strict=True)
            ),
            "tied maxima",
        )
        loss, _, k, pair = common(lanes, c)
        a, q0, q1, distance = prepare(best, c)
        sel = sum((t[2] ^ c) << lane for lane, t in enumerate(best))
        require((q0 == q1) == (loss == 0), "common word criterion")
        setting = 15 | (sel << 4)
        commands = [(a, q0, q1, c, 15)] + [
            (a, q0, q1, c, setting | arm) for arm in (0, 64, 128, 192)
        ]
        info = {
            "layout": mode,
            "corner": corner,
            "carry": c,
            "peaks": best,
            "common_k": k,
            "common_endpoints": pair,
            "shortfall_fs": loss,
            "different_bits": (q0 ^ q1).bit_count(),
            "selector": sel,
            "byte_distance": distance,
            "matched_bypass": mode.endswith("-matched") or sel == 0,
        }
        yield info, commands


def check_targets(info, commands, replies):
    """Read the nominated bits from the returned bytes, including the held shots."""
    a, x, y, c, _ = commands[0]
    require(len(replies) == 5 and info["carry"] == c, "endpoint count")
    for lane, (_, bit, initial) in enumerate(info["peaks"]):
        q = (x, y)[lane]
        bank = 19 + 4 * lane + bit // 8
        values = [(r[bank] >> (bit % 8)) & 1 for r in replies]
        require(
            (q >> bit) & 1 == initial == ((a + q + c) >> bit) & 1
            and values[:3] == [1 - initial, 1 - initial, initial],
            "arithmetic target is hidden",
        )
        match = info["layout"].endswith("-matched") or initial == c
        require(
            values[3:] == ([1 - initial, initial] if match else [1 - c, c]),
            "wrong bypass target",
        )
