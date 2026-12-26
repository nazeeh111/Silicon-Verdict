"""Build the two standalone LaTeX files from the archived study tables."""

import csv
import json
import zlib
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = "616a68ea5604b1b6bf905c89d5bd508f2e617a0c"
NAME = "timing-transfer"
BASE = "benchmark/sparse/"
A = BASE + "accumulate/"
F = BASE + "fir/"
COMMON = (
    "plan.md",
    "predictions.json",
    "fit.json",
    "records/timing.csv",
    "records/tasks.csv",
    "records/intervals.csv",
    "records/summary.json",
    "freeze.json",
)
INPUTS = (
    [folder + f for folder in (A, F) for f in COMMON]
    + [
        A + f
        for f in (
            "learn.py",
            "sensitivity.py",
            "records/envelopes.json.z",
            "sensitivity.md",
        )
    ]
    + [
        F + f
        for f in (
            "records/composition.json",
            "records/pair-review.json",
            "records/aliases.csv",
            "records/limits.json",
            "records/placed-replay.json",
            "maps.json",
            "placed.json",
            "domain.py",
            "audit.py",
            "certificate.py",
            "fanout.py",
            "diagnostics.py",
            "composition.py",
            "frame.py",
            "policy.py",
            "routes.py",
            "score.py",
            "radius.py",
            "routed-ports.md",
        )
    ]
    + [
        BASE + "fanout/records/timing.csv",
        BASE + "design.sdc",
        BASE + "route.tcl",
        BASE + "fanout/recipe.py",
    ]
)
REFS = {
    "fang": "2403.18453",
    "route": "2305.06917",
    "opt": "2601.01765",
    "scout": "2606.06530",
    "tictac": "2609.23363",
    "elicitation": "ijcai.org/proceedings/2003/46",
    "predict": "1710.08005",
    "schutte": "10.24963/ijcai.2024/538",
    "yamao": "proceedings.mlr.press/v337/yamao26a.html",
    "tv": "1301.4763",
    "yosys": "github.com/YosysHQ/yosys",
    "rcx": "openroad.readthedocs.io/en/latest/main/openroad/rcx",
    "sta": "github.com/The-OpenROAD-Project/OpenSTA",
    "ihp": "github.com/IHP-GmbH/IHP-Open-PDK",
    "sparse": "github.com/nazeeh111/Trace-RTL-1B/releases/tag/trace-sparse-v1",
}
ANCHORS = [
    "Timing Correction",
    "Selection before placement",
    "Two transfer tests",
    "Implementation and checks",
    "Decision losses",
    "Every changed choice",
    "Rank reversals",
    "Paired error bounds",
    "How much timing error",
    "Changing the family mix",
    "Interpretation and limits",
    "References",
]


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(name):
    need(name in INPUTS, "undocumented input " + name)
    raw = (ROOT / name).read_bytes()
    return zlib.decompress(raw) if name.endswith(".z") else raw


def doc(name):
    return json.loads(read(name))


def table(name):
    return list(csv.DictReader(read(name).decode().splitlines()))


def dec(x, k=3):
    v = Q(x)
    t = Decimal(v.numerator) / Decimal(v.denominator)
    return str(t.quantize(Decimal(1).scaleb(-k), rounding=ROUND_HALF_UP))


def ps(x):
    return dec(Q(int(x), 1000))


def tex(row):
    return " & ".join(map(str, row)) + r" \\"


def generate():
    results = []

    def macro(k, x):
        results.append("\\newcommand{\\" + k + "}{%\n" + str(x) + "}\n")

    def rows(k, t):
        macro(k, "\n".join(tex(x) for x in t))

    ds = doc(A + "records/summary.json")
    ff = doc(F + "records/summary.json")
    need(
        ds["complete_tasks"] == 24
        and ff["complete"]
        and not ff["qualification"]
        and not any(v["physical"] or v["approved"] for v in (ds, ff)),
        "cohort status",
    )
    short = ds["policies"]
    long = ff["overall"]["policies"]
    a = table(A + "records/tasks.csv")
    f = table(F + "records/tasks.csv")
    ts = table(F + "records/timing.csv")
    need(len(a) == 24 and len(f) == 64 and len(ts) == 640, "sample coverage")
    for prefix, sample, scores in [("Acc", a, short), ("Fir", f, long)]:
        for k, tag in (("mapped", "Mapped"), ("fitted", "Fit")):
            v = sum(int(x[k + "_fs"]) for x in sample)
            need(v == scores[k]["sum_fs"], "wrong sum")
            macro(prefix + tag, dec(Q(v, 1000 * len(sample))))
        gain = sum(int(x["mapped_minus_fitted_fs"]) for x in sample)
        macro(prefix + "Abs", dec(abs(Q(gain, 1000 * len(sample)))))
        need(gain == (179428 if prefix == "Acc" else -470246), "contrast")
    cv = doc(A + "fit.json")
    need(cv["selected"] == doc(F + "fit.json")["penalty"] == "1/256", "penalty")
    rates = ["1/4096", "1/256", "1/16", "1", "infinity"]
    rows(
        "ValidationRows",
        [
            [
                ("$" + key + "$" if key != "infinity" else r"$\infty$"),
                *map(ps, cv["sum_by_fold"][key]),
                ps(sum(cv["sum_by_fold"][key])),
            ]
            for key in rates
        ],
    )
    rule = [
        ("direct", "Direct"),
        ("unit", "Settling time"),
        ("area", "Area"),
        ("controls", "Mapped, six controls"),
        ("plus_sparse", r"Controls $+$ Sparse"),
        ("mapped", "Mapped, full menu"),
        ("fitted", "Frozen fit"),
    ]
    rows(
        "PolicyRows",
        [
            [
                name,
                *[
                    v
                    for n, sc in [(24, short), (64, long)]
                    for v in (
                        dec(Q(sc[k]["sum_fs"], 1000 * n)),
                        ps(sc[k]["worst_fs"]),
                        sc[k]["minimax_choices"],
                        sc[k]["over_50ps"],
                    )
                ],
            ]
            for k, name in rule
        ],
    )
    example = [v for v in ts if v["task"] == "f2v0"]
    cols = ff["settings"]
    best = [min(int(x[c]) for x in example) for c in cols]
    matched = []
    for name in ["digits", "weave", "sparse"]:
        (x,) = [x for x in example if x["job"] == "f2v0-" + name]
        vals = [int(x[k]) for k in cols]
        need(
            max(v - b for v, b in zip(vals, best, strict=True)) == int(x["loss_fs"]),
            "example",
        )
        matched.append([name.title(), *map(ps, vals), ps(x["loss_fs"])])
    rows("ExampleRows", matched + [["Minimum", *map(ps, best), "--"]])
    changed = [x for x in a + f if x["changed"] == "1"]
    need(len(changed) == 15, "switch count")
    names = {"csa": "CSA", "contract": "Search"}

    def shortname(z):
        label = z.split("-")[-1]
        return names.get(label, label.title())

    lines = []
    for j, x in enumerate(changed):
        gain = int(x["mapped_minus_fitted_fs"])
        width = dec(Q(abs(gain), 2020), 2)
        bar = (r"\drawgain" if gain > 0 else r"\drawloss") + "{" + width + "}"
        if j == 4:
            lines.append(r"\midrule")
        lines.append(
            tex(
                [
                    r"\texttt{" + x["task"] + "}",
                    shortname(x["mapped"]),
                    shortname(x["fitted"]),
                    ps(x["mapped_fs"]),
                    ps(x["fitted_fs"]),
                    bar,
                    "$" + ps(gain) + "$",
                ]
            )
        )
    macro("SwitchRows", "\n".join(lines))
    ad = doc(F + "records/pair-review.json")
    need(ad["posthoc"] and not ad["physical"], "review")
    tags = [
        ("reference", "Reference"),
        ("stress", "Disagreement"),
        ("other", "Remaining"),
        ("all", "Census"),
    ]
    rows(
        "PairRows",
        [
            [
                title,
                *[
                    p
                    for s in (ds, ff)
                    for p in [
                        s["pairs"][tag][z]
                        for z in ("pairs", "reversal", "tie", "both_over_50ps")
                    ]
                ],
            ]
            for tag, title in tags
        ],
    )
    rows(
        "ScreenRows",
        [
            [
                label,
                ad["panels"][key]["sources"],
                *[
                    ad["panels"][key]["pairs"]["all"][field]
                    for field in ("pairs", "reversals", "ties", "wide")
                ],
            ]
            for key, label in zip(
                ("all", "clean", "map", "clean-map"),
                (
                    "All sources",
                    "No early warnings",
                    "One per map",
                    "Both restrictions",
                ),
                strict=True,
            )
        ],
    )
    cases = []
    for k in map(str, range(8)):
        item = ff["families"][k]
        u = item["policies"]
        v = ff["leave_one_out"][k]["contrast"]["total_fs"]
        label = next(
            x["coefficients"] for x in f if x["family"] == k and x["variant"] == "0"
        )
        cases.append(
            [
                r"$(" + ",".join(label.split()[:2]) + ")$",
                item["contrast"]["changed"],
                dec(Q(u["mapped"]["sum_fs"], 8000)),
                dec(Q(u["fitted"]["sum_fs"], 8000)),
                "$" + dec(Q(item["contrast"]["total_fs"], 8000)) + "$",
                "$" + dec(Q(v, 56000)) + "$",
            ]
        )
    rows("FamilyRows", cases)
    panels = []
    model = doc(F + "records/composition.json")
    for name in ("accumulate", "fir"):
        comp = model[name]
        for sense in ("free", "shared"):
            rows0 = comp["models"]["source-" + sense]
            for i in (0, 3):
                x = rows0[i]
                item = x["first"]
                d = dec(100 * Q(item["distance"]), 2) if item else "---"
                panels.append(
                    [
                        "Filters" if name == "fir" else "Accumulators",
                        "Independent" if sense == "free" else "Shared",
                        x["radius_ps"],
                        d,
                    ]
                )
    rows("TransferRows", panels)
    acc = doc(A + "records/envelopes.json.z")["first_mean_zero"]
    roots = []
    for mode, tag in (
        ("free", "Independent"),
        ("side", "Pin assignment"),
        ("corner", "Corner"),
        ("shared", "All settings"),
    ):
        radii = []
        for parent, field in ((acc, "accum"), (ff["roots"], "filter")):

            def pick(key, parent=parent, field=field, mode=mode):
                entry = parent[key + "-" + mode]
                return Q((entry if field == "accum" else entry["tie"])["radius_ps"])

            need(pick("source") == pick("mapped"), "different tie radii")
            radii.append(dec(pick("source"), 6))
        roots.append([tag, *radii])
    rows("TieRows", roots)
    windows = []
    for p in (A, F):
        tag = "Accumulators" if p == A else "Filters"
        intervals = [
            x
            for x in table(p + "records/intervals.csv")
            if x["unit"] == "source" and x["settings"] == "free"
        ]
        windows.append(
            (
                tag,
                {
                    r["radius_ps"]: [
                        Q(int(r[f"sum_{z}_quarter_fs"]), 4000 * int(r["tasks"]))
                        for z in ("low", "high")
                    ]
                    for r in intervals
                },
            )
        )
    rows(
        "IntervalRows",
        [
            [r, *["$" + dec(t) + "$" for _, panel in windows for t in panel[r]]]
            for r in ("0", "2", "5", "10", "25", "50")
        ],
    )
    # One break-even illustration. A bar crosses zero exactly when its
    # left endpoint is nonpositive and its right endpoint is nonnegative.
    plot = []
    for tag, tab in windows:
        for r in ("0", "5", "10", "25"):
            lo, hi = tab[r]
            need(-23 < lo <= hi < 23, "axis limits")
            plot.append(
                tex(
                    [
                        tag if r == "0" else "",
                        r,
                        r"\window{"
                        + dec((lo + 25) * 4)
                        + "}{"
                        + dec((hi - lo) * 4)
                        + "}{"
                        + (
                            "charcoal"
                            if lo <= 0 <= hi
                            else "pine"
                            if lo > 0
                            else "brick"
                        )
                        + "}",
                        "$" + dec(lo) + "$",
                        "$" + dec(hi) + "$",
                    ]
                )
            )
    macro("WindowRows", "\n".join(plot))
    return ("".join(results)).encode("ascii")
