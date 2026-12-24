"""Check the entire column translation directly after verifying the circuit map.

Read the two stored gzip buffers without the scoring or simulation modules.
A column key is the complete 65536-byte response, including repeated fields.
"""

import gzip
import json
from collections import Counter
from hashlib import sha256
from itertools import combinations

from . import check


def unpack(root, n):
    idx = (root / "index.json").read_bytes()
    source = (root / "columns.bin.gz").read_bytes()
    meta = json.loads((root / "receipt.json").read_text())
    doc = json.loads(idx)
    check.need(
        check.sha(idx) == meta["inputs"]["index.json"]
        and check.sha(source) == meta["inputs"]["columns.bin.gz"] == doc["gzip"],
        "changed columns",
    )
    check.need(
        doc["logic"] == meta["logic"] and doc["image"] == meta["image"],
        "logic identity",
    )
    data = gzip.decompress(source)
    check.need(len(data) == doc["columns"] * 65536, "column extent")
    chunks = [data[i : i + 65536] for i in range(0, len(data), 65536)]
    check.need(len(set(chunks)) == len(chunks), "non-canonical duplicates")
    keys = [(j, 0) for j in range(n + 1)] + list(combinations(range(1, n + 1), 2))
    check.need(len(doc["rows"]) == len(keys) == meta["cases"], "label inventory")
    result = {}
    for pair, row in zip(keys, doc["rows"], strict=True):
        check.need(
            tuple(row[:2]) == pair
            and len(row) == 12
            and all(type(i) is int and 0 <= i < len(chunks) for i in row[2:]),
            "label or field",
        )
        result[pair] = tuple(chunks[i] for i in row[2:])
    return doc, result


def translated(pair, permutation):
    mapped = sorted(permutation[i] for i in pair if i != 0)
    return tuple(mapped + [0] * (2 - len(mapped)))


def compare(mode):
    a, b, c = check.read(mode)
    proof = check.verify(a, b, c)
    old, new = [
        unpack(check.HERE.parent / k / mode, proof["sites"])
        for k in ("records", "linux")
    ]
    for g, (header, _) in zip((a, b), (old, new), strict=True):
        check.need(
            header["logic"] == check.sha(g.source)
            and [r["q"] for r in header["sites"]] == g.panel
            and [tuple(r["location"][1:]) for r in header["sites"]]
            == [g.sites[q] for q in g.panel],
            "site order",
        )
    before, after = old[1], new[1]
    check.need(
        Counter(before.values()) == Counter(after.values()), "different field inventory"
    )
    direct = 0
    h = sha256()
    for label, source in before.items():
        direct += int(source == after[label])
        recovered = after[translated(label, c["perm"])]
        check.need(source == recovered, "renumbered response mismatch")
        # The acquisition interleaved lanes 6..13 and both echoes
        # at each address. Reconstruct that exact byte stream from Linux.
        body = bytearray(655360)
        for j, field in enumerate(recovered):
            body[j::10] = field
        h.update(body)
    check.need(
        h.hexdigest() == old[0]["receipt"]["outputs"]["samples.bin"], "historical order"
    )
    return {
        "raw": h.hexdigest(),
        "labels": len(before),
        "without": direct,
        "bytes": 655360 * len(before),
    }


if __name__ == "__main__":
    for mode in ("four", "exchange4"):
        print(mode, compare(mode))
