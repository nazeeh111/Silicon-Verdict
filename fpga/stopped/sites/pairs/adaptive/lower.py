"""Read the archived columns directly. Every inequality here covers all addresses.

A row number denotes a case in the recorded order, never a physical gate ID.
No optimization module or simulator is imported.
"""

import json
import zlib
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Examples found by reducing impossible subproblems. The reader does not
# need the search procedure or an assumption about address periodicity.
CASES = {
    "four": (
        6,
        23,
        33,
        38,
        40,
        233,
        251,
        265,
        283,
        293,
        298,
        300,
        693,
        707,
        734,
        739,
        741,
    ),
    "exchange4": (1, 9, 12, 17, 19, 43, 56, 89, 92),
}
INDEX = {
    "four": "4d4dfbbee797078585240d4d70693f6f35587e1e798a0ec9bdad03fc6b785ae3",
    "exchange4": "e876a386f13e31a8a4ad3bfc1e87c20ee608d0508563af1a7d276d79528ee5c4",
}
FIXED = (17, 31, 61, 77, 122)
N = 65536


def need(condition, tag):
    if not condition:
        raise ValueError("diagnostic bound: " + tag)


def columns(mode):
    folder = ROOT / "recordings" / mode
    source = (folder / "index.json").read_bytes()
    need(sha256(source).hexdigest() == INDEX[mode], "image index")
    info = json.loads(source)
    packed = (folder / "columns.bin.gz").read_bytes()
    need(sha256(packed).hexdigest() == info["gzip"], "column archive")
    limit = info["columns"] * N
    dec = zlib.decompressobj(31)
    raw = dec.decompress(packed, limit + 1)
    need(
        len(raw) == limit
        and dec.eof
        and not dec.unconsumed_tail
        and not dec.unused_data,
        "column count",
    )
    data = [raw[i : i + N] for i in range(0, limit, N)]
    need(len(set(data)) == len(data), "nonunique columns")
    wanted = [(j, 0) for j in range(43)] + list(combinations(range(1, 42), 2))
    entries = []
    for sites, row in zip(wanted, info["rows"], strict=True):
        need(row[:2] == list(sites) and len(row) == 12, "scenario inventory")
        entries.append(tuple(data[i] for i in row[2:10]))
    return entries


def split_test(data, rows):
    selected = [data[i] for i in rows]
    need(
        len(selected) == len(set(selected))
        and 42 not in rows
        and all(len(k) == 8 and all(len(v) == N for v in k) for k in selected),
        "full-domain distinguishability",
    )
    # Evaluate unordered responses at every A+256Q. The binary alphabet
    # can depend on the address. Every branch still has at most two children.
    result = Counter()
    observations = [zip(*row, strict=True) for row in selected]
    for answers in zip(*observations, strict=True):
        counts = Counter(answers)
        need(len(counts) == 2, "branching")
        result[min(counts.values())] += 1
    need(sum(result.values()) == N, "all inputs")
    return dict(sorted(result.items()))


def partition(data, x):
    seen = {}
    values = [tuple(v[x] for v in case) for case in data]
    return tuple(seen.setdefault(word, len(seen)) for word in values)


def healthy_bound(data):
    # Until the first mismatch, three challengers all follow the same
    # healthy transcript. No query can eliminate two of these together.
    hit = []
    for i in (299, 43, 1):
        masks = set()
        for a, (left, right) in enumerate(
            zip(zip(*data[0], strict=True), zip(*data[i], strict=True), strict=True)
        ):
            if left != right:
                masks.add(a)
        need(bool(masks), "undetectable challenger")
        hit.append(masks)
    need(
        not any(a & b for a, b in combinations(hit, 2)), "overlapping healthy witnesses"
    )
    return tuple(map(len, hit))


def verify():
    images = []
    lower = {}
    for mode, rows in CASES.items():
        data = columns(mode)
        groups = list(dict.fromkeys(data[:42] + data[43:]))
        need(len(groups) == (486 if mode == "four" else 426), "classes")
        if mode == "four":
            print("Disjoint healthy supports", healthy_bound(data))
        histogram = split_test(data, rows)
        lower[mode] = (len(rows) - 1).bit_length()
        print(
            mode,
            len(rows),
            "functions, smaller binary branch counts",
            histogram,
            "minimum depth at least",
            lower[mode],
        )
        images.append(groups)

    # Even a configuration-blind policy can use this five-probe list.
    # Replace the one lost address x by x+128 and retry that decision.
    everyone = images[0] + images[1]
    for x in FIXED:
        need(
            partition(everyone, x) == partition(everyone, x + 128),
            "replacement partition",
        )
    for lost in (None, *FIXED):
        seq = tuple(x + (128 if x == lost else 0) for x in FIXED)
        need(len(set(seq)) == 5 and lost not in seq, "repeated address")
        for groups in images:
            replies = zip(*(partition(groups, x) for x in seq), strict=True)
            need(len(set(replies)) == len(groups), "identification")
    need(max(lower.values()) == 5, "depth")
    print(
        "Common clean worst depth 5. One known erasure 6 by erasing the first input and by replacement. No physical guarantee."
    )
    return lower


if __name__ == "__main__":
    verify()
