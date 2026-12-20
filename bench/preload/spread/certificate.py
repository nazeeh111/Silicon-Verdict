"""Verify a parametric tour by price inequalities and time-indexed connectivity.

Only the uniform verifier and the archived binary and text records enter here.
No matching or search routine is imported.
"""

import argparse
import hashlib
import json
from collections import Counter
from fractions import Fraction
from functools import cache
from itertools import pairwise
from pathlib import Path

from .. import verify as parent

HERE = Path(__file__).resolve().parent
ISSUE = "9d1fc149048664fb1ab59eba53f43736b1616d31"
PLAN = "f07375929867795cdba11df8affa025f04817b477ebf3342313437378813e2a3"
WORDS = (4794, 6558, 23709, 65357)
N = 65536
LIMIT = 262144
BASE = 3 * N - 98739


def check(valid, why):
    if not valid:
        raise ValueError(why)


def triple(i):
    a, b = i & 255, i >> 8
    p = (a * b) ^ 0xD009
    return p & 255, p >> 8, (a * 37 + b * 45) & 255


def gain(i, j):
    l, h, f = triple(i)
    return (l == (j & 255)) + (h == (j >> 8)) + (f == (j >> 8))


@cache
def original():
    order, meta = parent.audit()
    check(
        len(order) == N and 3 * N - meta["uniform"]["lower_bound"] == BASE,
        "different base",
    )
    return tuple(order), meta


def line(word, raw):
    """Cover all nonloops and the free repeat loop without a dense matrix."""
    check(len(raw) == N and max(raw) <= 15 and gain(word, word) == 0, "price range")
    y = [z >> 2 for z in raw]
    x = [z & 3 for z in raw]
    zero_low = Counter(i & 255 for i, v in enumerate(y) if v == 0)
    zero_high = Counter(i >> 8 for i, v in enumerate(y) if v == 0)
    for i, charge in enumerate(x):
        low, high, out = triple(i)
        # A violation with exactly one match needs two zero prices.
        # Exclude the diagonal even when it is the sole zero of a class.
        if charge == 0:
            check(
                zero_low[low] == int(y[i] == 0 and i % 256 == low)
                and zero_high[high] == int(y[i] == 0 and i // 256 == high)
                and zero_high[out] == int(y[i] == 0 and i // 256 == out),
                "uncovered single match",
            )
        # Exhaust every possible pair of matches and every triple.
        if high == out:
            for j in range(high * 256, (high + 1) * 256):
                if j != i:
                    check(
                        charge + y[j] >= 2 + int(low == j % 256),
                        "uncovered high and filter",
                    )
        else:
            for j in (low + 256 * high, low + 256 * out):
                if j != i:
                    check(charge + y[j] >= 2, "uncovered low byte pair")
    return sum(x) + sum(y), x[word] + y[word]


def prove_lines(word, raw):
    check(
        len(raw) > 0 and len(raw) % N == 0 and len(raw) <= 7 * N,
        "wrong number of price vectors",
    )
    lines = [line(word, raw[i : i + N]) for i in range(0, len(raw), N)]
    check(
        lines[-1][1] == 0
        and lines[0][0] == BASE
        and all(u[1] > v[1] for u, v in pairwise(lines)),
        "missing plateau or invalid slopes",
    )
    return lines


def connected(n, stop, arcs):
    """Check every k in [0, stop) by undoable union of active edge intervals."""
    check(stop > 0 and n > 0, "empty domain")
    size = 1 << (stop - 1).bit_length()
    edges = [[] for _ in range(2 * size)]
    parent_index = [-1] * n
    history = []

    def find(i):
        while parent_index[i] >= 0:
            i = parent_index[i]
        return i

    def join(i, j):
        i, j = find(i), find(j)
        if i == j:
            return
        if parent_index[j] < parent_index[i]:
            i, j = j, i
        history.append((i, j, parent_index[i], parent_index[j]))
        parent_index[i] += parent_index[j]
        parent_index[j] = i

    for a, b, i, j in arcs:
        check(0 <= a < b <= stop and 0 <= i < n and 0 <= j < n, "invalid edge lifetime")
        if a == 0 and b == stop:
            join(i, j)
            continue
        a += size
        b += size
        while a < b:
            if a & 1:
                edges[a].append((i, j))
                a += 1
            if b & 1:
                b -= 1
                edges[b].append((i, j))
            a >>= 1
            b >>= 1

    def scan(t):
        before = len(history)
        for i, j in edges[t]:
            join(i, j)
        if t >= size:
            if t - size < stop:
                check(len(history) == n - 1, f"disconnected at {t - size}")
        else:
            scan(2 * t)
            scan(2 * t + 1)
        while len(history) > before:
            i, j, a, b = history.pop()
            parent_index[i] = a
            parent_index[j] = b

    scan(1)


def decode(text):
    check(text.endswith("\n") and text.isascii(), "truncated records")
    output = []
    for row in text.splitlines():
        check(
            row and all(s.isdigit() and len(s) <= 6 for s in row.split(" ")),
            "non-integer edit",
        )
        nums = list(map(int, row.split(" ")))
        p = nums[0]
        check(0 < p < N and len(nums) >= p + 2, "short path")
        path = nums[1 : p + 1]
        r = nums[p + 1]
        swaps = nums[p + 2 :]
        check(
            len(set(path)) == p and len(swaps) == 3 * r and max(path + swaps) < N,
            "invalid edit",
        )
        output.append(
            (path, [tuple(swaps[i : i + 3]) for i in range(0, len(swaps), 3)])
        )
    check(0 < len(output) <= LIMIT, "edit budget")
    return output


class Visits:
    """Each nonrepeat vertex has exactly one incoming and one outgoing edge."""

    def __init__(self, word):
        order, _ = original()
        self.w = word
        self.k = 0
        self.cost = BASE
        self.live = {edge: 0 for edge in zip(order, order[1:] + order[:1], strict=True)}
        self.to = [None] * N
        for i, j in self.live:
            if i != word:
                self.to[i] = j
        self.lifetimes = []

    def remove(self, i, j):
        check((i, j) in self.live, "absent arc")
        prior = self.live.pop((i, j))
        if prior < self.k:
            self.lifetimes.append((prior, self.k, i, j))
        self.cost -= gain(i, j)
        if i != self.w:
            check(self.to[i] == j, "outdegree")
            self.to[i] = None

    def put(self, i, j):
        check(i != j and (i, j) not in self.live, "illegal new arc")
        if i != self.w:
            check(self.to[i] is None, "duplicate source")
            self.to[i] = j
        self.live[i, j] = self.k
        self.cost += gain(i, j)

    def step(self, path, swaps):
        self.k += 1
        check(path and self.w not in path and len(set(path)) == len(path), "bad path")
        targets = [self.to[i] for i in path]
        check(
            self.w not in targets and None not in targets,
            "path through repeated vertex",
        )
        # Replace i1->j1 ... im->jm by w->j1, i1->j2, ... im->w.
        # Thus all original in/out degrees persist and w gains one each.
        for i, j in zip(path, targets, strict=True):
            self.remove(i, j)
        for i, j in zip([self.w] + path, targets + [self.w], strict=True):
            self.put(i, j)
        for a, b, t in swaps:
            check(a != self.w and a != b, "invalid exchange")
            u = self.to[a]
            check(u != t, "exchange of identical heads")
            self.remove(a, u)
            self.remove(b, t)
            self.put(a, t)
            self.put(b, u)
        check(len(self.live) == N + self.k, "lost arc")

    def finish(self):
        end = self.k + 1
        self.lifetimes.extend((start, end, i, j) for (i, j), start in self.live.items())
        connected(N, end, self.lifetimes)

    def order(self, k):
        """Cut the Euler circuit at zero. Further loops at w cost three apiece."""
        check(self.k <= k <= LIMIT, "wrong requested multiplicity")
        w = self.w
        roots = sorted(j for i, j in self.live if i == w)
        check(len(roots) == 1 + self.k, "wrong repeated outdegree")
        out = [w] * (k - self.k)
        seen = bytearray(N)
        for i in roots:
            out.append(w)
            while i != w:
                check(not seen[i], "cycle outside hub")
                seen[i] = 1
                out.append(i)
                i = self.to[i]
        check(
            len(out) == N + k and sum(seen) == N - 1 and out.count(w) == k + 1,
            "omitted words",
        )
        t = out.index(0)
        out = out[t:] + out[:t]
        check(
            sum(gain(i, j) for i, j in zip(out, out[1:] + out[:1], strict=True))
            == self.cost,
            "changed circuit cost",
        )
        return out


def best(lines, k):
    check(type(k) is int and 0 <= k <= LIMIT, "invalid repeat budget")
    return min(c + p * k for c, p in lines)


def verify(word, price_bytes, edits):
    lines = prove_lines(word, price_bytes)
    moves = decode(edits)
    state = Visits(word)
    check(state.cost == best(lines, 0), "base mismatch")
    for n, (path, swaps) in enumerate(moves, 1):
        state.step(path, swaps)
        check(state.cost == best(lines, n), f"not tight at {word}:{n}")
    state.finish()
    # At this point a constant upper bound is attained by a connected tour.
    # Adding zero-saving self loops at w preserves equality at every larger k.
    check(
        lines[-1] == (state.cost, 0) and best(lines, LIMIT) == state.cost,
        "unproved tail",
    )
    check(best(lines, len(moves) - 1) < state.cost, "not the first plateau")
    return {
        "word": word,
        "lines": lines,
        "saturation": len(moves),
        "total_saved": state.cost - BASE,
        "families": LIMIT + 1,
        "joins": sum(len(row[1]) for row in moves),
        "longest_path": max(len(row[0]) for row in moves),
        "price_sha256": hashlib.sha256(price_bytes).hexdigest(),
        "edits_sha256": hashlib.sha256(edits.encode("ascii")).hexdigest(),
    }


def source(word):
    check(type(word) is int and word in WORDS, "unregistered word")
    return (HERE / f"word-{word}.bin").read_bytes(), (
        HERE / f"word-{word}.txt"
    ).read_text(encoding="ascii")


def materialize(word, k):
    check(type(k) is int and 0 <= k <= LIMIT, "invalid count")
    price, edits = source(word)
    lines = prove_lines(word, price)
    st = Visits(word)
    for arc, swaps in decode(edits)[:k]:
        st.step(arc, swaps)
    check(st.cost == best(lines, k), "failed equality")
    order = st.order(k)
    return order, parent.total_edges(3 * len(order) - st.cost, len(order))


def compare(reports):
    cases = original()[1]["contiguous"]
    out = []
    for row in cases:
        ref = {
            key: row[key]
            for key in ("assignment", "shared_ppm", "separate_ppm", "repeated_word")
        }
        w = ref["repeated_word"]
        for name in ("last_guarantee", "first_possible"):
            p = row[name]
            if p is None:
                continue
            k = p["extra"]
            s = best(reports[w]["lines"], k) if w is not None else BASE
            total = 3 * (N + k) - s
            check(p["data_writes"] == 3 * (N + k) - BASE, "grouped accounting")
            diff = p["data_writes"] - total
            out.append(
                {
                    **ref,
                    "endpoint": name,
                    "extra": k,
                    "grouped_edges": p["cyclic_edges"],
                    "separated_edges": total + 3 * (N + k),
                    "saved_writes": diff,
                }
            )
    return out


def extremes(rows):
    positive = [i for i in rows if i["extra"] > 0]
    labels = {
        "fewest": lambda r: r["saved_writes"],
        "most": lambda r: -r["saved_writes"],
        "greatest_share": lambda r: -Fraction(r["saved_writes"], r["grouped_edges"]),
    }
    return {
        name: min(positive, key=lambda r: (key(r), r["extra"], r["repeated_word"]))
        for name, key in labels.items()
    }


def calculate():
    parent.pinned(HERE / "plan.md", PLAN)
    reports = {}
    for w in WORDS:
        item = verify(w, *source(w))
        reports[w] = item
        print(w, item["lines"], item["saturation"], "connected", flush=True)
    rows = compare(reports)
    positive = [r for r in rows if r["extra"] > 0]
    zero = [r for r in rows if not r["extra"]]
    check(
        len(positive) == 38
        and len(zero) == 11
        and all(not r["saved_writes"] for r in zero),
        "incorrect scope",
    )
    return {
        **parent.FIXED,
        "plan": ISSUE,
        "parent_witness": parent.WITNESS,
        "cells": rows,
        "extremes": extremes(rows),
        "word_reports": list(reports.values()),
        "certified_integers": sum(r["families"] for r in reports.values()),
        "unresolved": 0,
        "tests": {
            "every_positive_better": all(r["saved_writes"] > 0 for r in positive),
            "below_one_percent": all(
                100 * r["saved_writes"] < r["grouped_edges"] for r in positive
            ),
            "complete": all(z["families"] == 1 + LIMIT for z in reports.values()),
        },
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    report = calculate()
    target = HERE / "summary.json"
    blob = parent.package(report)
    if args.record and not target.exists():
        with target.open("xb") as f:
            f.write(blob)
    check(target.read_bytes() == blob, "different proof summary")
    print(report["tests"], report["certified_integers"], "HOLD")
    print(json.dumps(report["extremes"], sort_keys=True))


if __name__ == "__main__":
    main()
