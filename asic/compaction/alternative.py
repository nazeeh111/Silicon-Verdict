"""Enumerate each input word literally and build a second Boolean cover problem."""

import gzip

from bench.model import digest, require

from . import incidence


def classes(raw, launch):
    """Turn the stored columns into a word-indexed incidence vector."""
    table = [0] * 65536
    for col in range(48):
        base = (48 * launch + col) * 8192
        for j, byte in enumerate(raw[base : base + 8192]):
            while byte:
                put = byte & -byte
                table[j * 8 + put.bit_length() - 1] |= 1 << col
                byte -= put
    by_direction = {None: {}, 0: {}, 1: {}}
    total = 0
    for u, row in enumerate(table):
        if not row:
            continue
        v = u ^ (1 << launch)
        a, b = (u & 255) * (u >> 8), (v & 255) * (v >> 8)
        target = a ^ b ^ v
        by_direction[None].setdefault(row, u)
        detailed = 0
        while row:
            flag = row & -row
            idx = flag.bit_length() - 1
            bit = idx // 3
            # The actual first level, followed by the second level.
            before = (v >> bit) & 1
            require(before != ((target >> bit) & 1), "unchanged target included")
            detailed |= 1 << (2 * idx + before)
            total += 1
            row -= flag
        by_direction[(u >> launch) & 1].setdefault(detailed, u)
    return by_direction, total


def maximal(patterns):
    keep = {}
    for code in sorted(patterns, key=lambda k: (-k.bit_count(), k)):
        if not any(k & code == code for k in keep):
            keep[code] = patterns[code]
    return keep


if __name__ == "__main__":
    buf = gzip.decompress(incidence.RELATION.read_bytes())
    require(digest(buf) == incidence.PIN, "membership")
    for launch in range(16):
        groups, total = classes(buf, launch)
        print(
            launch,
            total,
            [(d, len(row), len(maximal(row))) for d, row in groups.items()],
            flush=True,
        )
