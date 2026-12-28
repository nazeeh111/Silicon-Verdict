"""Typeset committed estimates. All population arithmetic precedes rounding."""

import json
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "clock-coverage"
PIN = "063b7a4de85fb3488909ab1c405388f777b18cce"
EXP = "bench/carrytile/common_pulse/"
RAW = "asic/carrytile/bypass/records/"
INPUTS = [
    "bench/carrytile/selector.py",
    "bench/carrytile/selector.md",
    "asic/carrytile/bypass/pins.json",
    *(RAW + f for f in ("timing/endpoints.csv.z", "directions/slots.csv.z",
                        "population/classes.csv", "directions/classes.csv", "schedules.json")),
    *(EXP + f for f in ("plan.md", "study.py", "check.py", "grid.py", "bounds.py",
                        "exercise.py", "replay.py", "synthetic.json", "periods.json")),
    *(EXP + "transfer/" + f for f in (
        "plan.md", "study.py", "verify.py", "optimize.py", "oracle.cpp", "results.json",
        "balance-plan.md", "balance.py", "balance.json", "protect.py", "test_balance.py",
        "coverage-plan.md", "coverage.py", "coverage.json", "test_coverage.py",
    )),
]
REFS = {
    "trace": "https://github.com/nazeeh111/Trace-RTL-1B/blob/4b6f5437986e57ada72abc386c2e08776866a7ef/MODEL.md",
    "sta": "https://opensta.readthedocs.io/en/latest/Commands/",
    "prefix": "https://arxiv.org/abs/2205.07000",
    "pilato": "https://arxiv.org/abs/2612.09567",
    "effi": "https://arxiv.org/abs/1705.04992",
    "dam": "https://doi.org/10.1016/j.ipl.2016.11.001",
    "brank": "https://arxiv.org/abs/2611.34089v2",
}
ANCHORS = (
    "A change of question",
    "What a clock pulse can show",
    "Which comparisons survive",
    "The full input space",
    "A mean can hide",
    "Clock tolerance",
    "Limits and replication",
)
N = 2**65


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(file):
    return json.loads((ROOT / EXP / file).read_bytes())


def percent(ratio, digits=4):
    return str((Decimal(100 * ratio.numerator) / ratio.denominator).quantize(
        Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))


def mean(record):
    weights = list(map(int, record["by_configuration"]))
    check(len(weights) == 6 and min(weights) == int(record["minimum"])
          and sum(weights) == int(record["mass"]), "invalid coverage")
    return Fraction(sum(weights), 6 * N)


def row(*items):
    return " & ".join(map(str, items)) + r" \\"


def generate():
    src = read("periods.json")
    artificial = read("synthetic.json")
    query, floors, limit = [read("transfer/" + name + ".json")
                            for name in ("results", "balance", "coverage")]
    for document in (src, query, floors, limit):
        check(document.get("device_tested") is False and document.get("approved") is False,
              "unexpected physical status")
        check(document.get("decision", document.get("status")) == "HOLD", "decision")
    check(int(query["per_configuration"]) == int(limit["inputs"]) == N
          and query["order"] == floors["order"] == limit["order"], "different domains")
    out = {}

    def emit(key, value):
        check(key.isalpha() and key not in out, "duplicate macro")
        out[key] = str(value)

    assignments = list(artificial.values())
    check(len(assignments) == 2 and all(set(v) == {"3", "4"} for v in assignments),
          "pulse controls")
    deliver = [v["3"]["cases"]["10000"]["perturbation_fs"] for v in assignments]
    check({r["0"]["shared"]["order"] for r in deliver} == {-1, 1}
          and all(r["0"]["separate"]["order"] is None and r["1"]["shared"]["order"] is None
                  for r in deliver), "failed common-period contrast")
    emit("TraceCount", sum(v["events"] for a in assignments for v in a.values()))
    example = artificial["carrytile-matched"]["3"]["cases"]["10000"]
    check(example["predicted_order"] == 0 and example["sample_count"] == 6, "planted target")
    bounds = []

    def fs(value):
        return "$" + f"{value:,}".replace(",", r"\,") + "$"

    for label, kind, error in (("Separate", "separate", "0"), ("Shared", "shared", "0"),
                               ("Shared", "shared", "1")):
        d = example["perturbation_fs"][error][kind]
        lo, hi = map(int, d["open_direct_minus_neural_fs"])
        bounds.append(row(label, error, fs(lo), fs(hi),
                          "Inferred earlier" if hi == 0 else "Unresolved"))
    emit("PulseIntervals", "\n".join(bounds))
    trials = src["rows"]
    reference = {i for i, r in enumerate(trials) if r["arm"] == "reference"}
    check(len(trials) == 396 and len(reference) == 384, "panel")
    emit("PanelSize", len(trials))
    ref = query["changes"]["reference"]
    check([ref[k] for k in ("old_ranked", "new_ranked", "gain", "loss", "sign_changed",
                             "new_hidden", "added_nominations", "renominated")]
          == [32, 171, 168, 29, 0, 213, 288, 94], "reference changes")
    old = src["scenarios"][7]
    check(old["model_ps"] == old["clock_ps"] == 25, "clock assumptions")
    transfers = []
    for key, demand in (("same_cases", 1), ("shared", 1), ("closed", 2)):
        record = query["prior_schedules"][key]
        a, b = (set(record[k + "_indices"]) for k in ("old", "new"))
        lost, got = a - b, b - a
        check((a & b) == set(record["same_sign"]) == set(record["retained"])
              and not ((a & b) & reference) and (got | lost) <= reference, "survival")
        n = len(old[key]["levels_ps"])
        grid = record["new_grid"]
        transfers.append(row(n, demand, len(a), len(b), len(a & b), len(lost), len(got),
                             len(record["mask_mismatch"])))
        need = {"same_cases": (21, 174), "shared": (23, 178), "closed": (43, 174)}
        check((len(grid["levels_ps"]), len(grid["admitted"])) == need[key], "panel optima")
        if key == "closed":
            for label, ids in (("Earlier", a), ("Expanded", b), ("Survive", a & b),
                               ("Missing", lost), ("Added", got)):
                emit(label, len(ids))
                if label in ("Missing", "Added"):
                    emit(label + "Words", len({tuple(trials[i]["inputs"]) for i in ids}))
    emit("TransferRows", "\n".join(transfers))

    def point(g, k):
        entry, = [x for x in query["frontier"]
                  if (x["clock_ps"], x["demand"], x["budget"]) == (g, k, 4)]
        return entry

    active = [point(25, k) for k in (1, 2)]
    values = []
    for label, column, carry in (
        ("Earlier", "one", False), ("Transferred", "one", True), ("Expanded", "both", False),
    ):
        counts = []
        for entry in active:
            for mode in ("uniform", "free"):
                rec = entry[column][mode]
                counts.append(percent(mean(rec["transfer"] if carry else rec)))
        values.append(row(label, *counts))
    emit("ObjectiveRows", "\n".join(values))
    for suffix, entry in zip(("One", "Two"), active, strict=True):
        free = entry["both"]["free"]
        saved = entry["one"]["free"]["transfer"]
        emit("Delta" + suffix, percent(mean(free) - mean(saved)))
        if suffix == "One":
            emit("OptOne", percent(mean(free)))
        emit("Ceiling" + suffix, percent(Fraction(
            sum(map(int, entry["both"]["limits"]["feasible"])), 6 * N)))
    check(all(mean(point(650, k)["both"]["free"]) == 0 for k in (1, 2)), "650 ps")
    check(mean(point(100, 2)["both"]["free"]) == mean(point(100, 2)["both"]["uniform"]),
          "uniform tie")

    objective = []
    for k, n in ((1, 3), (1, 4), (2, 4), (2, 6)):
        block = floors["rules"][str(k)]["budgets"][str(n)]
        avg, fair = block["mean"], block["balanced"]
        cost = mean(avg) - mean(fair)
        check(cost == (Fraction(1, 192) if k == 1 else 0), "floor cost")
        objective.append(row(k, n, percent(mean(avg)), percent(mean(fair)),
                             percent(Fraction(int(fair["minimum"]), N)), percent(cost)))
        if (k, n) == (1, 4):
            check(Fraction(int(fair["minimum"]), N) == Fraction(33, 256), "floor")
            emit("MinCost", percent(cost))
            emit("ProtectedFloor", percent(Fraction(int(fair["minimum"]), N), 2))
            labels = ["Original, typical", "Original, fast", "Original, slow",
                      "Exchanged, typical", "Exchanged, fast", "Exchanged, slow"]
            lines = []
            for name, a, b in zip(labels, avg["by_configuration"],
                                  fair["by_configuration"], strict=True):
                left, right = Fraction(int(a), N), Fraction(int(b), N)
                lines.append(row(name, r"\barpair{" + percent(left, 3) + "}{"
                                 + percent(right, 3) + "}", percent(left, 2), percent(right, 2)))
            emit("ConfigurationBars", "\n".join(lines))
    emit("FloorRows", "\n".join(objective))

    lines = []
    for first, second in zip(limit["thresholds"][::2], limit["thresholds"][1::2], strict=True):
        k, n = first["hits"], first["budget"]
        check((k, n) == (second["hits"], second["budget"]) and not second["censored"]
              and int(second["minimum_count"]) == N // 8, "target")
        at, after = second["bounds"]
        bound = Fraction(int(after["best_minimum"]), N)
        check(at["clock_ps"] == second["last_ps"] == after["clock_ps"] - 1
              and int(at["best_minimum"]) == N // 8 and bound < Fraction(1, 8), "threshold")
        lines.append(row(k, n, first["last_ps"], at["clock_ps"], f'${bound}$ at {after["clock_ps"]} ps'))
    emit("ToleranceRows", "\n".join(lines))
    return "".join("\\newcommand{\\" + k + "}{%\n" + value + "}\n"
                   for k, value in out.items()).encode("ascii")
