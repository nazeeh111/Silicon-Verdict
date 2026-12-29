"""Standalone proof reader. Python standard library only. Run with -IB."""

import csv
import hashlib
import io
import json
import zlib
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from itertools import combinations, product
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    "plan.md": "c8fd0c48e530f4a6fb4f4736b38e638fdb441a3bad73c0b2bd4a7964bb5b9134",
    "../estimates/probes.csv": "29dc84d40059d006cffd6311159796997beb3a628bfc15f0bed8c271c6906e7a",
}
METHODS = ("direct", "signed", "binary", "skew")
ARMS = ("four", "exchange4")
SINGLE = (0, 5, 10, 15)
ALL = tuple(range(16))
PICKS = tuple(divmod(k, 4) for k in ALL)
VIEWS = ("ff", "tt", "ss")
LIMIT = 40 * 1024**2


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pretty(doc):
    return (json.dumps(doc, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def exact(a, b, label):
    need(pretty(a) == pretty(b), label)


def enrollment():
    families = []
    for m in (1, 4, 16):

        def boundary(n, m=m):
            scale = 10**8
            # Integer floor by testing each place, independent of the binary search.
            value = 0
            for digit in range(7, -1, -1):
                while (value + 10**digit) ** n * 20 * m <= scale**n:
                    value += 10**digit
            return [value, value + 1]

        rows = []
        for p in (90, 95):
            # Polynomial update with success weight p and failure weight 100-p.
            # Only coefficients 0 through 3 contribute to the four decisions.
            a, b, c, d = 1, 0, 0, 0
            n = 0
            cutoffs = []
            while len(cutoffs) < 4:
                n += 1
                q = 100 - p
                a, b, c, d = a * p, b * p + a * q, c * p + b * q, d * p + c * q
                if sum((a, b, c, d)[: len(cutoffs) + 1]) * m * 20 <= 100**n:
                    cutoffs.append(n)
                need(n <= 300, "unresolved enrollment")
            rows.append(
                {"content_percent": p, "minimum_units_for_0_through_3_misses": cutoffs}
            )
        families.append(
            {
                "policy_count": m,
                "all_three_pass_content": boundary(3),
                "one_unit_content": boundary(1),
                "enrollment": rows,
            }
        )
    return {
        "schema": "sv-four-pilot-design-1",
        "interpretation": "conditional_planning_only",
        "confidence_percent": 95,
        "fabrication_approval": False,
        "physical_measurements": 0,
        "all_three_pass_content_scale": 10**8,
        "unit": "independent_draw_from_fixed_population",
        "families": families,
    }


def read_inputs():
    files = {}
    for key, h in PINS.items():
        p = HERE / key
        b = p.read_bytes()
        need(not p.is_symlink() and digest(b) == h, "changed " + key)
        files[key] = b
    data = {}
    for r in csv.DictReader(
        io.StringIO(files["../estimates/probes.csv"].decode("ascii"))
    ):
        arm_rows = data.setdefault(r["case"], {})
        need(r["corner"] not in arm_rows, "duplicate case")
        arm_rows[r["corner"]] = [
            tuple(int(r[f"{name}_{method}_fs"]) for method in METHODS) for name in ARMS
        ]
    need(
        len(data) == 819
        and "static" in data
        and all(set(t) == set(VIEWS) for t in data.values()),
        "incomplete source",
    )
    return data


def contexts(data):
    probes = sorted(set(data) - {"static"})
    for selection, n in ((["static"], "static"), (probes, "pooled")):
        for v in (*VIEWS, "all"):
            views = VIEWS if v == "all" else (v,)
            yield (
                n + "/" + v,
                tuple(
                    row for k in selection for view in views for row in data[k][view]
                ),
            )
    for k in probes:
        yield k, tuple(row for v in VIEWS for row in data[k][v])


@lru_cache(maxsize=4096)
def vertices(menu):
    return tuple(tuple(x - min(choice) for x in choice) for choice in product(*menu))


@lru_cache(maxsize=4096)
def extrema(menu):
    return tuple(
        (min(values), max(values)) for values in zip(*vertices(menu), strict=True)
    )


@lru_cache(maxsize=16384)
def advantage(menu, left, right, other):
    """Enumerate all sixteen choices of interval endpoints at this pivot."""
    return max(v[left] - max(other, v[right]) for v in vertices(menu))


def validate_menu(sequence):
    need(
        len(sequence) > 0
        and len(sequence) % 2 == 0
        and all(
            len(row) == 4
            and all(type(x) is int and type(y) is int and 0 < x <= y for x, y in row)
            for row in sequence
        ),
        "positive boxes required",
    )


@lru_cache(maxsize=1024)
def enumerate_table(sequence):
    validate_menu(sequence)
    intervals = [extrema(menu) for menu in sequence]
    limits = []
    for a, b in PICKS:
        bounds = [row[(a, b)[i % 2]] for i, row in enumerate(intervals)]
        limits.append([max(u for u, _ in bounds), max(v for _, v in bounds)])
    # Remove the tested pivot from the rival's lower envelope. Prefix and
    # suffix maxima avoid reusing its own choice on the same physical table.
    columns = []
    for op in PICKS:
        losses = [r[op[i % 2]][0] for i, r in enumerate(intervals)]
        left = [0]
        right = [0]
        for x, y in zip(losses, reversed(losses), strict=True):
            left.append(max(left[-1], x))
            right.append(max(right[-1], y))
        per = [[None] * 4 for _ in range(2)]
        for i, menu in enumerate(sequence):
            arm = i % 2
            other = max(left[i], right[len(sequence) - 1 - i])
            for m in range(4):
                d = advantage(menu, m, op[arm], other)
                opt = per[arm][m]
                if opt is None or opt[0] < d:
                    per[arm][m] = [d, i]
        column = []
        for a, b in PICKS:
            column.append(min(per[0][a], per[1][b], key=lambda v: (-v[0], v[1])))
        columns.append(column)
    return limits, [[columns[j][i] for j in ALL] for i in ALL]


def table(sequence, record):
    limits, upper = enumerate_table(sequence)
    out = {}
    for name, valid in (("common", SINGLE), ("by_assignment", ALL)):
        outranked = {j for i, j in product(valid, repeat=2) if upper[i][j][0] < 0}
        beats = Counter(i for i, j in product(valid, repeat=2) if upper[i][j][0] < 0)
        out[name] = {
            "min_upper": [
                i for i in valid if all(limits[i][1] <= limits[j][1] for j in valid)
            ],
            "undominated": sorted(set(valid) - outranked),
            "strict_winner": [i for i in valid if beats[i] == len(valid) - 1],
        }
    # Compare compact encodings, rejecting booleans in place of zero or one.
    expected = {
        "bounds_fs": limits,
        "max_delta_fs_and_pivot": upper,
        "recommendations": out,
    }
    if record != expected:
        raise ValueError("bounds, policy set or witness index changed")
    amounts = []
    for i, j in combinations(ALL, 2):
        for a, b in ((i, j), (j, i)):
            amounts.append((limits[a][1] - limits[b][0], upper[a][b][0]))
    stats = {
        "ordered_pairs": len(amounts),
        "tightened": sum(y < x for x, y in amounts),
        "strict_joint": sum(y < 0 for _, y in amounts),
        "strict_separate": sum(x < 0 for x, _ in amounts),
        "additional_strict": sum(y < 0 <= x for x, y in amounts),
        "additional_weak_only": sum(y == 0 < x for x, y in amounts),
    }
    need(all(y <= x for x, y in amounts), "upper enclosure")
    return {
        "bounds_fs": limits,
        **out,
        "directed": stats,
        "largest_tightening_fs": max(x - y for x, y in amounts),
    }, expected


def scenarios(data, r, proof):
    totals = Counter()
    gains = {}
    references = {}
    first = []
    expected = {}
    for key, rows in contexts(data):
        sequence = tuple(tuple((x - r, x + r) for x in row) for row in rows)
        brief, expected[key] = table(sequence, proof.get(key))
        if key.startswith(("pooled/", "static/")):
            references[key] = brief
            continue
        totals.update(brief["directed"])
        gains[key] = brief["largest_tightening_fs"]
        totals["tables_with_tightening"] += int(gains[key] > 0)
        totals["tables_with_new_strict"] += int(
            brief["directed"]["additional_strict"] > 0
        )
        totals["tables_with_new_weak"] += int(
            brief["directed"]["additional_weak_only"] > 0
        )
        if brief["directed"]["additional_strict"]:
            first.append(key)
        for variant in ("by_assignment", "common"):
            totals[variant + "_unique_min_upper"] += int(
                len(brief[variant]["min_upper"]) == 1
            )
            totals[variant + "_unique_uniform_winner"] += int(
                len(brief[variant]["strict_winner"]) == 1
            )
    totals["tables"] = len(gains)
    key = max(gains, key=lambda k: gains[k])
    need(set(proof) == set(expected), "different family of tables")
    return {
        "sets": references,
        "probe_comparisons": dict(totals),
        "first_added_strict": min(first) if first else None,
        "largest_tightening_fs_and_case": [gains[key], key],
    }, expected


def evaluate_policy(values):
    # Compute each objective by literal enumeration, not interval subtraction.
    initial, stress, slow = [], [], []
    for rule in PICKS:

        def value(arm, row, r, rule=rule):
            boxes = tuple((x - r, x + r) for x in row)
            return max(vals[rule[arm]] for vals in vertices(boxes))

        for use, range_fs, result in (
            (("ff", "tt"), 0, initial),
            (("ff", "tt"), 25000, stress),
            (("ss",), 0, slow),
        ):
            result.append(
                max(
                    value(arm, row, range_fs)
                    for v in use
                    for arm, row in enumerate(values[v])
                )
            )
    answer = {}
    for variant, choices in (("", ALL), ("_common", SINGLE)):
        answer["nominal" + variant] = min((initial[i], i) for i in choices)[-1]
        answer["upper" + variant] = min((stress[i], initial[i], i) for i in choices)[-1]
    answer.update(direct=0, binary=10, skew=15, static=6)
    return {
        **{k + "_policy": i for k, i in answer.items()},
        **{k + "_fs": slow[i] for k, i in answer.items()},
    }


def summarize(entries):
    report = {}
    for name in entries[0]:
        if not name.endswith("_policy"):
            continue
        k = name.removesuffix("_policy")
        losses = [r[k + "_fs"] for r in entries]
        signs = Counter(
            (r[k + "_fs"] > r["nominal_fs"]) - (r[k + "_fs"] < r["nominal_fs"])
            for r in entries
        )
        report[k] = {
            "worst_fs": max(losses),
            "mean_fs": str(Fraction(sum(losses), len(entries))),
            "changed_choice": sum(r[name] != r["nominal_policy"] for r in entries),
            "against_nominal": [signs[x] for x in (-1, 0, 1)],
        }
    return report


def transfer(data, csv_body):
    expected = sorted(set(data) - {"static"})
    checked = []
    unique = set()
    distinct = []
    for row, tag in zip(
        csv.DictReader(io.StringIO(csv_body.decode("ascii"))), expected, strict=True
    ):
        need(row.pop("key") == tag, "choice order")
        result = evaluate_policy(data[tag])
        need(row == {k: str(v) for k, v in result.items()}, "choice or regret " + tag)
        checked.append(result)
        key = tuple(v for corner in VIEWS for v in data[tag][corner])
        if key not in unique:
            unique.add(key)
            distinct.append(result)
    return {
        "selection_corners": ["ff", "tt"],
        "score_corner": "ss",
        "probes": len(checked),
        "unique_tables": len(distinct),
        "per_probe": summarize(checked),
        "per_distinct_table": summarize(distinct),
    }


def check_bundle(meta, csv_body, blob):
    data = read_inputs()
    decoder = zlib.decompressobj()
    content = decoder.decompress(blob, LIMIT)
    need(
        decoder.eof and not decoder.unused_data and len(content) < LIMIT,
        "certificate boundaries",
    )
    proof = json.loads(content)
    packets = {}
    recovered = {}
    for rad in ("0", "25000"):
        packets[rad], recovered[rad] = scenarios(data, int(rad), proof[rad])
    need(
        content
        == (
            json.dumps(recovered, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode(),
        "certificate encoding or contents",
    )
    doc = {
        "schema": "sv-four-choice-1",
        "plan": "9eb3d8674da17b8e1296c45a702a3f3edff393e5",
        "plan_sha256": PINS["plan.md"],
        "probes_sha256": PINS["../estimates/probes.csv"],
        "evidence": "retrospective_conditional_asic_models",
        "observed_devices": 0,
        "fabrication_approval": False,
        "decision": "HOLD",
        "policies": [METHODS[a] + "/" + METHODS[b] for a, b in PICKS],
        "results_by_radius_fs": packets,
        "transfer": transfer(data, csv_body),
        "choices_sha256": digest(csv_body),
        "certificates_plain_sha256": digest(content),
    }
    need(meta == pretty(doc), "results or scope")
    return len(packets) * len(recovered["0"]) * 256


def run():
    need((HERE / "enrollment.json").read_bytes() == pretty(enrollment()), "enrollment")
    total = check_bundle(
        *[
            (HERE / k).read_bytes()
            for k in ("results.json", "choices.csv", "certificates.json.z")
        ]
    )
    print(
        total,
        "ordered bounds and witness indices. Selection, scores and 24 enrollment limits verified. HOLD.",
    )


if __name__ == "__main__":
    run()
