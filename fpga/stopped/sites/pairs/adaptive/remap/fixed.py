"""Validate the common fixed-list certificate with Python alone.

Run with -I. No solver, generated constraints or synthesis modules are used.
"""

import json
import zlib
from collections import Counter
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDERS = [
    (
        HERE.parents[1] / "recordings/four",
        486,
        "4d4dfbbee797078585240d4d70693f6f35587e1e798a0ec9bdad03fc6b785ae3",
    ),
    (
        HERE.parents[1] / "recordings/exchange4",
        426,
        "e876a386f13e31a8a4ad3bfc1e87c20ee608d0508563af1a7d276d79528ee5c4",
    ),
    (
        HERE / "records/four",
        453,
        "6ef62b01cbc7095c5444a38e03a3dc3d5d0a620558cb8627ae6d1a6cb6222b8e",
    ),
    (
        HERE / "records/exchange4",
        397,
        "62bd65bf28082e7c6d138d50846a494216901a8aaad4302c31751104d3e506e1",
    ),
]


def need(ok, reason):
    if not ok:
        raise ValueError("fixed diagnostic: " + reason)


def data(image):
    root, n, pin = FOLDERS[image]
    raw = (root / "index.json").read_bytes()
    need(sha256(raw).hexdigest() == pin, "index identity")
    rec = json.loads(raw)
    compressed = (root / "columns.bin.gz").read_bytes()
    need(sha256(compressed).hexdigest() == rec["gzip"], "compressed traces")
    nbytes = rec["columns"] * 65536
    decoder = zlib.decompressobj(31)
    buf = decoder.decompress(compressed, nbytes + 1)
    need(
        len(buf) == nbytes
        and decoder.eof
        and not decoder.unused_data
        and not decoder.unconsumed_tail,
        "archive size",
    )
    cols = [buf[i : i + 65536] for i in range(0, nbytes, 65536)]
    need(len(set(cols)) == len(cols), "nonunique column")
    classes = list(
        dict.fromkeys(
            tuple(cols[i] for i in row[2:10])
            for j, row in enumerate(rec["rows"])
            if image >= 2 or j != 42
        )
    )
    need(len(classes) == n and len(classes[0]) == 8, "class count")
    return classes


def support(a, b):
    # Equality of the *difference predicate* on all 512 blocks is checked
    # for each named pair. The responses themselves need not be periodic.
    diff = bytes(r[:8] != r[8:] for r in zip(*a, *b, strict=True))
    need(
        len(diff) == 65536 and diff == diff[:128] * 512 and any(diff),
        "unverified reduction",
    )
    return sum(v << j for j, v in enumerate(diff[:128]))


def requirements(images, triples):
    out = []
    for i, j, k in triples:
        need(
            type(i) is type(j) is type(k) is int
            and 0 <= i < 4
            and 0 <= j < k < len(images[i]),
            "class witness",
        )
        out.append(support(images[i][j], images[i][k]))
    return out


def lower(pieces, obligations):
    need(len(pieces) == 4 and all(m and m < 1 << 128 for m in pieces), "packing size")
    need(not any(a & b for a, b in combinations(pieces, 2)), "packing overlap")
    # Any five questions hitting all four disjoint sets can be ordered as
    # one in each block and one arbitrary question. Repeated residues are OK.
    blocks = [[x for x in range(128) if mask >> x & 1] for mask in pieces]
    whole = (1 << 128) - 1
    count = 0
    for options in product(*blocks):
        chosen = sum(1 << x for x in options)
        possible = whole
        for mask in obligations:
            if not mask & chosen:
                possible &= mask
                if not possible:
                    break
        need(not possible, "an unrestricted fifth input survives the lower certificate")
        count += 1
    return count


def histogram(images, addresses, threshold):
    need(
        all(type(x) is int and 0 <= x < 65536 for x in addresses)
        and len(set(addresses)) == len(addresses),
        "repeated or invalid address",
    )
    histogram = []
    for rows in images:
        returned = [
            tuple(bytes(column[x] for column in row) for x in addresses) for row in rows
        ]
        counts = Counter(
            sum(a != b for a, b in zip(x, y, strict=True))
            for x, y in combinations(returned, 2)
        )
        need(
            sum(counts.values()) == len(rows) * (len(rows) - 1) // 2
            and min(counts) >= threshold,
            "code distance",
        )
        histogram.append([counts[k] for k in range(len(addresses) + 1)])
    return histogram


def verify():
    images = list(map(data, range(4)))
    doc = json.loads((HERE / "fixed.json").read_bytes())
    need(
        doc["decision"] == "HOLD" and doc["physical"] is doc["approved"] is False,
        "scope",
    )
    basis = requirements(images, doc["disjoint"])
    others = requirements(images, doc["obstructions"])
    need(lower(basis, others) == 131072, "missing prefix")
    print(
        "Four disjoint sets",
        list(map(int.bit_count, basis)),
        len(others),
        "further pairs. All 131072 prefixes fail with any fifth address.",
    )
    for d, n in ((1, 6), (2, 8), (3, 12)):
        addr = doc["inputs_by_distance"][str(d)]
        need(len(addr) == n and (n == 4 * d or d == 1), "wrong cost")
        hist = histogram(images, addr, d)
        need(sum(map(sum, hist)) == 389364, "missing comparisons")
        print("minimum", n, "distance", d, "per-image histograms", hist)
    print(
        "Class identification only. Four calibrated digital images. No board or chip."
    )


if __name__ == "__main__":
    verify()
