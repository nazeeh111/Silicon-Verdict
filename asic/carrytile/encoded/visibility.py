"""Exact endpoint observability and frozen, common-operand version F programs."""

import csv
import hashlib
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from itertools import product
from typing import NamedTuple

from manufacturing.records import digest, formatted, require

from . import mapping
from .design import MODES, TABLE, TABLE_SHA, WIDTHS, WORD

TOTAL = 1 << 65
CORNERS = ("ff", "tt", "ss")
N = 256
ARMS = ("arithmetic", "bypass", "arithmetic_held", "bypass_held")
ORDER = (*range(27), *range(26, -1, -1))


def mass(k, size=32):
    """Probability of a given propagate length, summing over starting carry."""
    require(0 <= k <= size, "carry length")
    return Fraction(1, 1 << min(k + 1, size))


def joint(left, right, width):
    # At fixed A XOR Q the distinct unconstrained Q bits are uniform.
    return Fraction(1, 1 << len({i for i in (left, right) if i >= width}))


def lower_bound(width, size=32):
    require(0 <= width <= size, "width")
    # At k, the adversary can demand up to two distinct unprotected positions.
    return sum(
        mass(k, size) / (1 << min(2, max(0, min(k + 1, size) - width)))
        for k in range(size + 1)
    )


def draw():
    for i in range(N):
        seed = f"sv-encoded-v1/{mapping.REGISTRATION}/{i}".encode("ascii")
        b = hashlib.sha256(seed).digest()
        yield int.from_bytes(b[:4], "big"), int.from_bytes(b[4:8], "big"), b[8] & 1


def probes():
    for c, k in product((0, 1), range(33)):
        q = ((1 << k) - c) & WORD
        yield q ^ ((1 << k) - 1), q, c


def length(a, q):
    low = (~(a ^ q)) & WORD
    return (low & -low).bit_length() - 1 if low else 32


@lru_cache(maxsize=1)
def targets():
    raw = TABLE.read_bytes()
    require(digest(raw) == TABLE_SHA, "changed E timing targets")
    result = {}
    for r in csv.DictReader(raw.decode("ascii").splitlines()):
        mode, variant = r["layout"].split("-")
        if variant != "matched":
            continue
        c, k = int(r["carry"]), int(r["k"])
        key = (mode, r["corner"], c, k)
        pos = tuple(int(r[f"bit{i}"]) for i in (0, 1))
        require(
            key not in result and all(0 <= j <= min(k, 31) for j in pos),
            "invalid target pair",
        )
        require(
            [int(r[f"start{i}"]) for i in (0, 1)] == [c ^ int(j < k) for j in pos],
            "target direction",
        )
        require(
            mass(k) * TOTAL / 2 == int(r["total"])
            and joint(*pos, 0) * int(r["total"])
            == int(r["visible"])
            == int(r["joint"]),
            "baseline population",
        )
        result[key] = pos
    require(
        set(result) == set(product(MODES, CORNERS, (0, 1), range(33))),
        "incomplete panel",
    )
    return result


class Trial(NamedTuple):
    a: int
    q: int
    carry: int
    indices: tuple
    loaded: tuple
    control: int

    @property
    def visible(self):
        after = self.a + self.q + 1 - self.carry
        return tuple(
            ((q ^ after) >> j) & 1
            for q, j in zip(self.loaded, self.indices, strict=True)
        )

    def transaction(self, arm):
        require(arm in ARMS, "arm")
        held = arm.endswith("_held")
        bypass = arm.startswith("bypass")
        cfg = self.control | (0x80 if bypass else 0) | (0x40 if held else 0)
        advanced = self.carry ^ int(not held)
        writes = []
        for i, j in enumerate(self.indices):
            value = (self.a + self.q + advanced) & WORD
            if bypass:
                bit = advanced ^ ((cfg >> (4 + i)) & 1)
                require((value >> j) & 1 == bit, "branch mismatch")
                value = WORD * bit
            writes.append(value)
        pre = self.bank(self.loaded, cfg)
        post = self.bank(writes, cfg, advanced)
        lines = [0x10000] * 3
        for address, word in (
            (0x94, self.a),
            (0x80, self.loaded[0]),
            (0x84, self.loaded[1]),
        ):
            lines.extend(
                0x30000 | ((address + i) << 8) | b
                for i, b in enumerate(word.to_bytes(4, "little"))
            )
        lines += [0x39800 | self.carry, 0x3C000 | cfg, 0x3C000 | cfg]
        scan = [0x20000 | (j << 8) for j in ORDER]
        lines += scan + [0x3C1AD] * 2 + scan
        require(
            len(lines) == 128 and sum(v >> 16 & 1 for v in lines) == 20, "bus shape"
        )
        return lines, pre + pre[::-1] + post + post[::-1]

    def bank(self, words, cfg, advanced=None):
        body = (
            b"".join(x.to_bytes(4, "little") for x in words)
            + bytes(8)
            + self.a.to_bytes(4, "little")
        )
        if advanced is None:
            return body + bytes([0xA4 | self.carry, cfg, 0, 0, 0, 0, 0xF1])
        tap = 255 * advanced
        return body + bytes(
            [0xA4 | (self.carry << 1) | advanced, cfg, tap, tap, 0xAD, 0, 0xF4]
        )


def make(mode, width, corner, a, q, c):
    require(
        mode in MODES
        and width in WIDTHS
        and corner in CORNERS
        and 0 <= a <= WORD
        and 0 <= q <= WORD
        and c in (0, 1),
        "test configuration",
    )
    k = length(a, q)
    pos = targets()[mode, corner, c, k]
    ctrl = 0x0F
    loaded = []
    for i, j in enumerate(pos):
        initial = ((a + q + c) >> j) & 1
        require(
            initial == c ^ int(j < k) and initial != ((a + q + 1 - c) >> j) & 1,
            "inactive target",
        )
        flip = j < width and ((q >> j) & 1) != initial
        loaded.append(q ^ (((1 << width) - 1) if flip else 0))
        if flip:
            ctrl &= ~(1 << (2 + i))
        if j < k:
            ctrl |= 1 << (4 + i)
    return Trial(a, q, c, pos, tuple(loaded), ctrl)


def cases(mode, width):
    for x in draw():
        yield "reference", "tt", make(mode, width, "tt", *x)
    for corner in CORNERS:
        for x in probes():
            yield "challenge", corner, make(mode, width, corner, *x)


def summary(mode, width):
    fractions = {}
    for corner in CORNERS:
        score = sum(
            mass(k) * joint(*targets()[mode, corner, c, k], width) / 2
            for c, k in product((0, 1), range(33))
        )
        require(lower_bound(width) <= score <= 1, "violated bound")
        fractions[corner] = {"fraction": str(score), "count": str(int(score * TOTAL))}
    counts = Counter()
    for arm, corner, trial in cases(mode, width):
        label = arm + "_" + corner
        counts[label + "_n"] += 1
        counts[label + "_visible"] += int(all(trial.visible))
        counts[label + "_lane_targets"] += sum(trial.visible)
        counts[label + "_different_raw"] += int(trial.loaded[0] != trial.loaded[1])
        if arm == "challenge" and width == 0:
            require(sum(trial.visible) == 0, "adversarial anchor")
        if width == 32:
            require(all(trial.visible), "unprotected full-width write")
    return {"exact": fractions, "programs": dict(counts)}


def report():
    panels = {mapping.name(m, w): summary(m, w) for m, w in product(MODES, WIDTHS)}
    return formatted(
        {
            "schema": "sv-encoded-visibility-1",
            "registration": mapping.REGISTRATION,
            "inputs": str(TOTAL),
            "reference_sha256": digest(formatted(list(draw()))),
            "timing_targets": TABLE_SHA,
            "lower_bounds": {str(w): str(lower_bound(w)) for w in range(33)},
            "evidence": "integer_model",
            "decision": "HOLD",
            "physical": False,
            "approved": False,
            "panels": panels,
        }
    )


if __name__ == "__main__":
    import argparse
    import json

    from ..bypass.design import write

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    config = p.parse_args()
    raw = report()
    if config.record:
        write(mapping.RECORDS, {"coverage.json": raw})
    require(
        (mapping.RECORDS / "coverage.json").read_bytes() == raw, "visibility report"
    )
    print("Worst-case bounds", [(i, str(lower_bound(i))) for i in (6, 7, 8, 32)])
    for name, row in json.loads(raw)["panels"].items():
        print(
            name,
            [
                round(100 * float(Fraction(row["exact"][t]["fraction"])), 6)
                for t in CORNERS
            ],
            row["programs"]["reference_tt_visible"],
            [row["programs"]["challenge_" + t + "_visible"] for t in CORNERS],
        )
