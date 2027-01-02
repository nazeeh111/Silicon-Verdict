"""Derive display data and verify a portable browser decision against the exact solver."""

import argparse
import itertools
import json
import re
import sys
from fractions import Fraction as F
from pathlib import Path

from .cli import samples, verdict
from .decision import unique
from .inputs import HERE, ROOT, check, digest
from .results import label, read
from .waveform import TOL, VIEWS

PAGE = ROOT / "docs/activity/index.html"
SOURCE = HERE / "records/pulses.json"
OPEN = '<script type="application/json" id="source">'
SCALE = 400_000_000
NODES = [f"v(n{t}1{p})" for p in "pjy" for t in ("sop", "pos")]


def load_pulses(folder):
    out = {}
    for name, gap in VIEWS:
        row = json.loads(
            (folder / f"{name}-{gap}.json").read_text(), object_pairs_hook=unique
        )
        out[f"{name}/{gap}"] = row
    return out


def validate(pulses):
    check(set(pulses) == {f"{v}/{t}" for v, t in VIEWS}, "Waveform inventory")
    for key, row in pulses.items():
        view, ns = key.split("/")
        gap = int(ns)
        rec = read(view)[label("fine", 1000 + gap, 1000)]
        check(
            row["view"] == view
            and row["gap_ps"] == gap
            and row["columns"] == NODES
            and row["tag"] == "110"
            and row["source"] == rec["data_sha256"],
            "Waveform identity",
        )
        check(0 <= row["max_error_uV"] <= TOL, "Resampling error")
        data = row["display"]
        check(
            row["samples"] > len(data) > 2
            and -100000 <= data[0][0] < -99000
            and 2499000 < data[-1][0] <= 2500000,
            "Pulse coverage",
        )
        check(
            all(len(t) == 7 and all(type(x) is int for x in t) for t in data),
            "Pulse format",
        )
        check(all(a[0] < b[0] for a, b in itertools.pairwise(data)), "Pulse order")
        for j in range(6):
            peak = rec["readings"][("sop1", "pos1")[j % 2]]["excursion_ppm"][j // 2 + 1]
            minimum = min(r[j + 1] for r in data)
            check(
                abs(minimum - (1_000_000 - peak) * 1.8) <= TOL + 2,
                "Wrong signal extremum",
            )


def contents(pulses):
    validate(pulses)
    bank = samples()
    cases = {}
    for key, doc in bank.items():
        rows = []
        for name, scenario in doc["scenarios"].items():
            worlds = []
            for parity in (0, 1):
                arms = []
                for design in ("SOP", "POS"):
                    avg = (
                        sum(
                            F(x)
                            for s, x in scenario[design].items()
                            if s.count("1") % 2 == parity
                        )
                        / 4
                    )
                    check(
                        (avg * SCALE).denominator == 1 and 0 <= avg <= 1000,
                        "Energy grid",
                    )
                    arms.append(int(avg * SCALE))
                worlds.append(arms)
            rows.append([name, *worlds])
        cases[key] = rows
    volts = {}
    for view, gap in VIEWS:
        key = f"{view}/{gap}"
        rec = read(view)[label("fine", 1000 + gap, 1000)]
        points = pulses[key]["display"]
        volts[key] = {
            "grid": rec["data_sha256"],
            "rows": points,
            "energy": [
                [r["cells_aJ"][p] for p in [1, 2, 3]]
                for r in [rec["readings"]["sop1"], rec["readings"]["pos1"]]
            ],
        }
    return {
        "schema": "sv-activity-plot-1",
        "physical": False,
        "measurements": 0,
        "source": digest((HERE / "examples.json").read_bytes()),
        "scale": SCALE,
        "cases": cases,
        "waveforms": volts,
    }


def verify(text):
    row = json.loads(text, object_pairs_hook=unique)
    check(
        type(row) is dict and row.get("schema") == "sv-activity-view-1", "Export format"
    )
    bank = samples()
    case = row.get("case")
    check(type(case) is str and case in bank, "Unknown case")
    b = row["budget"]
    check(
        type(b) is str and re.fullmatch(r"(?:0|[1-9][0-9]?)(?:\.[0-9]{0,3}[1-9])?", b),
        "Budget grid",
    )
    err = row["error"]
    readout = row["count"]
    check(
        type(err) is int
        and 0 <= err <= 2
        and (readout is None or type(readout) is int),
        "Count types",
    )
    doc = bank[case] | {"regret_budget": b, "counter_error": err}
    advice = verdict(doc)
    answer = verdict(doc, readout)
    expected = {
        "schema": "sv-activity-view-1",
        "physical": False,
        "measurements": 0,
        "case": case,
        "error": err,
        "count": readout,
        "budget": b,
        "source": digest((HERE / "examples.json").read_bytes()),
        "status": answer["status"],
        "eligible": answer["eligible"],
        "events": advice.get("counter", {}).get("events", []),
        "loss_units": int(F(answer["best_guarantee"]["now"]) * SCALE),
        "units_per_fJ": SCALE,
    }
    check(
        json.dumps(row, sort_keys=True) == json.dumps(expected, sort_keys=True),
        "Decision mismatch",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save-pulses", type=Path)
    p.add_argument("--fill", action="store_true")
    p.add_argument("--check", type=Path)
    p.add_argument("--lines", action="store_true")
    opt = p.parse_args()
    if opt.check:
        verify(opt.check.read_text())
        print("Decision verified")
    elif opt.lines:
        n = 0
        for x in sys.stdin:
            verify(x)
            n += 1
        check(n > 0, "Empty replay")
        print("Verified", n, "browser decisions")
    else:
        if opt.save_pulses:
            bundle = load_pulses(opt.save_pulses)
            validate(bundle)
            with SOURCE.open("x") as f:
                f.write(
                    json.dumps(bundle, sort_keys=True, separators=(",", ":")) + "\n"
                )
        formatted = json.dumps(
            contents(json.loads(SOURCE.read_bytes())),
            sort_keys=True,
            separators=(",", ":"),
        )
        check("<" not in formatted and "&" not in formatted, "Unsafe payload")
        page = PAGE.read_text()
        if opt.fill:
            check(
                page.count(OPEN + "{}" + "</script>") == 1,
                "Page has no empty data slot",
            )
            PAGE.write_text(page.replace(OPEN + "{}", OPEN + formatted))
        check(
            PAGE.read_text().split(OPEN)[1].split("</script>")[0] == formatted,
            "Changed page or inputs",
        )
        print(
            "Verified six gaps, twelve cases, ten trace identities and display bounds"
        )
