"""Derive all study rows and vector figures from the archived public models."""

import csv
import hashlib
import json
import math
from fractions import Fraction as F
from pathlib import Path

from paper.paired_build import check

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "asic/carrytile/early/clock_charge"
STUDY = DATA / "precision"
NAME = "wire-access"
PIN = "3d26eb2b819110257843c057e984e9499b5f2c5a"
BASE = "https://github.com/nazeeh111/Silicon-Verdict"
SOLVER = "af887627525082a12b0b7d04344c073aa720073c"
TOOLS = BASE + "/tree/" + SOLVER + "/asic/carrytile/early/clock_charge/precision"
LINK = BASE + "/tree/" + PIN + "/asic/carrytile/early/clock_charge"
REFS = {
    "fill": "https://doi.org/10.1145/3316781.3317826",
    "coupling": "https://doi.org/10.1109/TCAD.2005.853690",
    "robust": "https://www.jmlr.org/papers/v9/krause08b.html",
    "dual": "https://web.stanford.edu/~boyd/cvxbook/",
    "convex": "https://web.stanford.edu/~boyd/papers/sensor_selection.html",
    "implicit": "https://arxiv.org/abs/1102.1472",
    "ihp": "https://github.com/IHP-GmbH/IHP-Open-PDK",
    "magic": "https://opencircuitdesign.com/magic/commandref/ext2spice.html",
    "eg": "https://real-j.mtak.hu/512/",
    "leray": "https://link.springer.com/article/10.1007/s00493-023-00044-5",
    "failures": "https://arxiv.org/abs/1507.07205",
    "worst": "https://doi.org/10.1109/CDC.2013.6760894",
}
CASES = [
    ("direct112", "D112", "carrytile-b112", "initial-bare"),
    ("direct108", "D108", "carrytile-b108", "initial-bare"),
    ("neural112", "N112", "carryfliptile-b112", "initial-bare"),
    ("neural108", "N108", "carryfliptile-b108", "revised-bare"),
    ("neural108-first", "N108-I", "carryfliptile-b108", "initial-bare"),
    ("neural108-repair", "N108-R", "carryfliptile-b108", "revised-initial"),
]
PAGES = {
    "PinRows": 2,
    "SearchRows": 4,
    "CostRows": 5,
    "LimitRows": 5,
    "OutageRows": 6,
    "DemoRows": 8,
}
ANCHORS = [
    "Clock Wire Access",
    "From a routed layout",
    "Where a strict sign fails",
    "Ruling out untested",
    "Precision across",
    "When one wire is unavailable",
    "A tight access bound",
    "Positive integer",
    "Reproducing the study",
    "References",
]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def inputs():
    names = [
        "summary.json",
        "routes.csv",
        "observers.json",
        "bounds.csv",
        "witnesses.json.z",
        "audit.py",
        "monitors.py",
        "bounds.py",
        "extract.py",
        "routes.py",
        "search.py",
    ]
    all_files = [DATA / x for x in names] + [
        DATA / (n + ".json.z") for n in sorted({v[2] for v in CASES})
    ]
    all_files.extend(
        STUDY / x
        for x in [
            "availability.json",
            "thresholds.csv",
            "thresholds.json.z",
            "access.py",
            "access_check.py",
            "adversary.py",
            "availability.py",
            "choose.py",
            "cli.py",
            "extremal.py",
            "generate.py",
            "panel.py",
            "proof.py",
            "replay.py",
            "sample.py",
            "solve.py",
            "test_access.py",
            "test_availability.py",
            "test_panel.py",
            "test_precision.py",
        ]
    )
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in sorted(all_files)}


def identity():
    return sha(json.dumps(inputs(), sort_keys=True, separators=(",", ":")).encode())


def fmt(x, places, side=0):
    q = F(x) * 10**places
    value = math.floor(q) if side < 0 else math.ceil(q) if side > 0 else round(q)
    left, right = divmod(abs(value), 10**places)
    return ("-" if value < 0 else "") + f"{left}.{right:0{places}d}"


def read(path):
    doc = json.loads(path.read_bytes())
    check(
        doc["decision"] == "HOLD"
        and doc["physical"] is doc["approved"] is doc["integrated"] is False
        and type(doc["measurements"]) is int
        and doc["measurements"] == 0
        and doc["evidence"] == "isolated_capacitor_model",
        "not a model",
    )
    return doc


def build_rows():
    raw = read(DATA / "summary.json")["layouts"]
    results = read(DATA / "observers.json")["results"]
    availability = json.loads((STUDY / "availability.json").read_bytes())
    rows = list(csv.DictReader((STUDY / "thresholds.csv").read_text().splitlines()))
    wires = list(csv.DictReader((DATA / "routes.csv").read_text().splitlines()))
    check(
        len(rows) == 167
        and len(results) == 6
        and len(raw) == 4
        and len(availability) == 6,
        "inventory",
    )
    tables = {key: [] for key in PAGES}
    figure = []
    for arg, label, layout, comparison in CASES:
        case = layout + "/" + comparison
        entry = results[case]
        route = raw[layout]
        n = route["wires"]
        k = entry["minimum"]
        observed = route["contrasts"][comparison]
        lines = [r for r in wires if r["contrast"] == case]
        check(len(lines) == n and sum(int(r["sinks"]) for r in lines) == 142, "route")
        pin = observed["pin"]["range_ff"][0]
        center, l, h = observed["tree"]["range_ff"][:3]
        check(F(l) < 0 < F(h) and F(center) < 0, "pin ambiguity")
        tables["PinRows"].append(
            [
                label,
                n,
                fmt(pin, 5),
                fmt(center, 4),
                fmt(l, 3, -1),
                fmt(h, 3, 1),
                observed["sink_wires"]["fixed_pin"]["both"],
            ]
        )
        sets = []
        for number, scope in enumerate(["all_working_minimum", "survived_bounds"]):
            group = [r for r in rows if r["model"] == case and r["catalog"] == scope]
            check(
                all(
                    int(r["wires"]) == k + number
                    and r["evidence"] == "model_only"
                    and int(r["all_subsets"]) == math.comb(n, k + number)
                    and len(group) == int(r["evaluated_sets"])
                    and F(0) <= F(r["ceiling_ff"]) - F(r["floor_ff"]) <= F(1, 10**12)
                    for r in group
                ),
                "set rows",
            )
            check(
                group[0]["global_best"] == "1" and F(group[0]["floor_ff"]) > 0,
                "missing maximum",
            )
            sets.append(group)
        low, high = sets
        check(len(low) == entry["search"][-1]["successes"] and len(high) > 0, "counts")
        if arg == "direct112":
            extra = set(high[0]["wire_names"].split(",")) - set(
                low[0]["wire_names"].split(",")
            )
            check(extra == {"clknet_3_0_0_clk"}, "wire identity")
            wire = next(r for r in lines if r["wire"] in extra)
            check(
                (wire["length_nm"], wire["sinks"], wire["children"])
                == ("82440", "0", "4"),
                "new route",
            )
            for row in entry["search"][-2:]:
                count = row["successes"]
                tables["SearchRows"].append(
                    [
                        row["cost"],
                        f"{row['possible_sets']:,}",
                        f"{row['after_price']:,}",
                        row["counterexamples"] + count,
                        count,
                    ]
                )
            tables["SearchRows"].append(
                [
                    k + 1,
                    f"{math.comb(n, k + 1):,}",
                    "809",
                    len(high),
                    sum(int(z["global_best"]) for z in high),
                ]
            )
        tables["CostRows"].append(
            [
                label,
                k,
                len(low),
                len(entry["mandatory"]),
                entry["appearances"].get("clk", 0),
                entry["greedy_size"],
                f"{math.comb(n, k + 1):,}",
                len(high),
            ]
        )
        a, b = low[0], high[0]
        lower = F(b["floor_ff"]) / F(a["ceiling_ff"])
        upper = F(b["ceiling_ff"]) / F(a["floor_ff"])
        check(fmt(lower, 2) == fmt(upper, 2), "unstable ratio")
        tables["LimitRows"].append(
            [label, k, k + 1, a["floor_ff"], b["floor_ff"], fmt(lower, 2)]
        )
        record = availability[arg]
        check(
            len(record["common"]) == len(entry["mandatory"])
            and record["survivors"] == sum(F(v) > 0 for v in record["lost"].values()),
            "availability",
        )
        tables["OutageRows"].append(
            [
                label,
                k,
                record["survivors"],
                k + 1,
                len(record["common"]),
                len(record["pool"]) if record["pool"] else "none",
                record["worst_ff"] if record["pool"] else "none",
            ]
        )
        figure.append((label, lower))
    for k in range(1, 7):
        n = (k + 2) ** 2 // 4
        r = max(2, (k + 2) // 2)
        p = k + 1 - r
        dimension = r * p + 1
        count = sum(math.comb(n, j) for j in range(k + 1))
        tables["DemoRows"].append([k, r, p, n, dimension, f"{count:,}", r])
    return {
        k: [list(map(str, row)) for row in lines] for k, lines in tables.items()
    }, figure


def bars(ratios):
    # Positions measured from a 1x baseline, with a common log2 scale.
    out = [r"\begin{picture}(432,129)"]
    for k in range(7):
        x = 78 + 47 * k
        out.append(rf"\put({x},17){{\color{{faint}}\rule{{0.4pt}}{{108pt}}}}")
        out.append(rf"\put({x},7){{\makebox(0,0){{\scriptsize {2**k}}}}}")
    for i, (key, value) in enumerate(ratios):
        y = 116 - 18 * i
        width = round(47 * math.log2(value), 2)
        out.append(rf"\put(6,{y}){{\makebox(0,0)[l]{{\small {key}}}}}")
        out.append(rf"\put(78,{y}){{\color{{teal}}\rule{{{width}pt}}{{1.1pt}}}}")
        out.append(
            rf"\put({78 + width:.2f},{y}){{\color{{teal}}\makebox(0,0){{\rule{{4pt}}{{4pt}}}}}}"
        )
        out.append(rf"\put(426,{y}){{\makebox(0,0)[r]{{\small {fmt(value, 2)}}}}}")
    out.append(r"\end{picture}")
    return "\n".join(out)


def generate():
    tables, ratios = build_rows()
    lines = [r"\newcommand{\studyhash}{" + identity()[:16] + "}"]
    for key, rows in tables.items():
        lines.append("\\newcommand{\\" + key + "}{%")
        for row in rows:
            line = " & ".join(r"$" + s + "$" if s.startswith("-") else s for s in row)
            lines.append(line + r"\\")
        lines.append("}")
    lines.append("\\newcommand{\\ratios}{%\n" + bars(ratios) + "%\n}")
    return ("\n".join(lines) + "\n").encode("ascii")
