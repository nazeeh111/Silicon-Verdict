"""Form the full design population without passing any response fields to allocation."""

import argparse
import csv
import hashlib
import io
import itertools
from collections import Counter
from pathlib import Path

from manufacturing.records import digest, formatted, require

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data/sweep_results.csv"
RAW = "47a94e76e433ef7b40befcb8fa117caf9b858cf9b9b0fe25a25057cb581fa1f5"
BLOB = "6e5ad5946cb03bf598dd535001a1ac25ace55002"
COMMIT = "8f9dcff6f497e24ee480142870df8c63d48b8761"
DRIVER = "51843ca3813408867350cad9e06fe4fd3822b44ec4917d49e75775413b1e6cf1"
NOTICE = "ce1485fea067d71f17ce6dda56acf27df76614224bfad2dcecc46b8e715a9dd2"
PLAN = "68e61bb9483588594b9e5bf5babc03b3b5194792e5e9327b3751429f5851af5d"
INDEX = ROOT / "roles.json"
LOCK = "f228498a82c119e21bf7a5d1c11c663152be8cda84e08ecd75b17e1a4df8c95a"
HEADER = [
    "design",
    "tag",
    "clock_period",
    "freq_mhz",
    "core_util",
    "density",
    "synth_strategy",
    "wns",
    "spef_wns",
    "tns",
    "spef_tns",
    "core_area_um2",
    "cell_count",
    "critical_path_ns",
    "power_typical_internal_uW",
    "power_typical_switching_uW",
    "power_typical_leakage_uW",
    "status",
]
DESIGNS = ("spm", "picorv32", "ai_accel")
PERIOD = (40, 45, 50, 55, 60, 70, 80, 100)
UTIL = (35, 40, 45, 50, 55)
DENS = (4, 5, 6)
STRATEGY = (0, 1, 2, 3)
COUNTS = {
    "development": 80,
    "within": 40,
    "transfer": 102,
    "duplicates": 18,
    "accelerator": 5,
    "partial": 1,
    "absent": 114,
}


def inputs(raw):
    require(
        digest(raw) == RAW
        and hashlib.sha1(
            b"blob " + str(len(raw)).encode() + b"\0" + raw, usedforsecurity=False
        ).hexdigest()
        == BLOB,
        "unrecognized release",
    )
    reader = csv.reader(io.StringIO(raw.decode("ascii"), newline=""), strict=True)
    require(next(reader) == HEADER, "different schema")
    for index, row in enumerate(reader, 1):
        require(len(row) == len(HEADER), "ragged CSV")
        yield index, tuple(row[:7])


def names(design, c, u, d, i):
    return (
        design,
        f"{design}_c{c:03d}_u{u}_d{d}_s{i}",
        f"{c / 10:.1f}",
        str(round(10000 / c, 1)),
        str(u),
        f"{d / 10:.1f}",
        str(i),
    )


def ranks(c):
    return sorted(
        [names("spm", c, u, d, 0)[1] for u, d in itertools.product(UTIL, DENS)],
        key=lambda k: digest(("SV:skygrid:v1/" + k).encode("ascii")),
    )


def assign(design, clock, key, n):
    if design == "spm":
        require(n == [1] * 4, "unexpected SPM block")
        return "development" if ranks(clock).index(key) < 10 else "within"
    if design == "picorv32":
        require(n in ([1] * 4, [2] * 4), "unexpected CPU block")
        return "duplicates" if n[0] == 2 else "transfer"
    require(
        design == "ai_accel" and n in ([1] * 4, [1, 0, 0, 0], [0] * 4),
        "unexpected accelerator block",
    )
    return {0: "absent", 1: "partial", 4: "accelerator"}[sum(n)]


def partition(items):
    lookup = {}
    for idx, k in items:
        require(type(idx) is int and len(k) == 7, "only allocation inputs allowed")
        lookup.setdefault(k, []).append(idx)
    groups = {}
    seen = []
    for design, c, u, d in itertools.product(DESIGNS, PERIOD, UTIL, DENS):
        cases = [names(design, c, u, d, i) for i in STRATEGY]
        where = [lookup.pop(q, []) for q in cases]
        seen.extend(itertools.chain.from_iterable(where))
        group = cases[0][1][:-3]
        role = assign(design, c, cases[0][1], list(map(len, where)))
        groups[group] = {"role": role, "coordinates": [c, u, d], "positions": where}
    require(
        not lookup
        and sorted(seen) == list(range(1, 1054))
        and len(groups) == 360
        and Counter(x["role"] for x in groups.values()) == COUNTS,
        "wrong population",
    )
    return groups


def build(raw):
    require(digest((ROOT / "split.md").read_bytes()) == PLAN, "allocation plan changed")
    groups = partition(inputs(raw))
    return {
        "roles": COUNTS,
        "blocks": groups,
        "source_sha256": RAW,
        "source_commit": COMMIT,
        "plan": PLAN,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def verify(raw):
    doc = build(raw)
    require(
        digest(formatted(doc)) == LOCK and formatted(doc) == INDEX.read_bytes(),
        "split changed",
    )
    return doc["blocks"]


def development(raw):
    blocks = verify(raw)
    keep = {
        i
        for v in blocks.values()
        if v["role"] == "development"
        for (i,) in v["positions"]
    }
    require(len(keep) == 320, "development scope")
    rows = csv.DictReader(io.StringIO(raw.decode("ascii"), newline=""), strict=True)
    for i, row in enumerate(rows, 1):
        if i in keep:
            require(row["design"] == "spm", "unexpected design")
            yield row


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, default=SOURCE)
    cli.add_argument("--write", action="store_true")
    opts = cli.parse_args()
    data = opts.input.read_bytes()
    if opts.write:
        result = build(data)
        with INDEX.open("xb") as out:
            out.write(formatted(result))
        print(digest(formatted(result)), result["roles"])
    else:
        print(LOCK, Counter(block["role"] for block in verify(data).values()))
