"""Check an experiment record, then recompute the two workload decisions exactly."""

import argparse
import json
import math
import re
from fractions import Fraction as F
from itertools import product
from pathlib import Path

from .challenge import VIEWS, circuit, schedule, setup
from .decision import assess, margins, unique
from .electrical import RUNS, netlist
from .inputs import DEFAULT, HERE, check, digest, inputs
from .models import library
from .proposal import SWEEPS, plan

REFERENCE = "daff703de925799b06c04222203f0f2de1891dff"
FORECAST = "041163beb47c7f89a0225c7f554fcec16735549721f07d9f54b714b5ff100c6a"
BUDGET = F(1, 20)
METHODS = ("resolved", "fine")
FOLDER = HERE / "records"
CONTROL = ("carry", "light", "heavy", "junctions")


def dump(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, indent=2) + "\n"


def jobs(view):
    if view == "carry":
        yield from (("base", a, b) for a, b in RUNS[:4])
        for method in METHODS:
            yield from ((method, a, b) for a, b in RUNS)
        yield from (("tight", a, b) for a, b in RUNS if max(a, b) in (1000, 1180))
    else:
        for method in METHODS:
            yield from ((method, a, b) for a, b in schedule(view))


def label(method, a, b):
    return f"{method}-{a}-{b}"


def valid(r, identity, expected=None):
    check(
        set(r)
        == {
            "A_ps",
            "B_ps",
            "method",
            "ngspice",
            "points",
            "readings",
            "deck_sha256",
            "data_sha256",
        },
        "Record fields",
    )
    check(
        type(r["A_ps"]) is int
        and type(r["B_ps"]) is int
        and (r["method"], r["A_ps"], r["B_ps"]) == identity,
        "Different trial",
    )
    check(
        all(
            type(r[k]) is str and re.fullmatch("[a-f0-9]{64}", r[k])
            for k in ("deck_sha256", "data_sha256")
        ),
        "Trace digest",
    )
    check(expected is None or r["deck_sha256"] == expected, "Different SPICE deck")
    check(
        type(r["ngspice"]) is str and re.fullmatch(r"\d+(?:\.\d+)?", r["ngspice"]),
        "Version",
    )
    min_steps = {"base": 2000, "resolved": 4000, "fine": 8000, "tight": 16000}
    check(
        type(r["points"]) is int and r["points"] >= min_steps[r["method"]],
        "Short trace",
    )
    check(set(r["readings"]) == {"sop0", "sop1", "pos0", "pos1"}, "Lane census")
    for x in r["readings"].values():
        check(
            set(x)
            == {"energy_aJ", "native_aJ", "forward_aJ", "cells_aJ", "excursion_ppm"}
            and len(x["cells_aJ"]) == len(x["excursion_ppm"]) == 4,
            "Meter census",
        )
        check(
            all(
                type(a) in (float, int) and math.isfinite(a)
                for a in [
                    x["energy_aJ"],
                    x["native_aJ"],
                    x["forward_aJ"],
                    *x["cells_aJ"],
                ]
            )
            and all(type(y) is int and abs(y) < 2_000_000 for y in x["excursion_ppm"]),
            "Invalid reading",
        )
        e = x["energy_aJ"]
        check(e > 0 and abs(sum(x["cells_aJ"]) - e) < 0.0000301, "Cell sum")
        check(
            abs(x["native_aJ"] - e) < max(0.40002, 0.002 * e + 0.00002),
            "Integration check",
        )


def decks(view):
    files = inputs(DEFAULT)
    if view == "carry":
        compact = library(files, {"and2_1", "or2_1"})
        full = library(files, {"and2_1", "or2_1"}, full=True)
        for method, a, b in jobs(view):
            deck = netlist(a, b, method, full if method == "tight" else compact)[0]
            yield label(method, a, b), digest(deck.encode())
    else:
        devices = setup(files, view)
        for method, a, b in jobs(view):
            deck = circuit(a, b, method, devices, view)[0]
            yield label(method, a, b), digest(deck.encode())


def collect(root, view, recheck):
    hashes = dict(decks(view)) if recheck else {}
    records = {}
    for job in jobs(view):
        tag = label(*job)
        name = tag if view == "carry" else f"{view}-{tag}"
        record = json.loads(
            (root / (name + ".json")).read_text(), object_pairs_hook=unique
        )
        valid(record, job, hashes.get(tag))
        records[tag] = record
    return records


def dataset(view, records):
    check(
        set(records) == {label(*job) for job in jobs(view)},
        "Incomplete or extra trials",
    )
    for job in jobs(view):
        valid(records[label(*job)], job)
    check(
        len({d["data_sha256"] for d in records.values()}) == len(records),
        "Repeated raw grid",
    )
    return {
        "schema": "sv-closed-carry-1",
        "view": view,
        "physical": False,
        "measurements": 0,
        "forecast": FORECAST,
        "reference": REFERENCE,
        "jobs": records,
    }


def write_new(path, text):
    if path.exists():
        check(path.read_text() == text, "Changed result at " + str(path))
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as fd:
        fd.write(text)


def read(view, check_decks=False):
    raw = (FOLDER / (view + ".json")).read_text()
    doc = json.loads(raw, object_pairs_hook=unique)
    data = doc["jobs"]
    check(dump(dataset(view, data)) == raw, "Evidence header or record ordering")
    if check_decks:
        for name, key in decks(view):
            check(data[name]["deck_sha256"] == key, "SPICE deck identity")
    return data


def trial(records, method, word, gap):
    k, x, y = map(int, word)
    r = records[label(method, 1000 + x * gap, 1000 + y * gap)]
    return [r["readings"][s + str(k)] for s in ("sop", "pos")]


def scalar(v):
    return F(str(v)) / 1000


def costs(records, method, gap, meter="energy_aJ"):
    result = {}
    for bits in product("01", repeat=3):
        key = "".join(bits)
        first, last = trial(records, method, key, gap)
        result[key] = scalar(first[meter]) - scalar(last[meter])
    return result


def arm(key, p):
    return (sum(map(int, key)) % 2) == p


def contrast(d, p):
    return sum(x for key, x in d.items() if arm(key, p)) / 4


def box(records, gap, methods=METHODS):
    # Allow each context to take the less favorable of both numerical methods
    # and both integrators, independently. This is an explicit sensitivity set.
    bounds = [
        costs(records, method, gap, src)
        for method in methods
        for src in ("energy_aJ", "native_aJ")
    ]
    return {
        key: (min(t[key] for t in bounds), max(t[key] for t in bounds))
        for key in bounds[0]
    }


def request(bounds, total=1):
    return {
        "schema": "sv-pair-risk-v1",
        "margins": {key: total for key in margins({k: int(arm(k, 0)) for k in bounds})},
        "differences": {k: list(map(str, v)) for k, v in bounds.items()},
        "regret_budget": str(BUDGET),
        "counter_error": 0,
    }


def winner(value):
    return "sop" if value < -BUDGET else "pos" if value > BUDGET else "within"


def summarize(records, view):
    out = {}
    for gap in SWEEPS if view == "carry" else VIEWS[view][1]:
        methods = (*METHODS, "tight") if gap == 180 and view == "carry" else METHODS
        if view == "carry" and gap == 720:
            methods = ("base", *METHODS)
        rect = box(records, gap, methods)
        h = request(rect)["margins"]
        result = assess(h, rect, BUDGET)
        rows = []
        for p in (0, 1):
            reports = {
                m: [
                    float(contrast(costs(records, m, gap, meter), p))
                    for meter in ("energy_aJ", "native_aJ")
                ]
                for m in methods
            }
            scores = {winner(F(str(x))) for row in reports.values() for x in row}
            option = scores.pop() if len(scores) == 1 else "unresolved"
            trial_set = [trial(records, "fine", k, gap) for k in rect if arm(k, p)]
            means = [
                sum(scalar(row[j]["energy_aJ"]) for row in trial_set) / 4
                for j in [0, 1]
            ]
            parts = [
                sum(
                    scalar(u["cells_aJ"][j]) - scalar(v["cells_aJ"][j])
                    for u, v in trial_set
                )
                / 4
                for j in range(4)
            ]
            check(
                abs(sum(parts) - means[0] + means[1]) < F(1, 10**7), "Attribution sum"
            )
            rows.append(
                {
                    "methods": reports,
                    "parity": p,
                    "choice": option,
                    "mean_fJ": list(map(float, means)),
                    "cells_fJ": list(map(float, parts)),
                }
            )
        out[str(gap)] = {
            "rows": rows,
            "lower_upper": result["mean_difference"],
            "eligible": result["eligible"],
            "status": result["status"],
            "worst_loss": result["regret"],
        }
    return out


def compare(archived, new):
    check(set(archived) == set(new), "Different runs")
    max_residual = 0
    for tag, row in archived.items():
        other = new[tag]
        check(row["deck_sha256"] == other["deck_sha256"], "Changed fixture")
        for name, x in row["readings"].items():
            y = other["readings"][name]
            delta = max(
                abs(a - b)
                for a, b in zip(
                    [x["energy_aJ"], x["native_aJ"], x["forward_aJ"], *x["cells_aJ"]],
                    [y["energy_aJ"], y["native_aJ"], y["forward_aJ"], *y["cells_aJ"]],
                    strict=True,
                )
            )
            check(
                delta <= 1.0, ("Reproduction outside 1 aJ tolerance", tag, name, delta)
            )
            check(
                max(abs(a - b) for a, b in zip(x["excursion_ppm"], y["excursion_ppm"]))
                <= 1000,
                "Different voltage excursions",
            )
            max_residual = max(max_residual, delta)
    return max_residual


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--view", choices=CONTROL, default="carry")
    ap.add_argument("--decks", action="store_true")
    ap.add_argument("--new", type=Path, help="compare a live run with the archive")
    ap.add_argument("--archive", type=Path, help="package a completed run once")
    ap.add_argument(
        "--example",
        type=int,
        choices=SWEEPS,
        help="print a decision request for a gap in ps",
    )
    args = ap.parse_args()
    check(digest((HERE / "forecast.json").read_bytes()) == FORECAST, "Prior identity")
    if args.decks:
        check(dump(plan()) == (HERE / "forecast.json").read_text(), "Prior changed")
    if args.archive:
        data = collect(args.archive, args.view, True)
        pack = dump(dataset(args.view, data))
        result = dump(summarize(data, args.view))
        write_new(FOLDER / (args.view + ".json"), pack)
        write_new(FOLDER / (args.view + "-decisions.json"), result)
    data = read(args.view, args.decks)
    results = summarize(data, args.view)
    check(
        dump(results) == (FOLDER / (args.view + "-decisions.json")).read_text(),
        "Changed verdicts",
    )
    if args.new:
        now = collect(args.new, args.view, True)
        error = compare(data, now)
        updated = summarize(now, args.view)
        for gap in updated:
            check(
                [r["choice"] for r in updated[gap]["rows"]]
                == [r["choice"] for r in results[gap]["rows"]]
                and updated[gap]["eligible"] == results[gap]["eligible"],
                "Decision changed on replay",
            )
        print("Maximum reproduction residual in aJ", error)
    if args.example:
        check(args.view == "carry" and not args.new, "Request the nominal carry alone")
        keys = results[str(args.example)]["rows"][0]["methods"]
        print(dump(request(box(data, args.example, keys))), end="")
        return
    print(args.view, len(data), "simulation records. No physical evidence.")
    for gap, val in results.items():
        print(
            gap,
            "ps",
            *(f"{r['methods']['fine'][0]:+.6f} ({r['choice']})" for r in val["rows"]),
            val["status"],
            ",".join(val["eligible"]),
        )


if __name__ == "__main__":
    main()
