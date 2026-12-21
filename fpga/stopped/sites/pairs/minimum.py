"""Standalone proof reader for both images. No fitted search or simulator modules."""

import argparse
import csv
import hashlib
import io
import json
import subprocess
import zlib
from collections import Counter
from itertools import combinations, product
from pathlib import Path

DIR = Path(__file__).resolve().parent
IMAGES = {
    "four": "4d4dfbbee797078585240d4d70693f6f35587e1e798a0ec9bdad03fc6b785ae3",
    "exchange4": "e876a386f13e31a8a4ad3bfc1e87c20ee608d0508563af1a7d276d79528ee5c4",
}
STREAM = {
    "four": "3ba4e809c7b08f5d2b0ec83d11ce55edf0ce5386356b316febeaadbb04edb185",
    "exchange4": "c649bef862ced86a58b1fbaca10075c498154a875d81ac4498780ada08d7bcb1",
}
REPORT = "bca58cd95abaeec8921cc7932353c951db408143ba1b4514cbf1f48e35af8938"
PRIOR = "0d51514389870c0e2b0591008e01eef75f3cd6a8965bc8a0d91ba521aae19831"
N = 65536


def need(flag, why):
    if not flag:
        raise ValueError(why)


def pinned(name, pin):
    raw = (DIR / name).read_bytes()
    need(hashlib.sha256(raw).hexdigest() == pin, "changed " + str(name))
    return raw


def record():
    spec = json.loads(pinned("minimum.json", REPORT))
    need(
        spec["physical"] is False
        and spec["approved"] is False
        and spec["decision"] == "HOLD",
        "evidence",
    )
    pinned("transfer/outcomes.json", spec["scores"])
    pinned(
        "reserve-plan.md",
        "5406158225d162e28b136d8c9a23d2ca9109ed40a3095ace28cd156e43b91fab",
    )
    return spec


class Image:
    def __init__(self, mode):
        self.mode = mode
        base = Path("recordings") / mode
        manifest = json.loads(pinned(base / "index.json", IMAGES[mode]))
        buf = pinned(base / "columns.bin.gz", manifest["gzip"])
        n = N * manifest["columns"]
        dc = zlib.decompressobj(31)
        data = dc.decompress(buf, n + 1)
        need(
            dc.eof and not dc.unused_data and not dc.unconsumed_tail and len(data) == n,
            "column archive",
        )
        cols = [data[j : j + N] for j in range(0, n, N)]
        need(len(set(cols)) == len(cols), "duplicate column")
        self.labels = [*((j, 0) for j in range(43)), *combinations(range(1, 42), 2)]
        self.samples = []
        self.members = {}
        for j, (row, sites) in enumerate(
            zip(manifest["rows"], self.labels, strict=True)
        ):
            need(
                tuple(row[:2]) == sites
                and len(row) == 12
                and all(type(k) is int and 0 <= k < len(cols) for k in row[2:]),
                "record sequence",
            )
            trace = tuple(cols[k] for k in row[2:])
            self.samples.append(trace)
            if j != 42:
                self.members.setdefault(trace[:8], []).append(j)
        self.groups = list(self.members.values())
        need(
            len(self.groups) == {"four": 486, "exchange4": 426}[mode]
            and self.groups[0][0] == 0,
            "class partition",
        )

    def values(self, case, i):
        return bytes(x[i] for x in self.samples[case])

    def code(self, case, probes):
        return tuple(bytes(x[i] for x in self.samples[case][:8]) for i in probes)

    def words(self, probes):
        return [self.code(group[0], probes) for group in self.groups]

    def reconstruct(self, sink):
        h = hashlib.sha256()
        for trace in self.samples:
            payload = bytearray(10 * N)
            for i, x in enumerate(trace):
                payload[i::10] = x
            h.update(payload)
            if sink:
                sink.write(payload)
        need(h.hexdigest() == STREAM[self.mode], "stream identity")


def counts(images, probes, detect):
    need(
        len(set(probes)) == len(probes)
        and all(type(i) is int and 0 <= i < N for i in probes),
        "input set",
    )
    observed = [0] * (len(probes) + 1)
    for image in images.values():
        rows = image.words(probes)
        for a, b in product(rows[:1], rows[1:]) if detect else combinations(rows, 2):
            observed[sum(u != v for u, v in zip(a, b, strict=True))] += 1
    return observed


def unresolved(images, probes, detect):
    result = 0
    for image in images.values():
        rows = image.words(probes)
        n = Counter(rows)
        result += (
            n[rows[0]] - 1 if detect else sum(v * (v - 1) // 2 for v in n.values())
        )
    return result


def pattern(images, pair, detect=False):
    mode, a, b = pair
    need(
        type(a) is type(b) is int
        and 0 <= a < b < 863
        and 42 not in (a, b)
        and (not detect or a == 0),
        "invalid witness",
    )
    left, right = [images[mode].samples[k][:8] for k in (a, b)]
    # This checks every address, including nonzero Q. Only named lower
    # bound predicates can use the reduction to residues modulo 128.
    raw = bytes(int(row[:8] != row[8:]) for row in zip(*left, *right, strict=True))
    need(len(raw) == N and raw[:128] * 512 == raw, "failed periodicity")
    chosen = {i for i, v in enumerate(raw[:128]) if v}
    need(chosen, "identical classes")
    return chosen


def lower(images, doc, detect):
    basis = [pattern(images, p, detect) for p in doc["disjoint"]]
    need(all(not x & y for x, y in combinations(basis, 2)), "overlap")
    if detect:
        return len(basis)
    extras = [pattern(images, t) for t in doc["others"]]
    need(
        len(basis) == 4
        and list(map(len, basis)) == doc["sizes"]
        and doc["period"] == 128,
        "dimensions",
    )
    tested = 0
    # Four distinct inputs would have to dedicate one to each basis set.
    # For every such tuple we exhibit an unmet obligation.
    for residues in product(*basis):
        need(
            any(e.isdisjoint(residues) for e in extras), "four-input lower bound failed"
        )
        tested += 1
    need(tested == doc["products"] == 262144, "case count")
    return len(basis) + 1


def certificate(images, doc):
    summary = {}
    for key, fit in doc["objectives"].items():
        detect = key == "detect"
        cost = fit["minimum"]
        selected = fit["inputs"]
        need(cost == len(selected) == lower(images, fit["lower"], detect), "open gap")
        hist = counts(images, selected, detect)
        need(
            hist[0] == 0 and hist == fit["distances"] and sum(hist) == fit["pairs"],
            "upper bound",
        )
        old = fit["previous"]
        need(
            old["inputs"] == ([6] if detect else [19, 30, 47])
            and unresolved(images, old["inputs"], detect) == old["unresolved"],
            "old probe score",
        )
        length = fit["prefix_needs"]
        need(
            unresolved(images, range(length), detect) == 0
            and unresolved(images, range(length - 1), detect) > 0,
            "prefix",
        )
        used = []
        for row in fit["greedy"]:
            used.append(row["input"])
            need(
                unresolved(images, used, detect) == row["remaining_pairs"],
                "greedy count",
            )
        need(
            len(used) >= cost
            and len(set(used)) == len(used)
            and fit["greedy"][-1]["remaining_pairs"] == 0,
            "greedy schedule",
        )
        need(
            {
                "ascending": unresolved(images, range(cost), detect),
                "greedy": unresolved(images, used[:cost], detect),
                "fitted": 0,
            }
            == fit["remaining_at_minimum"],
            "matched budgets",
        )
        summary[key] = cost
    for target, r in zip((2, 3), doc["diagnosis_multicover"], strict=True):
        hist = counts(images, r["inputs"], False)
        lb = len(doc["objectives"]["diagnose"]["lower"]["disjoint"]) * target
        need(
            hist == r["distances"]
            and hist[target] > 0
            and sum(hist[:target]) == 0
            and r["distance"] == target
            and r["minimum"] == r["lower"] == lb == len(r["inputs"]),
            "robust distance",
        )
        summary[f"distance_{target}"] = lb
    need(doc["fractional_minimum"] == 4 and summary["distance_2"] == 8, "half cover")
    return summary


def challenges(images):
    lines = []
    schedule = list(
        csv.DictReader(io.StringIO(pinned("wire-inputs.csv", PRIOR).decode("ascii")))
    )
    for row in schedule:
        mode = row["mode"]
        left, right, record, a, q = map(
            int, [row[k] for k in ["left", "right", "record", "a", "q"]]
        )
        vals = images[mode].values(record, a + 256 * q)
        need(vals.hex() == row["bytes"], "frozen serial prediction")
        if row["arm"] == "both":
            lines.append(
                " ".join(map(str, [mode, left, right, a + 256 * q, *vals])) + "\n"
            )
    need(len(lines) == 3718, "misses")
    return "".join(lines).encode("ascii")


def compiled(images, doc, directory, compiler):
    directory.mkdir(exist_ok=False, parents=True)
    program = directory / "scan"
    subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-O3",
            "-pedantic",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(DIR / "scan.cc"),
            "-o",
            str(program),
        ],
        check=True,
    )
    with (
        (directory / "results.txt").open("xb") as out,
        subprocess.Popen(
            [str(program.resolve())], cwd=directory, stdin=subprocess.PIPE, stdout=out
        ) as reader,
    ):
        try:
            for image in images.values():
                image.reconstruct(reader.stdin)
        finally:
            reader.stdin.close()
        need(reader.wait(timeout=14400) == 0, "raw scan")


def compare(images, doc, base):
    receipts = json.loads(pinned("transfer/outcomes.json", doc["scores"]))["results"]
    need(images.keys() == receipts.keys() == IMAGES.keys(), "incomplete image set")
    expected = ""
    for mode, im in images.items():
        expected += f"{mode} classes {len(im.groups)}\n"
        name = mode + ".csv"
        expected_table = pinned(Path("transfer") / name, receipts[mode]["table"])
        need(
            len(expected_table.splitlines()) == 821
            and (base / name).read_bytes() == expected_table,
            "pair counts",
        )
    for task in ("detect", "diagnose"):
        for r in doc["objectives"][task]["greedy"]:
            expected += f"{task} {r['input']} {r['remaining_pairs']}\n"
    need(
        (base / "results.txt").read_bytes() == expected.encode(),
        "best marginal and tie break",
    )
    need((base / "misses.txt").read_bytes() == challenges(images), "population differs")
    print(
        "Raw sweep matches all 1640 rows, 3718 double misses and both greedy sequences."
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    sweep = args.add_mutually_exclusive_group()
    sweep.add_argument(
        "--raw", type=Path, help="compile and run a new independent full scan"
    )
    sweep.add_argument("--checked", type=Path, help="compare outputs from scan.cc")
    args.add_argument("--cxx", default="c++")
    opt = args.parse_args()
    paper = record()
    graphs = {name: Image(name) for name in IMAGES}
    print(
        certificate(graphs, paper),
        "exact minima. Simulated data only. HOLD",
        flush=True,
    )
    if opt.raw:
        compiled(graphs, paper, opt.raw, opt.cxx)
    if opt.raw or opt.checked:
        compare(graphs, paper, opt.raw or opt.checked)
