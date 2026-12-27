"""Exact fixed-selector schedules for the matched bypass.

Each unit is one row label, one two-bit setting and a complementary
operand pair. No credit is taken for sharing vectors across different
settings. The two schedules use the same integer specification.
"""

import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path

from bench.carrytile.complement import balanced, simultaneous
from manufacturing.records import digest, formatted, require

from . import corpus, design


def fitted():
    groups = defaultdict(lambda: defaultdict(set))
    for t in corpus.targets():
        groups[t.row][t.setting].add((t.left, t.right))
    result = []
    for i in range(99):
        p = corpus.propagate(i)
        row = []
        # Keep rows with no nominated positions. They are controls only.
        for select, pairs in sorted((groups[i] or {0: set()}).items()):
            relevant = {bit for x, y in pairs if x != y for bit in (x, y)}
            words = simultaneous.project(p, sum(1 << j for j in relevant), 3)
            # The two positions must have equal A bits to be exposed together.
            q = next(
                (
                    q
                    for q in words
                    if all(
                        ((((p ^ q) >> x) ^ ((p ^ q) >> y)) & 1) == 0 for x, y in pairs
                    )
                ),
                None,
            )
            require(q is not None, "one unit per occupied setting did not suffice")
            row.append([select, q])
        result.append(row)
    return result


def local(p, r):
    """All normalized stop bytes meeting both bypass and both sum bounds."""
    return [
        q
        for q in range(256)
        if not ((q >> r) & 1) and min(balanced.distances(8, p, q)) >= 3
    ]


def portable_row(i):
    p = corpus.propagate(i)
    k = i % 33
    j, r = divmod(k, 8)
    # Below a stop, use even-parity columns for the all-below target class.
    triple = (0x33, 0x55, 0x66)
    if k == 32:
        return [[3, octet * 0x01010101] for octet in triple]

    octets = local((p >> (8 * j)) & 255, r)
    low_mask = (1 << r) - 1
    upper = sum(
        balanced.construct(8, (p >> (8 * b)) & 255) << (8 * b) for b in range(j + 1, 4)
    )

    def assemble(below, middle):
        return upper | (middle << (8 * j)) | sum(below << (8 * h) for h in range(j))

    # Stop/stop is unconstrained once the complementary member is available.
    result = [[0, assemble(0x55, octets[0])]]
    if k == 0:
        return result

    # For either mixed target, every low bit must differ from the stop
    # somewhere. Normalization makes this a bitwise union test.
    solo = next((q for q in octets if q & low_mask == low_mask), None)
    if j == 0 and solo is not None:
        mixed = [assemble(0, solo)]
    else:
        u, v = next(
            (a, b)
            for a, b in product(octets, repeat=2)
            if (a | b) & low_mask == low_mask
        )
        mixed = [assemble(0x33, u), assemble(0xCC, v)]
    # The two lane orders use identical operands but cost separate units.
    for select in (1, 2):
        result.extend([select, x] for x in mixed)

    # For all-below targets, each two columns must agree somewhere.
    # With three representatives an even column parity guarantees this.
    solo = next((q for q in octets if q & low_mask in (0, low_mask)), None)
    if j == 0 and solo is not None:
        result.append([3, assemble(0, solo)])
    else:
        representatives = {q & low_mask: q for q in reversed(octets)}
        u, v = next(
            (a, b)
            for a, b in product(octets, repeat=2)
            if (a ^ b) & low_mask in representatives
        )
        stop = [u, v, representatives[(u ^ v) & low_mask]]
        result.extend([3, assemble(a, b)] for a, b in zip(triple, stop, strict=True))
    return result


def build():
    return {
        "schema": "sv-lane-bypass-cover-1",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "evidence": "integer_visibility_only",
        "forecast": design.FREEZE,
        "inputs": corpus.ENDPOINTS,
        "fitted": fitted(),
        "portable": [portable_row(i) for i in range(99)],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    opt = parser.parse_args()
    doc = build()
    payload = formatted(doc)
    if opt.out:
        design.write(opt.out, {"schedules.json": payload})
    else:
        require(
            (design.HERE / "records/schedules.json").read_bytes() == payload,
            "different words",
        )
    print(
        digest(payload),
        {name: sum(map(len, doc[name])) for name in ("fitted", "portable")},
    )
