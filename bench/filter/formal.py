"""Exhaustive mapped equivalence and timing proxy extraction on packed bit columns."""

import argparse
import hashlib
import json
import zlib
from collections import Counter
from functools import cache
from pathlib import Path

from design import METHODS, WORK, code, draw, need

WIDTH = 1 << 20
ALL = (1 << WIDTH) - 1


def truth(j):
    period = 1 << j
    return ALL ^ (ALL // ((1 << period) + 1))


COL = [truth(i) for i in range(20)]


def add(x, y):
    carry = 0
    out = []
    for a, b in zip(x, y, strict=True):
        out.append(a ^ b ^ carry)
        carry = (a & b) | (carry & (a ^ b))
    return out


@cache
def expected(a, b, *, symmetric=False):
    # Add each sample bit's signed weight modulo 4096 on all assignments.
    v = [0] * 12
    for j in range(20):
        weights = (a, b, b, a) if symmetric else (a, b, -b, -a)
        weight = weights[j // 5] << (j % 5)
        v = add(v, [COL[j] if (weight >> i) & 1 else 0 for i in range(12)])
    return v


def lut(value, args):
    # Address order I3..I0. Replace each Shannon split by a packed Boolean mux.
    if not value:
        return 0
    if value + 1 == 1 << (1 << len(args)):
        return ALL
    half = 1 << (len(args) - 1)
    low = lut(value & ((1 << half) - 1), args[:-1])
    high = lut(value >> half, args[:-1])
    return low ^ ((low ^ high) & args[-1])


def digest(values):
    h = hashlib.sha256()
    for x in values:
        h.update(x.to_bytes(WIDTH // 8, "little"))
    return h.hexdigest()


def verify(data, a, b, *, symmetric=False):
    nets = data["nets"]
    clk, rx, tx = (nets[x][0] for x in ("CLK", "RX", "TX"))
    x, y, capture = (nets[t] for t in ("samples", "y", "captured"))
    need(len(x) == len(set(x)) == 20 and len(y) == len(capture) == 12, "boundary size")
    need(not set(x) & set(capture) and len({clk, rx, tx}) == 3, "boundary aliases")
    gates = {}
    dff = {}
    counts = Counter()
    for kind, param, *pins in data["cells"]:
        counts[kind] += 1
        out = pins.pop()
        need(
            type(out) is int
            and out not in dff
            and out not in gates
            and out not in (clk, rx),
            "driver",
        )
        if kind == "SB_DFF":
            need(param is None and len(pins) == 2 and pins[0] == clk, "clock or enable")
            dff[out] = pins[1]
        else:
            if kind == "SB_LUT4":
                need(
                    len(pins) == 4 and type(param) is int and 0 <= param < 65536,
                    "lookup table",
                )
            else:
                need(kind == "SB_CARRY" and param is None and len(pins) == 3, "carry")
            gates[out] = (kind, param, pins)
    # A bit that maps to the same constant before and after capture
    # needs no flop. Verify the constant against the full truth table below.
    kept = [v for v in capture if type(v) is int]
    need(all(type(v) is int or v in ("0", "1") for v in capture), "constant code")
    need(
        not set(x + kept) & {clk, rx, tx}
        and all(type(v) is int for v in x + [clk, rx, tx]),
        "state port alias",
    )
    need(set(dff) == set(x + kept + [tx]), "unexpected state")
    need([dff[k] for k in x] == [rx, *x[:-1]], "shift transition")
    need([dff[k] if type(k) is int else k for k in capture] == y, "capture transition")
    values = {"0": 0, "1": ALL, rx: 0, clk: 0}
    depth = dict.fromkeys(values, 0)
    leaves = {v: set() if type(v) is str else {v} for v in values}
    for outputs in (x, list(dict.fromkeys(kept)), [tx]):
        for j, k in enumerate(outputs):
            values[k] = COL[j]
            leaves[k] = {k}
            depth[k] = 0

    def gate(k):
        if k in values:
            return values[k]
        tag, q, pins = gates[k]
        args = [gate(t) for t in pins]
        if tag == "SB_LUT4":
            v = lut(q, args)
        else:
            u, v, w = args
            v = (u & v) | (w & (u | v))
        depth[k] = 1 + max(depth[t] for t in pins)
        leaves[k] = set.union(*(leaves[t] for t in pins))
        values[k] = v
        return v

    got = [gate(k) for k in y]
    need(all(leaves[k] <= set(x) for k in y), "non-sample dependency")
    want = expected(a, b, symmetric=symmetric)
    for j, (actual, right) in enumerate(zip(got, want, strict=True)):
        diff = actual ^ right
        need(not diff, f"bit {j} differs at sample {(diff & -diff).bit_length() - 1}")
    feedback = gate(dff[tx])
    need(leaves[dff[tx]] <= set(capture), "parity dependency")
    parity = 0
    for k in capture:
        parity ^= values[k]
    need(feedback == parity, "transmit transition")
    result = {
        "lut": counts["SB_LUT4"],
        "carry": counts["SB_CARRY"],
        "ff": counts["SB_DFF"],
        "depth": max(depth[k] for k in dff.values()),
        "truth_sha256": digest(got),
    }
    values.clear()
    return result


def load(path):
    d = zlib.decompressobj()
    raw = d.decompress(Path(path).read_bytes(), 1024 * 1024)
    need(d.eof and not d.unused_data, "malformed mapped graph")
    return json.loads(raw)


def audit(pair):
    a, b = pair
    out = {}
    for m in METHODS:
        run = WORK / code(a, b, m)
        data = load(run / "trim.json.z")
        out[m] = verify(data, a, b)
    need(len({r["truth_sha256"] for r in out.values()}) == 1, "truth mismatch")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=int, default=22)
    options = parser.parse_args()
    for pair in draw()[: options.first]:
        status = audit(pair)
        print(
            pair,
            [(k, v["lut"], v["carry"], v["depth"]) for k, v in status.items()],
            status["Direct"]["truth_sha256"],
            flush=True,
        )
