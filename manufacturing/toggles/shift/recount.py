"""Audit the two translations with a separate, data-only integer reader.

No extraction code, C++ score evaluator, paired solver or policy implementation
is imported. Regenerate the paired buffer separately for an end-to-end replay.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import struct
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = "798b88fcfdbdb100c216731448a1b8b4fb4245847ad007627c12177db9c92bd3"
ORIGIN = "f9489bbb8d22273570083430847632a6287f3f14"
SIDES = ("west", "east")
METHODS = ("incident", "diagonal", "ground", "lower", "upper", "full")
RULES = ("printed", *SIDES, *METHODS[:-1], "midpoint", "seven", "full")
PAIR = (
    "single-0",
    "single-1",
    "single-2",
    "single-4",
    "paired-0",
    "paired-1",
    "paired-2",
    "paired-4",
    "exact",
)
STAGES = ("original", "cancel", *PAIR)
HEADER = [
    "word",
    "A",
    "B",
    "product",
    "filter",
    "moving",
    "full_sign",
    "diagonal_sign",
    "certificates",
    *RULES,
    *(f"{s}_{k}_{b}" for s in SIDES for k in METHODS for b in ("lo", "hi")),
]
SCALE = 50_000_000_000_000
RADIUS = 10**15
ROW = struct.Struct("<22q")
N = 2**16


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def intersect(a, b):
    lo = max(a[0], b[0])
    hi = min(a[1], b[1])
    require(lo <= hi, "incompatible intervals")
    return lo, hi


def flags(pair, left, right, ref):
    by = tuple(zip(pair[::2], pair[1::2], strict=True))
    require(all(l <= h for l, h in by), "inverted polynomial")
    separate = (
        left["lower"][0] - right["upper"][1],
        left["upper"][1] - right["lower"][0],
    )
    start = intersect(separate, (by[0][0], by[1][1]))
    steps = [separate, start]
    for row in by[2:6]:
        steps.append(intersect(steps[-1], row))
    carry = start
    for i, row in enumerate(by[6:10]):
        carry = intersect(intersect(carry, row), steps[2 + i])
        steps.append(carry)
    steps.append(by[10])
    # A published claim must agree with *both* independent interval totals.
    exact = intersect(by[10], ref)
    require(exact[1] < 0 or exact[0] > 0, "unresolved signed direct check")
    out = ""
    for step in steps:
        intersect(step, exact)
        out += "W" if step[1] < 0 else "E" if step[0] > 0 else "0"
    require(out[-1] in "WE" and set(out) <= {"0", out[-1]}, "false certificate")
    return out


def choose(lo, hi):
    if lo > 0:
        return 1
    if hi < 0:
        return -1
    require(lo == hi == 0, "reference tie not resolved by archived endpoints")
    return 0


def gap(a, b):
    return a[0] - b[1], a[1] - b[0]


def radius(a, b):
    x, y = a
    u, v = b
    require(0 < x <= y < u <= v, "cannot publish a positive margin")
    return [(u - y) * RADIUS // (y + u), ((v - x) * RADIUS + v + x - 1) // (v + x)]


def load(mode, folder=None, save=False):
    require(mode in ("mixed", "swapped"), "unknown assignment")
    root = HERE / mode
    doc = json.loads((root / "result.json").read_bytes())
    projected = gzip.decompress((root / "projected.json.gz").read_bytes())
    original = json.loads(projected)
    csvdata = gzip.decompress((root / "words.csv.gz").read_bytes())
    require(
        doc["assignment"] == mode
        and doc["protocol"] == sha((HERE / "plan.md").read_bytes()) == PLAN
        and doc["registration"] == ORIGIN
        and doc["projection"] == sha(projected)
        and doc["gate_record"]
        == sha((HERE.parent / "records/gate-replay.json").read_bytes())
        and doc["physical"]
        is doc["approved"]
        is original["physical"]
        is original["approved"]
        is False
        and doc["decision"] == "HOLD"
        and doc["isolated_pair_eligible"] is original["eligible"] is True
        and doc["score_unit_per_fF"] == SCALE
        and doc["radius_per_one"] == RADIUS
        and doc["stage_order"] == list(STAGES)
        and not doc["fallbacks"]
        and doc["paired_unavailable"] is None
        and doc["n"] == N
        and doc["controls"] == doc["false_certificates"] == 0
        and doc["word_records_sha256"] == sha(csvdata),
        "record or assumptions changed",
    )
    req = doc["methods"]["paired"]
    require(req["columns"] == ["floor", "ceiling", *PAIR], "polynomial order")
    packed = root / "paired.bin.gz"
    if folder:
        source = (folder / (mode + "-paired.bin")).read_bytes()
        require(
            sha(source) == req["digest"] and len(source) == N * ROW.size,
            "paired buffer",
        )
        if save and not packed.exists():
            with packed.open("xb") as w:
                w.write(gzip.compress(source, compresslevel=3, mtime=0))
    pair = gzip.decompress(packed.read_bytes())
    require(
        sha(pair) == req["digest"] and len(pair) == N * ROW.size, "archived comparison"
    )
    printed = [original["cases"][k]["printed_total"] for k in SIDES]
    require(printed[0] != printed[1] and min(printed) > 0, "ambiguous printed order")
    return doc, csvdata, pair, int(printed[1] < printed[0])


def audit(mode, folder=None, save=False):
    result, raw, trial, printed = load(mode, folder, save)
    rows = csv.reader(io.StringIO(raw.decode("ascii")))
    require(next(rows) == HEADER, "invalid row definition")
    hist = Counter()
    totals = [[0, 0], [0, 0]]
    flags_by_method = [0] * len(STAGES)
    rules = {
        k: {
            "wrong": 0,
            "ties": 0,
            "cost": [0, 0],
            "maximum": [0, 0],
            "first_high_lower": None,
        }
        for k in RULES
    }
    radii = []
    counts = {str(10**k): [0, 0] for k in range(8)}
    digests = [hashlib.sha256(), hashlib.sha256()]
    examples = {}
    labels = Counter()
    misses = {k: [] for k in ("seven", "midpoint")}
    for n, (row, pair) in enumerate(zip(rows, ROW.iter_unpack(trial), strict=True)):
        a, b = n % 256, n // 256
        product, filter_value = a * b ^ 53257, (37 * a + 45 * b) % 256
        require(
            len(row) == len(HEADER)
            and list(map(int, row[:6])) == [n, a, b, product, filter_value, 1]
            and (product, filter_value) != (n, b),
            "wrong input or launch",
        )
        values = list(map(int, row[20:]))
        boxes = []
        for j in range(2):
            cols = values[12 * j : 12 * j + 12]
            digests[j].update(ROW.pack(*cols, *([0] * 10)))
            require(
                all(0 < l <= h for l, h in zip(cols[::2], cols[1::2], strict=True)),
                "invalid score",
            )
            s = dict(zip(METHODS, zip(cols[::2], cols[1::2], strict=True), strict=True))
            require(
                s["lower"][1] <= s["full"][0] <= s["full"][1] <= s["upper"][0],
                "separate enclosure",
            )
            boxes.append(s)
        diffs = {m: gap(boxes[0][m], boxes[1][m]) for m in METHODS}
        for rule, h in (("midpoint", 8), ("seven", 7)):
            diffs[rule] = tuple(
                (16 - h) * u + h * v
                for u, v in zip(diffs["lower"], diffs["upper"], strict=True)
            )
        signs = {k: choose(*v) for k, v in diffs.items()}
        fs, ds = signs["full"], signs["diagonal"]
        require(fs and [fs, ds] == list(map(int, row[6:8])), "signed order")
        answers = {
            "printed": printed,
            "west": 0,
            "east": 1,
            **{k: int(s > 0) for k, s in signs.items()},
        }
        require(
            [SIDES[answers[k]] for k in RULES] == row[9:20],
            "candidate does not minimize stated model",
        )
        winner = answers["full"]
        labels[SIDES[winner]] += 1
        hist[f"{ds:+d}/{fs:+d}"] += 1
        proof = flags(pair, *boxes, diffs["full"])
        require(
            proof == row[8] and proof[-1] == "WE"[winner],
            "claimed stage, truth or winner",
        )
        for k, v in enumerate(proof):
            flags_by_method[k] += int(v != "0")
        for key, hit in (
            ("reversal", fs * ds == -1),
            ("miss", answers["midpoint"] != winner),
            ("unresolved", proof[-2] == "0"),
            ("comparison", proof[0] == "0" and proof[-2] != "0"),
        ):
            if hit:
                examples.setdefault(key, n)
        exact = [s["full"] for s in boxes]
        for i, (lo, hi) in enumerate(exact):
            totals[i][0] += lo
            totals[i][1] += hi
        cost = gap(exact[1 - winner], exact[winner])
        rad = radius(exact[winner], exact[1 - winner])
        radii.append((rad[0], rad[1], n))
        for tag, entry in counts.items():
            # Compare unrounded scaled sums, including exact equality.
            j = int(tag)
            for i in range(2):
                small = exact[winner][1 - i]
                large = exact[1 - winner][i]
                entry[i] += int((large - small) * 10**9 > (small + large) * j)
        for k, index in answers.items():
            v = rules[k]
            v["ties"] += int(signs.get(k, 1) == 0)
            if index == winner:
                continue
            if k in misses:
                misses[k].append(n)
            v["wrong"] += 1
            if cost[0] > v["maximum"][0]:
                v["first_high_lower"] = n
            for i in range(2):
                v["cost"][i] += cost[i]
                v["maximum"][i] = max(v["maximum"][i], cost[i])
    require(
        [q.hexdigest() for q in digests]
        == [result["methods"][k]["digest"] for k in SIDES],
        "different independent score bytes",
    )
    require(n == N - 1 and sum(hist.values()) == N, "short table")
    rank = {
        str(j): [sorted(r[i] for r in radii)[j - 1] for i in (0, 1)]
        for j in (1, (N + 19) // 20, N // 2)
    }
    wins = int(choose(*gap(*totals)) > 0)
    minimax = int(choose(*gap(*(rules[k]["maximum"] for k in SIDES))) > 0)
    reversed_count = hist["+1/-1"] + hist["-1/+1"]
    expected = {
        "uniform": SIDES[wins],
        "minimax": SIDES[minimax],
        "sums": totals,
        "fixed_radius": radius(totals[wins], totals[1 - wins]),
        "moving_radius_ranks": rank,
        "frame": {"moving": N, "reversed": reversed_count, "ties": 0, **labels},
        "diagonal_vs_full": dict(hist),
        "certificates": dict(zip(STAGES, flags_by_method, strict=True)),
        "policies": rules,
        "strict_winners_at_ppb": counts,
        "examples": examples,
        "forecasts": {
            "paired_95": 100 * flags_by_method[-2] >= 95 * N,
            "reversal": reversed_count > 0,
            "midpoint_per_mille": 1000 * rules["midpoint"]["wrong"] <= N,
        },
    }
    for k, v in expected.items():
        require(result[k] == v, f"recount mismatch in {k}")
    print(
        mode,
        "diagonal",
        reversed_count,
        "strict certificates",
        flags_by_method,
        "misses",
        misses,
        "smallest",
        min(radii),
        "HOLD",
    )
    return expected


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=("mixed", "swapped"))
    cli.add_argument("--folder", type=Path)
    cli.add_argument("--keep-pairs", action="store_true")
    args = cli.parse_args()
    require(not args.keep_pairs or args.folder is not None, "missing input")
    for assignment in (args.mode,) if args.mode else ("mixed", "swapped"):
        audit(assignment, args.folder, args.keep_pairs)
