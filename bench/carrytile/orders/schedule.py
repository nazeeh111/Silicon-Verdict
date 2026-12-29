"""Find same-input reversals which the registered period model can resolve."""

import argparse
import csv
import io
import json
from fractions import Fraction as Q
from itertools import product
from pathlib import Path

from asic.carrytile.bypass.design import write
from asic.carrytile.encoded.layout.report import FOLDER, restore
from manufacturing.records import digest, formatted, require

from . import solver

ROOT = Path(__file__).resolve().parent
PLAN = "f022cef4c7b6f3c68d0361aa090e5eb230adf448971bd220761354645c08eaef"
FILES = {
    "classes.csv": "1d2d84a912b85b944e81271374f744335a6c6a3de986259f7b32bd25284ce428",
    "slots.csv.z": "232dc416757afd5e05127a5788c819669db43fe2758ea77f05ad6c7dc29d9b62",
    "inverted.csv.z": "359886be932a1b368e28fed6ee061f1e79c61e951083156aa0c994c3c3fb2256",
    "controls.json": "6bc5634dfdce066baa120a5d965d2fe4b09d8f0a6af9530aa88f1db01bff2d25",
}
ORDER = ("carrytile", "carryfliptile")
WIDTHS = (0, 8, 32)
CORNERS = ("ff", "tt", "ss")
TOLERANCES = (0, 25_000, 95_750, 250_000)
TOTAL = 1 << 65
WORD = (1 << 32) - 1


def read():
    plan = (ROOT / "plan.md").read_bytes()
    require(digest(plan) == PLAN, "protocol")
    data = {}
    for key, h in FILES.items():
        raw = restore(FOLDER, key)
        require(digest(raw) == h and h in plan.decode(), "different input " + key)
        data[key] = raw

    def table(name):
        return csv.DictReader(io.StringIO(data[name].decode("ascii")))

    ctrl = json.loads(data["controls.json"])
    require(
        ctrl["physical"] is False and ctrl["raw_equivalence_checks"] == 4032,
        "selector control",
    )
    anchors = {}
    for r in table("classes.csv"):
        key = r["layout"], r["corner"], int(r["carry"]), int(r["k"])
        require(key not in anchors, "repeated class")
        anchors[key] = r
    scores = {}
    for use, name in enumerate(("slots.csv.z", "inverted.csv.z")):
        for r in table(name):
            key = (
                r["layout"],
                r["corner"],
                use,
                *(int(r[k]) for k in ("carry", "lane", "bit", "initial")),
            )
            require(key not in scores, "repeated period")
            scores[key] = int(r["period_fs"])
    require(len(anchors) == 1188 and len(scores) == 9216, "incomplete data")
    return scores, anchors, ctrl


def query(scores, layout, t, c, k, lane, u):
    return max(
        (scores[layout, t, u, c, lane, b, c ^ int(b < k)], b)
        for b in range(min(k, 31) + 1)
    )


def request(width, c, k, q, choices, policy):
    a = q ^ ((1 << k) - 1)
    before = (a + q + c) & WORD
    after = (a + q + 1 - c) & WORD
    arms = []
    visible = True
    for i, lanes in enumerate(choices):
        setting = 15
        loaded = []
        bits = []
        periods = []
        for l, endpoints in enumerate(lanes):
            initial = endpoints[0][1]
            flip = int(
                policy == "encode" and initial < width and ((before ^ q) >> initial) & 1
            )
            period, j = endpoints[flip]
            require(
                initial == j
                and ((before ^ after) >> j) & 1
                and ((before >> j) & 1) == (c ^ int(j < k)),
                "not a fixed active target",
            )
            if flip:
                setting &= ~(1 << (2 + l))
            if j < k:
                setting |= 1 << (4 + l)
            value = q ^ ((1 << width) - 1 if flip else 0)
            visible = visible and bool(((value ^ after) >> j) & 1)
            loaded.append(value)
            bits.append(j)
            periods.append(period)
        gap = periods[i] - periods[1 - i]
        arms.append(
            {
                "mode": f"{ORDER[i]}-f{width}",
                "setting": setting,
                "registers": loaded,
                "targets": bits,
                "periods_fs": periods,
                "gap_fs": gap,
            }
        )
    return {
        "a": a,
        "q": q,
        "c": c,
        "k": k,
        "before": before,
        "after": after,
        "visible": visible,
        "orders": arms,
    }


def count(width, t, policy, inputs):
    scores, anchors, ctrl = inputs
    tallies = dict.fromkeys(
        ("total", "visible", "reversals", "strict", "strict_visible"), 0
    )
    examples = []
    cases = []
    for c, k in product(range(2), range(33)):
        choices = []
        touched = set()
        for i, order in enumerate(ORDER):
            m = f"{order}-f{width}"
            row = anchors[m, t, c, k]
            lanes = []
            for lane in (0, 1):
                both = [query(scores, m, t, c, k, lane, u) for u in (0, 1)]
                period, bit = both[0]
                require(
                    bit == int(row[f"bit{lane}"])
                    and period == int(row["direct_fs" if i == lane else "neural_fs"]),
                    "different nominated endpoint",
                )
                lanes.append(both)
                touched.add(bit)
            choices.append(lanes)
        bits = sorted(touched)
        per_class = 1 << (64 - min(k + 1, 32))
        weight = per_class >> len(bits)
        require(weight * (1 << len(bits)) == per_class, "population partition")
        for state in range(1 << len(bits)):
            q = sum(((state >> j) & 1) << idx for j, idx in enumerate(bits))
            r = request(width, c, k, q, choices, policy)
            a, b = r["orders"]
            x, y = a["gap_fs"], b["gap_fs"]
            visible = r["visible"]
            tallies["total"] += weight
            tallies["visible"] += weight * int(visible)
            if x * y >= 0:
                continue
            tallies["reversals"] += weight
            if min(abs(x), abs(y)) <= 50_000:
                continue
            tallies["strict"] += weight
            if visible:
                tallies["strict_visible"] += weight
                cases.append(((a["periods_fs"], b["periods_fs"]), weight))
                examples.append(r)
    require(tallies["total"] == TOTAL, "uniform total")
    if policy == "encode":
        target = ctrl["joint"][f"{width}/{t}"]["uniform"]
        require(Q(tallies["visible"], TOTAL) == Q(target["one_step"]), "visibility")
    return tallies, cases, examples


def score(width, t, policy, inputs):
    tallies, cases, examples = count(width, t, policy, inputs)
    grid = {}
    witnesses = {}
    last = dict.fromkeys(("common", "separate", "eligible"), tallies["strict_visible"])
    for g in TOLERANCES:
        eligible, results = solver.solve(cases, g)
        trial = {"eligible": eligible}
        require(last["eligible"] >= eligible, "allowance monotonicity")
        last["eligible"] = eligible
        for rule, (volume, ticks, first) in results.items():
            require(
                last[rule] >= volume and bool(volume) == bool(ticks),
                "budget monotonicity",
            )
            last[rule] = volume
            trial[rule] = {"count": volume, "requests_ps": list(ticks)}
            if first is not None and g == 25_000:
                witnesses[rule] = {"requests_ps": list(ticks), "case": examples[first]}
        grid[str(g)] = trial
    return {"counts": tallies, "tolerances_fs": grid, "witnesses": witnesses}


def study():
    inputs = read()
    panels = {}
    for width, t, policy in product(WIDTHS, CORNERS, ("plain", "encode")):
        key = f"{width}/{t}/{policy}"
        result = score(width, t, policy, inputs)
        panels[key] = result
        if width == 0 and policy == "encode":
            require(result == panels[f"0/{t}/plain"], "invalid zero control")
        if policy == "encode":
            record = result["tolerances_fs"]["25000"]
            fractions = [
                result["counts"][name]
                for name in ("visible", "reversals", "strict", "strict_visible")
            ]
            fractions.extend(
                [
                    record["eligible"],
                    record["common"]["count"],
                    record["separate"]["count"],
                ]
            )
            print(key, *(round(x * 100 / TOTAL, 5) for x in fractions), flush=True)
    return {
        "schema": "sv-f-pair-schedule-1",
        "plan": PLAN,
        "source_sha256": FILES,
        "evidence": "model_on_extracted_static_timing",
        "prospective": False,
        "physical": False,
        "measurements": 0,
        "decision": "HOLD",
        "approved": False,
        "population": TOTAL,
        "panels": panels,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    data = formatted(study())
    if args.out:
        write(args.out, {"results.json": data})
    require(
        ((args.out or ROOT) / "results.json").read_bytes() == data, "schedule results"
    )
