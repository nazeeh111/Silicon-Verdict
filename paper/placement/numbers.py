"""Generate every comparative table in the article from the pinned replay."""

import json
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = "bench/filter/stress/"
NAME = "placement-margins"
PIN = "92721d7b1306a9df2db80c79864d302ae2e900f5"
INPUTS = [
    SRC + n
    for n in (
        "live-results.json",
        "live-paths.json",
        "first.json",
        "rest.json",
        "decisions.json",
        "paths.json",
        "queue.json",
        "plan.md",
        "live.md",
        "details.md",
        "read_queue.py",
        "check_scores.py",
        "check_decisions.py",
        "check_graph.py",
        "study.py",
        "sdf.py",
        "robust.py",
        "decision.py",
    )
]
REFS = {
    "param": "https://doi.org/10.1109/TCAD.2011.2175392",
    "stat": "https://doi.org/10.1145/996566.996663",
    "queries": "https://doi.org/10.1007/s00453-022-01035-6",
    "cap": "https://arxiv.org/abs/1401.3492",
    "fpga": "https://arxiv.org/abs/1903.10407",
    "timing": "https://github.com/YosysHQ/nextpnr/blob/22c5adf423ecb602dfc1250d10f740ccfff0786a/common/kernel/sdf.cc",
}
ANCHORS = [
    "When no circuit wins",
    "Path delays",
    "A certificate for stopping",
    "How much error",
    "A prospective test",
    "Two decisions",
    "Earlier placements",
    "Reproduction",
]
ORDER = ("Direct", "Fold", "Delta", "Butterfly")
SEEDS = ("17", "53", "97")


def get(name):
    return json.loads((ROOT / SRC / name).read_bytes())


def check(value):
    if not value:
        raise ValueError("printed analysis differs from frozen results")


def pct(x, d=3):
    return f"{float(100 * F(x)):.{d}f}"


def line(values):
    return " & ".join(map(str, values)) + r" \\"


def generate():
    result = get("live-results.json")
    groups = result["groups"]
    data = get("live-paths.json")
    old = get("decisions.json")
    first = get("first.json")
    last = get("rest.json")
    check(
        result["selection"] == "9573e85c7542fd2cb89b7335fce0c831fedd31d2"
        and first["jobs"] == 64
        and last["jobs"] == 56
        and result["measurements"] == 0
    )
    check(len(first["summaries"]) == 10 and len(last["summaries"]) == 10)
    macros = {}

    def table(name, records):
        macros[name] = "\n" + "\n".join(line(record) for record in records) + "\n"

    jobs = []
    scores = []
    baselines = []
    fallback = []
    for group, title in (("reserve", "Reserve"), ("phase", "Switchable")):
        cohort = groups[group]
        for case, row in cohort.items():
            choice = row["initial"]["choice"]
            nominal = row["controls"]["scalar"]["choice"]
            m = row["minimax"]
            costs = row["period_ps"]
            actual = row["controls"]["adaptive"]["jobs"]
            lower = row["proof_floor"]
            check(
                actual
                == lower
                == row["historical_minimum"]
                == row["initial"]["proof"]["jobs"]
            )
            check(min(costs.values()) == costs[nominal])
            check(row["complete"]["status"] == row["initial"]["status"])
            check(m == nominal)
            for name in ORDER:
                period = max(sum(data[group][case][name][s]["nominal"]) for s in SEEDS)
                check(period == costs[name])
            jobs.append(actual)
            margin = row["radii"][m]
            allow = pct(margin["radius"], 4) if margin else "--"
            excess = pct(row["complete"]["bounds"]["excess"], 4)
            if not choice:
                fallback.append((case, m, excess, allow))
            scores.append(
                [
                    case.replace("-", "--"),
                    *(f"{costs[n] / 1000:.3f}" for n in ORDER),
                    choice or r"\emph{None}",
                    actual,
                ]
            )
        cols = (
            "adaptive",
            "declared",
            "lut",
            "depth",
            "nominal",
            "enumerate",
            "scalar",
        )
        sums = [sum(v["controls"][k]["jobs"] for v in cohort.values()) for k in cols]
        baselines.append([title, *sums])
    check(sum(jobs) == 64 and len(fallback) == 2 and min(jobs) == 6 and max(jobs) == 8)
    table("ReserveRows", scores[:4])
    table("PhaseRows", scores[4:])
    table("PolicyRows", baselines)
    table("BoundRows", [[k.replace("-", "--"), m, e, r] for k, m, e, r in fallback])
    controls = groups["phase"]
    macros["DepthLoss"] = pct(
        max(F(v["controls"]["depth"]["first_excess"]) for v in controls.values())
    )
    macros["LutLoss"] = pct(
        max(F(v["controls"]["lut"]["first_excess"]) for v in groups["reserve"].values())
    )
    macros["Cells"] = f"{4 * 6 * 2**21:,}"
    panels = []
    for name, title, placements in (
        ("rtl", "Other logic", 27),
        ("smoothing", "Smoothing", 72),
        ("panel", "Earlier filters", 216),
    ):
        items = old[name]
        counted = []
        for band in ("main", "wide"):
            qty = sum(r[band]["job_path_changes"] for r in items.values())
            stable = sum(
                r[band]["shared"]["exact"]["minimum"] is not None
                for r in items.values()
            )
            with_local = sum(
                r[band]["local"]["exact"]["minimum"] is not None for r in items.values()
            )
            counted += [qty, f"{stable}/{len(items)}", f"{with_local}/{len(items)}"]
        panels.append([title, placements, *counted])
    table("PreviousRows", panels)
    ratios = []
    for label, rec in old["smoothing"].items():
        local = rec["main"]["local"]
        supplemental = local["exact"]["extra"]
        if supplemental["jobs"]:
            check(supplemental["add"]["Fold"] == ["97"] and supplemental["jobs"] == 1)
            ratios.append(
                [
                    label.replace("-", "--"),
                    rec["nominal"],
                    pct(local["first"]["excess"], 4),
                    "Fold 97",
                ]
            )
    table("ExtraRows", ratios)
    check(len(ratios) == 2)
    example = groups["reserve"]["11-15"]["initial"]["proof"]
    check(example["jobs"] == 8)
    critical = example["blockers"]["Delta"]
    check(
        critical["line"] == [12475, 16722]
        and F(critical["scale"]) == F(4, 5)
        and F(critical["factor"]) == F(3248297, 3214643)
    )
    check(
        F(12475 + 16722 * F(4, 5) * F(101, 100), 11614 + 17807 * F(4, 5) * F(99, 100))
        == F(critical["factor"])
    )
    for case, winner, safe in (
        ("11-15", "Delta", "35/138116"),
        ("17-29", "Direct", "79/48933"),
    ):
        q = groups["reserve"][case]
        check(q["minimax"] == winner and q["radii"][winner]["radius"] == safe)
    check(
        groups["reserve"]["11-15"]["period_ps"]["Direct"] == 29421
        and groups["reserve"]["11-15"]["period_ps"]["Delta"] == 29197
    )
    check(
        [row[0] for row in ratios] == ["05--15", "05--23"]
        and [row[2] for row in ratios] == ["0.0510", "0.0630"]
    )
    entries = []
    for opt in ORDER:
        v = example["blockers"][opt]
        entries.append(
            [
                opt,
                v["job"],
                v["rival"],
                f"{float(F(v['scale'])):.1f}",
                pct(F(v["factor"]) - 1, 4),
            ]
        )
    table("BlockedRows", entries)
    check(old["panel"]["13-31"]["main"]["winners"][1]["scale"] == "137/161")
    graph = get("paths.json")
    count = sum(
        len(t["segments"])
        for g in graph.values()
        for block in g.values()
        for marks in block.values()
        for t in marks.values()
    )
    check(count == 663)
    macros["OlderSegments"] = str(count)
    macros["LiveChecks"] = str(
        3
        * sum(
            len(t["segments"])
            for g in data.values()
            for block in g.values()
            for marks in block.values()
            for t in marks.values()
        )
    )
    check(macros["LiveChecks"] == "870")
    return "".join(
        "\\newcommand{\\" + k + "}{" + v + "}\n" for k, v in macros.items()
    ).encode("ascii")
