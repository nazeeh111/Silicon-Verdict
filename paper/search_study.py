"""Recompute paper tables from the published search and timing ledgers."""

import argparse
import csv
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "benchmark" / "sparse"
ROLES = ("first", "replay")
NAMES = {
    "sparse": "Sparse",
    "dense": "Base network",
    "shift": "Shifted experts",
    "contract": "Compatibility",
}


def require(value, why):
    if not value:
        raise ValueError(why)


def read(p):
    return json.loads((DATA / p).read_bytes())


def records(path):
    with (DATA / path).open(newline="") as f:
        return list(csv.DictReader(f))


def body(rows):
    return "\n".join(" & ".join(map(str, row)) + r" \\" for row in rows)


def programs():
    tests = records("orbits/records/first.csv")
    summary = read("orbits/records/scores.json")
    require(len(tests) == summary["cases"] == 257, "search coverage")

    def count(name):
        total = sum(r[name] == r["minimum"] for r in tests)
        require(total == summary["methods"][name]["optimal"], "cost mismatch")
        return total

    def run(role):
        doc = read("records/" + role + "/programs.json")
        require(
            doc["sizes"]["total"] == 1000503121 and doc["sizes"]["active"] == 1287121,
            "release",
        )
        result = {
            (g["method"], g["p"], r["mask"]): r["programs"][0]
            if r["programs"]
            else None
            for g in doc["groups"]
            for r in g["cases"]
        }
        require(len(result) == 128, "population")
        return result

    a, b = map(run, ROLES)
    require(
        sum(bool(p) for p in a.values()) == 104 and sum(a[k] != b[k] for k in a) == 32,
        "program change count",
    )
    rows = []
    for key, name in NAMES.items():
        solved = minimum = 0
        for p in range(4):
            for mask in range(8):
                j = (key, p, mask)
                require(
                    (a[j] or {}).get("charge") == (b[j] or {}).get("charge"),
                    "cost drift",
                )
                if a[j]:
                    delta = a[j]["charge"] - 64 - 10 * p
                    require(delta >= 0 and (key != "contract" or delta == 14), "price")
                    solved += 1
                    minimum += int(not delta)
                elif p != 0 or key == "contract":
                    raise ValueError("unexpected miss")
        rows.append(
            (
                name,
                solved,
                minimum,
                count(key + "_uniform_12"),
                count(key + "_weighted_12"),
            )
        )
    comparison = Counter(
        (
            r["sparse_uniform_12"] == r["minimum"],
            r["sparse_weighted_12"] == r["minimum"],
        )
        for r in tests
    )
    require(
        comparison
        == {
            (True, True): 116,
            (True, False): 21,
            (False, True): 12,
            (False, False): 108,
        },
        "held-out counts",
    )
    gaps = [
        int(r["sparse_weighted_12"]) - int(r["sparse_uniform_12"])
        for r in tests
        if r["sparse_weighted_12"] and r["sparse_uniform_12"]
    ]
    require(
        (sum(x < 0 for x in gaps), sum(x > 0 for x in gaps), gaps.count(0))
        == (34, 46, 170),
        "paired costs",
    )
    return {
        "searchRows": body(rows),
        "portfolioMin": count("original_plus_weighted"),
        "wideMin": count("sparse_original_24"),
    }


def compare(x, y, band=0):
    if None in (x, y):
        return "missing"
    if abs(x) <= band or abs(y) <= band:
        return "tie"
    return "flip" if (x < 0) != (y < 0) else "preserve"


def read_timing(folder, mode, role, forecast):
    table = records(folder + "/timing.csv")
    sample = {
        (r["case"], r["label"]): r
        for r in table
        if r["run"] == role and r["interpretation"] == mode
    }
    require(len(sample) == 32 * 8, "timing census")
    gaps = {}
    savings = {}
    price = []
    for name, s in forecast["cohorts"][role].items():
        ideal = {}
        routed = {}
        for label, job in s["available"].items():
            row = sample[name, label]
            ideal[label] = int(row["ideal_fs"])
            require(
                row["job"] == job
                and ideal[label] == forecast["screen"][job]["ideal"]["period_fs"],
                "selection changed",
            )
            times = [row["tt_" + i + "_fs"] for i in ("left", "right")]
            period = max(map(int, times)) if all(times) else None
            require(
                (str(period) if period else "") == row["tt_both_fs"], "pin assignment"
            )
            routed[label] = period
        base = min(
            ("direct", "generate", "majority", "split"), key=lambda x: (ideal[x], x)
        )
        picked = (
            "sparse" if "sparse" in ideal and ideal["sparse"] < ideal[base] else base
        )
        require(
            (base, picked)
            == tuple(s["ballots"][key]["chosen"] for key in ("base", "sparse")),
            "decision changed",
        )
        savings[name] = (
            None
            if None in (routed[base], routed[picked])
            else routed[base] - routed[picked]
        )
        for i, j in combinations(sorted(routed), 2):
            gap = None if None in (routed[i], routed[j]) else routed[i] - routed[j]
            gaps[name, i, j] = (ideal[i] - ideal[j], gap)
            if (i, j) == ("contract", "sparse") and gap is not None:
                require(
                    int(sample[name, i]["local_cost"])
                    - int(sample[name, j]["local_cost"])
                    == 14,
                    "local cost",
                )
                price.append(gap)
    require(len(gaps) == 752, "pairs")
    return gaps, savings, price


def timing():
    f = read("records/predictions.json")
    rows = []
    for key, folder, mode in (
        ("Original", "records", "connected"),
        ("Changed", "fanout/records", "branch"),
    ):
        for role in ROLES:
            gaps, savings, price = read_timing(folder, mode, role, f)
            orders = Counter(compare(*g) for g in gaps.values())
            robust = sum(compare(*g, 50000) == "flip" for g in gaps.values())
            if role == "first" and mode == "connected":
                require(
                    {k: x for k, x in savings.items() if x}
                    == {"p1m2": 23894, "p1m4": -13773},
                    "selected examples",
                )
                require(
                    len(price) == 16 and sum(p < 0 for p in price) == 9,
                    "price vs period",
                )
                earlier = gaps
            if role == "first" and mode == "branch":
                shifts = [(earlier[t][1], v[1]) for t, v in gaps.items()]
            rows.append(
                (
                    key,
                    "First" if role == "first" else "Repeat",
                    orders["preserve"],
                    orders["flip"],
                    orders["tie"],
                    orders["missing"],
                    robust,
                )
            )
    counts = Counter(compare(*pair) for pair in shifts)
    return {
        "orderRows": body(rows),
        "clockStrict": counts["flip"] + counts["preserve"],
        "clockFlips": counts["flip"],
        "clockStable": sum(compare(*pair, 50000) == "flip" for pair in shifts),
    }


def agreement():
    """Plot actual step changes and test every tabulated 25 ps count."""
    rows = records("fanout/records/agreement.csv")
    require(len(rows) == 320, "agreement rows")
    limits = [
        ("order", "Full order", "navy"),
        ("choice", "Mapped choice", "rust"),
        ("winner", "Any winner", "forest"),
    ]

    def elements(role, case):
        return [
            r
            for r in rows
            if r["panel"] == case and r["run"] == role and r["missing"] == "0"
        ]

    groups = []
    for name, label in (
        ("trees", "Two trees"),
        ("mapping", "Map and route"),
        ("libraries", "Three corners"),
        ("pins", "Two pin sides"),
        ("six", "Sides and corners"),
    ):
        a = elements("first", name)
        b = elements("replay", name)
        require(len(b) == len(a) == (24 if name == "trees" else 32), "panel size")
        numbers = [
            max(int(r[k + "_2r_fs"]) for r in a) / 2000 for k in ("order", "winner")
        ]
        failures = [
            sum(int(r[k + "_2r_fs"]) > 50000 for r in data)
            for data, k in ((a, "order"), (a, "winner"), (a, "choice"), (b, "choice"))
        ]
        groups.append((label, len(a), *(f"{x:.4f}" for x in numbers), *failures))
    require(groups[-1][2:] == ("51.5375", "15.8625", 6, 0, 4, 6), "abstract and text")
    sample = elements("first", "six")
    scores = read("fanout/records/scores.json")
    require(scores["qualified"] == 216 and not scores["exclusions"], "clock acceptance")
    ref = next(r for r in sample if r["task"] == "p0m2")
    require(
        ref["winner_2r_fs"] == "0"
        and ref["best"] == "p0m2-contract"
        and ref["order_2r_fs"] == "103075",
        "witness",
    )
    require(
        [
            sum(int(r[k + "_2r_fs"]) > 50000 for r in sample)
            for k in ("unit", "sparse", "limited_choice", "limited_winner")
        ]
        == [20, 9, 3, 1],
        "menu contrast",
    )
    figure = [
        r"\begingroup\setlength{\unitlength}{1pt}\footnotesize",
        r"\begin{picture}(452,163)",
    ]

    def put(x, y, item):
        figure.append(rf"\put({x:.3f},{y:.3f}){{{item}}}")

    def text(x, y, label, anchor=""):
        put(
            x,
            y,
            r"\makebox(0,0)"
            + ("[" + anchor + "]" if anchor else "")
            + "{"
            + str(label)
            + "}",
        )

    def line(x, y, horizontal, width, colour, stroke=0.35):
        if width <= 0:
            return
        direction = "1,0" if horizontal else "0,1"
        put(
            x,
            y,
            rf"\color{{{colour}}}\linethickness{{{stroke}pt}}\line({direction}){{{width:.3f}}}",
        )

    def h(t):
        return 34 + 7.3 * t

    def v(n):
        return 31 + 3.15 * n

    for value in (0, 8, 16, 24, 32):
        line(h(0), v(value), True, h(55) - h(0), "rulegray")
        text(27, v(value), value, "r")
    for step in (0, 10, 20, 30, 40, 50):
        text(h(step), 20, step)
    text(229, 5, "Allowed error per period (ps)")
    for i in range(25):
        line(h(25), v(0) + i * 4, False, 2, "black!65", 0.65)
    text(h(25), 20, r"\textbf{25}")
    text(2, 148, r"\textbf{Incompatible tasks}", "l")
    for (key, label, col), left in zip(limits, (116, 209, 327), strict=True):
        times = Counter(int(r[key + "_2r_fs"]) / 2000 for r in sample)
        require(max(times) < 55, "plot limits")
        height = 32 - times[0]
        previous = 0
        line(left, 148, True, 13, col, 1.8)
        text(left + 18, 148, rf"\textcolor{{{col}}}{{{label}}}", "l")
        for t, n in sorted(times.items()):
            if t == 0:
                continue
            line(h(previous), v(height), True, h(t) - h(previous), col, 1.25)
            height -= n
            line(h(t), v(height), False, v(n) - v(0), col, 1.25)
            previous = t
        require(height == 0, "remaining tasks")
        count = sum(n for t, n in times.items() if t > 25)
        put(h(25), v(count), rf"\color{{{col}}}\makebox(0,0){{\large$\bullet$}}")
    figure.extend([r"\end{picture}", r"\endgroup"])
    return {"radiusRows": body(groups), "agreementGraph": "\n".join(figure)}


def offsets():
    data = records("fanout/records/offsets.csv")
    original = records("fanout/records/agreement.csv")
    require(len(data) == len(original) == 320, "offsets coverage")
    for prior, r in zip(original, data, strict=True):
        require(
            all(
                prior[k] == r[k] for k in ("task", "run", "panel", "sources", "missing")
            ),
            "identity",
        )
        require(prior["order_2r_fs"] == r["independent_2r_fs"], "free radius")
        if r["missing"] == "0":
            require(
                int(r["shared_2r_fs"]) >= int(prior["order_2r_fs"]), "model inclusion"
            )
        else:
            require(not r["shared_2r_fs"] and r["panel"] == "trees", "censored results")
    bands = []
    for radius in (0, 10, 20, 25, 25.01, 30, 40, 50):
        row = [radius]
        for role in ROLES:
            frame = [r for r in data if r["run"] == role and r["panel"] == "six"]
            require(
                len(frame) == 32 and any(r["shared_2r_fs"] == "50010" for r in frame),
                "near boundary",
            )
            row.extend(
                sum(int(r[model + "_2r_fs"]) > round(2000 * radius) for r in frame)
                for model in ("independent", "shared")
            )
        bands.append(row)
    require(bands[3] == [25, 6, 10, 6, 7], "shared counts")
    return {"offsetRows": body(bands)}


def write(out, record=False):
    macros = {**programs(), **timing(), **agreement(), **offsets()}
    payload = "".join(
        f"\\newcommand{{\\{k}}}{{{v}}}" + "\n" for k, v in macros.items()
    ).encode("ascii")
    path = out / "search.tex"
    if record:
        path.write_bytes(payload)
    require(payload == path.read_bytes(), "table drift")
    print(f"Checked {len(macros)} quantities and blocks against the search ledgers")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=HERE)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    write(args.out, args.record)
