"""Derive the article tables independently from both published endpoint sets."""

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "manufacturing/toggles/mixture/"
PIN = "a1e8311d05a0552b3339334036bd9cf1e0534d71"
NAME = "workload-boundaries"
MODES = ("mixed", "swapped")
R = (0, 1000, 10000)
D = (0, 25, 50, 75, 100)
INPUTS = [
    BASE + name
    for name in (
        "plan.md",
        "refinement.md",
        "thresholds.csv",
        *(
            m + suffix
            for m in MODES
            for suffix in (
                ".json",
                "-edges.json.gz",
                "-moments.json",
                "-ports.bin.gz",
                "-turnover.json",
                "-faces.json.gz",
            )
        ),
        "component.py",
        "turnover.py",
        "reader.py",
        "inspect_faces.py",
        "network.py",
    )
]
INPUTS.extend(
    "manufacturing/toggles/" + name
    for name in (
        "shift/plan.md",
        "shift/mixed/report.json",
        "shift/swapped/report.json",
        "records/gate-replay.json",
    )
)
REFS = {
    "yu": "10.1109/TCAD.2005.853690",
    "kim": "10.1109/TVLSI.2009.2020392",
    "kron": "10.1109/TCSI.2012.2215780",
    "bareiss": "10.1090/S0025-5718-1968-0226829-0",
    "ihp": "github.com/IHP-GmbH/IHP-Open-PDK",
}
ANCHORS = [
    "Abstract",
    "Launch model",
    "Uniform screen",
    "Common displacement",
    "Boundary tests",
    "References",
]


def check(test):
    if not test:
        raise ValueError("inconsistent experimental summary")


def down(num, den):
    check(num > 0 and den > 0)
    whole, frac = divmod(1_000_000 * num // den, 1_000_000)
    return f"{whole}.{frac:06d}"


def comma(n):
    return f"{n:,}"


def texrow(seq):
    return " & ".join(map(str, seq)) + r" \\"


def generate():
    src = ROOT / BASE
    lines = []

    def define(key, val):
        lines.append(r"\newcommand{" + "\\" + key + "}{" + str(val) + "}")

    records = list(
        csv.DictReader(
            (src / "thresholds.csv").read_text(encoding="ascii").splitlines()
        )
    )
    graph = []
    fixes = []
    matrix = []
    by_key = {}
    total = distinct = base_cases = rounds = probes = 0
    for m in MODES:
        label = m.title()
        document = (src / (m + ".json")).read_bytes()
        old = json.loads(document)
        item = json.loads((src / (m + "-turnover.json")).read_bytes())
        parts = json.loads((src / (m + "-moments.json")).read_bytes())
        check(
            item["original"] == parts["parent"] == hashlib.sha256(document).hexdigest()
        )
        check(item["physical"] is old["physical"] is parts["physical"] is False)
        check(parts["nlaunch"] == 65536 and item["mode"] == parts["assignment"] == m)
        check(
            old["tests"]
            == {"strict_at_20_percent": True, "nominal_reversal_by_262144": True}
        )
        panels = parts["components"]
        graph.append(
            texrow(
                [
                    label,
                    comma(parts["ports"]),
                    len(panels),
                    len({k for b in panels for k in b["pins"]}),
                    comma(sum(len(p["branches"]) for p in panels)),
                    comma(item["comparison_rows"]),
                ]
            )
        )
        changes = {
            (v["common_ppm"], v["differential_ppm"]): v for v in item["correction"]
        }
        check(len(changes) == len(item["correction"]))
        if fixes:
            fixes.append(r"\midrule")
        seen = set()
        for row in old["conditions"]:
            r, d = row["common_ppm"], row["differential_ppm"]
            checked = row["strict_through"]
            adverse = row["reversed_at"]
            gap = row["open_integers"]
            check(gap == adverse - (0 if checked is None else checked + 1))
            check((r, d) not in seen)
            seen.add((r, d))
            if gap:
                total += gap
                distinct += 1
                x = changes.pop((r, d))
                a = x["strict_through"]
                b = x["first_reverse"]
                check(row["retained"] == [x["retained_word"]] == [row["repeated_word"]])
                check(checked <= a["repeats"] == b["repeats"] - 1 < adverse)
                k = b["repeats"]
                num, den = -b["upper"], b["scale"]
                probes += a["states"] + b["states"]
                rounds += a["minimized"] + b["minimized"]
                fixes.append(
                    texrow(
                        [
                            m[0].upper(),
                            comma(r),
                            d,
                            gap,
                            comma(k - 1),
                            down(a["lower"], a["scale"]),
                            comma(k),
                            down(num, den),
                        ]
                    )
                )
            else:
                k = adverse
                num, den = -row["reversed_upper"], row["precision"] * old["score_scale"]
                check(k == 0 or (k == checked + 1 and row["strict_lower"] > 0))
            if k == 0:
                base_cases += 1
            by_key[m, r, d] = (k, row["repeated_word"], num, den, gap)
            if (r, d) == (10000, 25):
                define(label + "Last", comma(k - 1))
                define(label + "First", comma(k))
                define(label + "Word", comma(row["repeated_word"]))
                define(label + "Margin", down(num, den))
                define(label + "Gap", gap)
        check(not changes and seen == {(r, d) for r in R for d in D})
        for r in R:
            matrix.append(
                texrow([label, comma(r), *(comma(by_key[m, r, d][0]) for d in D)])
            )
        if m == MODES[0]:
            matrix.append(r"\midrule")
    check(len(records) == len(by_key) == 30)
    for cell in records:
        m, r, d = cell["assignment"], int(cell["common_ppm"]), int(cell["separate_ppm"])
        k, w, c, f, gap = by_key.pop((m, r, d))
        check(cell["physical"] == "False" and int(cell["first_possible"]) == k)
        check(cell["stable_through"] == (str(k - 1) if k else ""))
        check(cell["word"] == (str(w) if k else ""))
        check(
            int(cell["cost_lower_numerator"]) * f
            == int(cell["cost_lower_denominator"]) * c
        )
        check(
            int(cell["extra_share_numerator"]) == k
            and int(cell["extra_share_denominator"]) == k + 65536
        )
        check(int(cell["resolved_integers"]) == gap)
    for key, val in [
        ("ThresholdRows", matrix),
        ("EndpointRows", fixes),
        ("GraphRows", graph),
    ]:
        define(key, "\n" + "\n".join(val))
    for key, val in (
        ("Immediate", base_cases),
        ("Unsettled", distinct),
        ("OldExact", 30 - distinct - base_cases),
        ("GapCount", total),
        ("FixedCount", rounds),
        ("ReferenceCount", probes),
    ):
        define(key, comma(val))
    return ("\n".join(lines) + "\n").encode("ascii")


if __name__ == "__main__":
    print(generate().decode("ascii"))
