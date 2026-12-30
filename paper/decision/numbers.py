"""Compute printed tables from published receipts and the historical excerpt."""

import csv
import io
import json
import sys
from decimal import Decimal, localcontext
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "bench/filter"
sys.path.insert(0, str(EXPERIMENT))
import strict
import verify

NAME = "comparison-proof"
PIN = "7c63138f854d31d03d18b5b97acccbdf5aa5d076"
ANCHORS = [
    "What is a decision worth?",
    "Effort after an interruption",
    "A shared scale changes the proof",
    "Equivalent filters and recorded periods",
    "Predicting the next route",
    "Six decisions before the audit",
    "How much calibration matters",
    "Reproduction and limits",
]
REFS = {
    "tree": "10.1016/0004-3702(75)90019-3",
    "race": "iridia.ulb.ac.be/~stuetzle/publications/BirStuPaqVar02.pdf",
    "cap": "1401.3492",
    "tools": "1903.10407",
    "archive": "10.18419/DARUS-5866",
}
INPUTS = [
    "bench/filter/" + s
    for s in (
        "results.json",
        "smoothing-results.json",
        "stops.json",
        "selective.json.z",
        "symmetric.json.z",
        "menu-cases.json",
        "live-plan.md",
        "strict.py",
        "verify.py",
        "selected.py",
        "guard/plan.md",
        "guard/sensitivity.json",
        "guard/alternatives.csv",
        "guard/exhaustive.json",
    )
] + ["external/darus/data/test.csv"]


def need(b):
    if not b:
        raise ValueError("Check input tables")


def nfmt(v, n=3):
    x = Q(v)
    with localcontext() as ctx:
        ctx.prec = 56
        return f"{Decimal(x.numerator) / Decimal(x.denominator):.{n}f}"


def generate():
    data = {}

    def table(key, rows):
        data[key] = "\n".join(" & ".join(map(str, r)) + r" \\" for r in rows)

    b = verify.read("results.json")
    p = verify.read("smoothing-results.json")
    need(p["hardware_runs"] == b["device_measurements"] == 0)
    need(p["target_violations"] == 0 and b["holdout_routes_run"] == 144)
    need(p["audit_jobs"] == p["selection_jobs"] == 36)
    original = b["panels"]
    sets = original["reference"], original["challenge"], p["replay"]
    labels = [
        "Direct",
        "Fold",
        "LUTs",
        "Depth",
        "Ridge",
        "Ridge + seeds",
        "Race",
        "Full table",
    ]
    rows = []
    for title, policy in zip(labels, verify.POLICIES, strict=True):
        scores = [
            part[limit][policy]["jobs"] for part in sets for limit in ("0", "20100")
        ]
        rows.append([title, *scores])
    table("JobRows", rows)
    counts = []
    for key, name in [("lut", "LUTs"), ("carry", "Carries"), ("depth", "Depth")]:
        record = [name]
        for k in sets:
            item = k["proxies"][key]
            record.append(
                str(item["reversal"]) + "/" + str(item["agreement"] + item["reversal"])
            )
        counts.append(record)
    table("ProxyRows", counts)
    margins = strict.margins()
    sensitivity = verify.read("guard/sensitivity.json")
    tables = sensitivity["results"]
    base = tables[0]["sets"]
    rows = []
    for label, item in p["tasks"].items():
        need(
            item["above_hindsight"] == 0 and item["exact_winners"] == [item["selected"]]
        )
        a, b = map(int, label.split("-"))
        cases = [nfmt(Q(item["period_ps"][m]) / 1000) for m in verify.M]
        marked = [
            r"\textbf{" + v + "}" if item["selected"] == m else v
            for m, v in zip(verify.M, cases, strict=True)
        ]
        rows.append([f"{a}, {b}", *marked, int(margins[label]), item["earlier_model"]])
    table("ChoiceRows", rows)
    need(min(margins.values()) >= 356 and len(margins) == 6)
    prices = verify.read("selective.json.z")
    case = "05-15"
    partial = []
    for method in verify.M:
        costs = []
        for seed in verify.S:
            k = f"{case}-{method}-{seed}"
            costs.append(
                nfmt(verify.inspect(prices[k]) / 1000) if k in prices else "--"
            )
        partial.append([method, *costs])
    table("EarlyRows", partial)
    need(len(tables) == 16 and len(base["oscillators"]["rows"]) == 17)
    readings = (ROOT / INPUTS[-1]).read_bytes()
    need(sha256(readings).hexdigest() == sensitivity["historical_sha256"])
    by_case = {}
    for row in csv.DictReader(io.StringIO(readings.decode("ascii"))):
        group = tuple(row[k] for k in ("vdd", "vbbn", "vbbp"))
        case = by_case.setdefault(group, {})
        key = int(row["dut"])
        need(key not in case and row["state"] == "ok")
        case[key] = Q(row["frequency"])
    need(
        len(by_case) == 354
        and all(
            set(a) == set(range(6, 11))
            and a[8] > max(v for i, v in a.items() if i != 8)
            for a in by_case.values()
        )
    )

    def code(row):
        n = row["certified"]
        return str(n) + " (" + str(row["total_effort"]) + ")" if n else "0"

    compact = []
    for left, right in zip(tables[:8], tables[8:], strict=True):
        need(left["limit"] == 0 and right["limit"] == 20100)
        need(all(left[k] == right[k] for k in ("local", "common", "separate")))
        mode = (
            "either"
            if not left["common"]
            else "separate"
            if left["separate"]
            else "matched"
        )
        ent = [f"{left['local'] / 10000:g}", f"{left['common'] / 10000:g}", mode]
        for row in (left, right):
            ent.extend(
                code(row["sets"][k]) for k in ("selective", "complete", "oscillators")
            )
        compact.append(ent)
    table("StressRows", compact)
    data["Pivotal"] = (
        f"{sum(rr['pivotal_reports'] for s in tables for k in s['sets'].values() for rr in k['rows'].values()):,}"
    )
    for name, study in (("Early", "selective"), ("All", "complete")):
        data[name + "Radius"] = (
            f"{min(x['local_radius']['max_integer_ppm'] for x in base[study]['rows'].values()):,}"
        )
    candidates = list(
        csv.DictReader(io.StringIO((EXPERIMENT / "guard/alternatives.csv").read_text()))
    )
    ties = [
        row
        for row in candidates
        if row["source"] == "oscillators" and row["price_tie"] == row["chosen"] == "1"
    ]
    need(len(candidates) == 2128 and len(ties) == 21)
    data["PriceTies"] = str(len(ties))
    w = verify.read("menu-cases.json")
    data["Games"] = f"{w['generated']['states']:,}"
    h = verify.read("guard/exhaustive.json")
    need(h["mismatches"] == w["discrepancies"] == 0 and h["checks"]["menus"] == 256)
    for code_name, source in [
        ("Extremes", "endpoint_assignments"),
        ("Subsets", "rival_subsets"),
        ("Drop", "deletions"),
    ]:
        data[code_name] = f"{h['checks'][source]:,}"
    return "".join(
        "\\newcommand{\\" + name + "}{" + val + "}\n" for name, val in data.items()
    ).encode("ascii")


if __name__ == "__main__":
    print(json.dumps({"analysis": PIN, "table_sha256": sha256(generate()).hexdigest()}))
