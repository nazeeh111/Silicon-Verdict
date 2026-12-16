"""Independent decimal census of the SKY130A sweep. No evaluator imports."""

import csv
import hashlib
import itertools
import json
import re
from collections import defaultdict
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = "47a94e76e433ef7b40befcb8fa117caf9b858cf9b9b0fe25a25057cb581fa1f5"
REPORT = "d736cc93b5eab7beb95f6840fca7b0b02c88b1a8003c506f1f1e0d4aca10a83a"
LOCK = "df913734beab13b0b04009685763e5a9b9adc79bd998efe1f8fb57e86bfb6067"
SPLIT = "f228498a82c119e21bf7a5d1c11c663152be8cda84e08ecd75b17e1a4df8c95a"
OUT = ROOT / "crosscheck.json"
DIGEST = "c95b660ff488f888814f44c39d8621293aade910167d3612c9e8653ac4dd871b"
TYPES = ("spm", "picorv32", "ai_accel")
TAGS = re.compile(
    r"(spm|picorv32|ai_accel)_c(040|045|050|055|060|070|080|100)_u(35|40|45|50|55)_d([456])_s([0123])"
)
SUBSETS = ("0", "1", "2", "3", "01", "02", "03", "12", "13", "23", "0123")


def insist(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source(path, key):
    raw = path.read_bytes()
    insist(sha(raw) == key, "different source " + path.name)
    return raw


def ratio(s):
    a, _, b = s.partition("/")
    return D(a) / D(b or 1)


def same(s, t):
    if s is None or t is None:
        insist(s is t, "unavailable comparison")
    else:
        insist(abs(ratio(s) - t) < D("1e-65"), "different computed value")


def mean(x):
    v = list(x)
    return sum(v, D(0)) / len(v) if v else None


def number(s):
    if s == "N/A":
        return None
    insist(re.fullmatch(r"-?\d+(?:\.\d+)?(?:e-\d+)?", s), "unexpected report token")
    value = D(s)
    return value if value != -1 else None


def times(row, strict):
    x = number(row[13])
    a, b = number(row[8]), number(row[10])
    if (
        row[-1] != "PASS"
        or x is None
        or x <= 0
        or a is None
        or b is None
        or (strict and min(a, b) < 0)
    ):
        return None
    return x


def assigned(rows):
    """Derive roles directly from the public tag strings and occurrences."""
    sheets = defaultdict(lambda: defaultdict(list))
    clocks = defaultdict(set)
    for idx, row in enumerate(rows, 1):
        case = TAGS.fullmatch(row[1])
        insist(case and len(row) == 18 and row[-1] in ("PASS", "FAIL"), "wrong census")
        name, t, u, d, j = case.groups()
        key = row[1][:-3]
        insist(
            [row[0], D(row[2]) * 10, row[4], D(row[5]) * 10, row[6]]
            == [name, int(t), u, int(d), j],
            "tag conflicts with inputs",
        )
        for token in row[7:17]:
            number(token)
        sheets[key][int(j)].append(idx)
        if name == "spm":
            clocks[t].add(key)
    train = set()
    for cohort in clocks.values():
        insist(len(cohort) == 15, "incomplete period")
        train.update(
            sorted(cohort, key=lambda id_: sha(f"SV:skygrid:v1/{id_}_s0".encode()))[:10]
        )
    result = {}
    for design, clock, u, d in itertools.product(
        TYPES, (40, 45, 50, 55, 60, 70, 80, 100), range(35, 56, 5), range(4, 7)
    ):
        k = f"{design}_c{clock:03d}_u{u}_d{d}"
        pos = [sheets[k][n] for n in range(4)]
        count = tuple(map(len, pos))
        if design == "spm":
            insist(count == (1, 1, 1, 1), "training multiplicity")
            role = "development" if k in train else "within"
        elif design == "picorv32":
            role = {(2,) * 4: "duplicates", (1,) * 4: "transfer"}[count]
        else:
            role = {
                (0,) * 4: "absent",
                (1, 0, 0, 0): "partial",
                (1,) * 4: "accelerator",
            }[count]
        result[k] = {"role": role, "positions": pos, "coordinates": [clock, u, d]}
    insist(len(sheets) == 360 and len(train) == 80, "population")
    return result


def score(arrivals, candidates):
    # Maximize b/t instead of accumulating the two losses directly.
    available = {i: t for i, t in enumerate(arrivals) if t is not None}
    if not available:
        return D(1), None
    minimum = min(available.values())
    credit = max(
        (minimum / t for i, t in available.items() if str(i) in candidates),
        default=D(0),
    )
    return 1 - credit, (1 / credit - 1 if credit else None)


def gap(arrivals):
    return score(arrivals, "03")[0] - score(arrivals, "01")[0]


def rollup(report, blocks, strict):
    name = "closed" if strict else "usable"
    raw = report[name]
    matrix = {k: [times(row, strict) for row in rs] for k, rs in blocks.items()}
    insist(len(matrix) == raw["trials"], "denominator")
    for label in SUBSETS:
        details = raw["fixed"][label]
        losses, excess = zip(*(score(x, label) for x in matrix.values()), strict=True)
        insist(
            sum(t is not None for t in excess) == details["records"], "success count"
        )
        same(details["bounded_loss"], mean(losses))
        same(
            details["relative_excess_on_returned"],
            mean(t for t in excess if t is not None),
        )
    diffs = [gap(x) for x in matrix.values()]
    insist(
        sum(v < 0 for v in diffs) == raw["wins"]
        and sum(v > 0 for v in diffs) == raw["losses"]
        and diffs.count(0) == raw["ties"],
        "paired counts",
    )
    same(raw["mean_delta"], mean(diffs))
    for clock, entry in raw["leave_clock_out_tenths_ns"].items():
        same(
            entry,
            mean(gap(v) for k, v in matrix.items() if f"_c{int(clock):03d}_" not in k),
        )
    return matrix


def diagnose(table, summary):
    """After scoring, verify a continuous stability result only for the CPU contrast."""
    margins = []
    intervals = []
    availability = 0
    jointly = []
    for row in table.values():
        intact = [x for x in row if x is not None]
        if not intact:
            intervals.append((D(0), D(0)))
            continue
        winner = row[3]
        insist(
            winner is not None and winner > D("0.005"), "missing under either policy"
        )
        others = [x for x in row[:3] if x is not None]
        if others:
            margins.append(min(others) - winner)
        empirical = [x for x in row[:2] if x is not None]
        if not empirical:
            availability += 1
            intervals.append((D(-1), D(-1)))
            continue
        best = min(empirical)
        jointly.append(best / winner - 1)
        u = D(".005")
        intervals.append(((winner - u) / (best + u) - 1, (winner + u) / (best - u) - 1))
    insist(margins and min(margins) > D(".010"), "box could change winner")
    low, high = [mean(cases) for cases in zip(*intervals, strict=True)]
    for x, h in zip(summary["vertex_mean_bounds"], (low, high), strict=True):
        same(x, h)
    both = summary["both_returned"]
    insist(both["n"] == len(jointly), "wrong denominator on common records")
    same(both["relative_excess"]["01"], mean(jointly))
    same(both["relative_excess"]["03"], D(0))
    return {
        "scope": "post_hoc_CPU_continuous_box_at_fixed_availability",
        "minimum_margin_ns_over_other_usable_strategies": str(min(margins)),
        "both_return": len(jointly),
        "additional_returns": availability,
        "no_return": len(table) - availability - len(jointly),
        "availability_contribution_pp": f"{D(-100) * availability / len(table):.9f}",
        "timing_contribution_pp": f"{100 * (mean(map(gap, table.values())) + D(availability) / len(table)):.9f}",
        "box_bounds_pp": [f"{100 * x:.9f}" for x in (low, high)],
    }


def audit():
    raw = source(ROOT / "data/sweep_results.csv", RAW)
    table = source(ROOT / "study.json", REPORT)
    output = json.loads(table)
    decisions = json.loads(source(ROOT / "forecast.json", LOCK))
    source(ROOT / "blocks.csv", output["blocks_sha256"])
    header, *rows = csv.reader(raw.decode("ascii").splitlines(), strict=True)
    insist(
        header[13] == "critical_path_ns"
        and header[8] == "spef_wns"
        and header[10] == "spef_tns"
        and len(rows) == 1053,
        "metric columns",
    )
    groups = assigned(rows)
    insist(
        json.loads(source(ROOT / "roles.json", SPLIT))["blocks"] == groups,
        "population differs",
    )
    cohorts = defaultdict(dict)
    alternate = []
    changes = []
    for name, v in sorted(groups.items()):
        role = v["role"]
        if role != "development":
            spec = decisions["predictions"][name]
            _, u, d = v["coordinates"]
            insist(
                spec
                == {
                    "empirical": [0, 1],
                    "distinct": [0, 3],
                    "role": role,
                    "any": d * 10 > u,
                },
                "different decision",
            )
        if role in ("absent", "partial"):
            continue
        alternatives = [[rows[i - 1] for i in entries] for entries in v["positions"]]
        cohorts[role][name] = [options[0] for options in alternatives]
        if role == "duplicates":
            cohorts["second"][name] = [options[1] for options in alternatives]
            alternate.extend(itertools.product(*alternatives))
            for idx, pair in enumerate(alternatives):
                changes.append(
                    {
                        "tag": pair[0][1],
                        "positions": v["positions"][idx],
                        "changed": [
                            col
                            for col, a, b in zip(header, *pair, strict=True)
                            if a != b
                        ],
                    }
                )
    insist(
        len(alternate) == 288
        and sorted(changes, key=lambda a: a["tag"])
        == sorted(output["repeated_records"], key=lambda a: a["tag"]),
        "repeated record ledger",
    )
    dev = cohorts["development"]
    signatures = [
        [(r[i][12], times(r[i], False)) for r in dev.values()] for i in range(4)
    ]
    insist(
        signatures[0] == signatures[1] == signatures[2] != signatures[3],
        "different training partition",
    )
    for k in ("01", "03"):
        insist(
            all(
                score([times(r, False) for r in block], k)
                == score([times(r, False) for r in block], "0123")
                for block in dev.values()
            ),
            "training tie rule",
        )
    diagnosis = None
    for strict in (False, True):
        mode = "closed" if strict else "usable"
        for role, cases in cohorts.items():
            matrix = rollup(output["sets"][role], cases, strict)
            if role == "transfer":
                if not strict:
                    diagnosis = diagnose(matrix, output["sets"][role][mode])
                value = sum(map(gap, matrix.values())) / 120
                insist(
                    all(
                        gap([times(item, strict) for item in w]) == 0 for w in alternate
                    ),
                    "nonzero duplicate effect",
                )
                for limit in output["extensions"][mode]["cpu_all_120_mean_bounds"]:
                    same(limit, value)
    return {
        "evidence": "historical_model_audit",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "records": len(rows),
        "populations": len(groups),
        "recombined_duplicate_blocks": len(alternate),
        "outcomes": REPORT,
        "diagnostic": diagnosis,
    }


def verified():
    with localcontext() as context:
        context.prec = 85
        return audit()


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    options = cli.parse_args()
    record = verified()
    blob = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
    if options.write:
        with OUT.open("xb") as stream:
            stream.write(blob)
    insist(
        (options.write or sha(blob) == DIGEST) and OUT.read_bytes() == blob,
        "inconsistent stored check",
    )
    print(sha(blob), record["diagnostic"])
