"""Score the precommitted partial-product policy without refitting it."""

import argparse
import json
import math
import re
import zipfile
from fractions import Fraction as F
from itertools import product
from pathlib import Path

from ..decision import margins, unique
from ..inputs import check, digest
from ..menu import advise
from ..results import BUDGET, dump, write_new
from . import prior, reference

HERE = Path(__file__).resolve().parent
RUNS = HERE / "reference.jsonl"
REPORT = HERE / "results.json"
FORECAST = "a8fb30ad1ff291a97916c90458e52f7a39db33c85378aea51ac2432703536a82"
DECKS = "dfa2761371559e16d75aeb8d5857f3a67d0678eb6c553ca3c382430cb82b26e1"
TARGETS = ("core", "system")
SETUPS = {
    "nominal": ("tt",),
    "slow": ("ss",),
    "fast": ("ff",),
    "across": ("tt", "ss", "ff"),
}


def identity_list():
    return sorted(
        reference.spec_id(c, m, uv, *slot)
        for c, m, uv, slot in product(
            reference.CORNERS, reference.SETTINGS, reference.MASKS, reference.CASES
        )
    )


def validate(row):
    check(
        set(row)
        == {"identity", "ngspice", "points", "readings", "data_sha256", "deck_sha256"},
        "Missing reference fields",
    )
    key = row["identity"]
    check(type(key) is str and key in identity_list(), "Unexpected case")
    check(
        row["ngspice"] == "47"
        and type(row["points"]) is int
        and row["points"] >= (16000 if "gear" in key else 8000),
        "Engine or time coverage",
    )
    check(
        all(
            type(row[k]) is str and re.fullmatch("[0-9a-f]{64}", row[k])
            for k in ("data_sha256", "deck_sha256")
        ),
        "Invalid reference identity",
    )
    check(set(row["readings"]) == set(prior.STYLES), "Wrong choices")
    for name, r in row["readings"].items():
        check(
            set(r) == {"supply_aJ", "excursion_ppm"}
            and set(r["supply_aJ"]) == {"core", "source", "load"},
            "Wrong rail scope",
        )
        for label, pair in r["supply_aJ"].items():
            check(
                type(pair) is list
                and len(pair) == 2
                and all(type(v) in (int, float) and math.isfinite(v) for v in pair),
                "Invalid rail value",
            )
            check(
                abs(pair[0] - pair[1]) <= max(2.00002, 0.002 * abs(pair[0]) + 0.00002),
                "Unqualified meter",
            )
            check(
                label == "load" or min(pair) > 0, "Negative energy in the active cone"
            )
        swing = r["excursion_ppm"]
        check(
            set(swing) == set("wy" if name == "majority" else "gpjy")
            and all(type(v) is int and abs(v) <= 2000000 for v in swing.values()),
            "Excursion fields",
        )
    return key


def inventory(rows):
    table = {}
    for row in rows:
        key = validate(row)
        check(key not in table, "Duplicate simulation")
        table[key] = row
    check(sorted(table) == identity_list(), "All 240 cases required")
    deck = {tag: r["deck_sha256"] for tag, r in table.items()}
    check(
        digest(json.dumps(deck, sort_keys=True).encode()) == DECKS,
        "Different reference deck",
    )
    check(
        len({r["data_sha256"] for r in table.values()}) == len(table), "Repeated grid"
    )
    return table


def ingest(source):
    # No extraction of paths or execution of files from the artifact.
    wanted = {key + ".json" for key in identity_list()}
    if source.is_dir():
        check({p.name for p in source.glob("*.json")} == wanted, "Reference membership")
        data = [(p.name, p.read_bytes()) for p in source.glob("*.json")]
    elif source.suffix == ".zip":
        with zipfile.ZipFile(source) as archive:
            group = [
                item
                for item in archive.infolist()
                if item.filename.endswith(".json")
                and Path(item.filename).parent.name == "reference"
            ]
            check(
                len(group) == len(wanted)
                and {Path(x.filename).name for x in group} == wanted
                and all(x.file_size <= 8000 for x in group),
                "Unexpected compressed reference",
            )
            data = [(Path(item.filename).name, archive.read(item)) for item in group]
    else:
        return inventory(
            json.loads(t, object_pairs_hook=unique)
            for t in source.read_text().splitlines()
        )
    rows = []
    for name, raw in data:
        row = json.loads(raw, object_pairs_hook=unique)
        check(row["identity"] + ".json" == name, "File name mismatch")
        rows.append(row)
    return inventory(rows)


def encode(rows):
    return "".join(
        json.dumps(rows[k], sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
        for k in sorted(rows)
    )


def costs(records, gap, options, scope, corners):
    check(scope in TARGETS, "Unknown energy boundary")
    labels = ("core",) if scope == "core" else ("core", "source", "load")
    d = {}
    for corner in corners:
        for method, j in product(reference.SETTINGS, range(2)):
            setting = f"{corner}/{method}/{('raw', 'native')[j]}"
            t = d[setting] = {k: {} for k in options}
            for w in prior.WORDS:
                ta, tb = int(w[2]) * int(gap), int(w[3]) * int(gap)
                group = reference.spec_id(corner, method, w[:2], ta, tb)
                trial = records[group]["readings"]
                for name in options:
                    e = trial[name]["supply_aJ"]
                    t[name][w] = sum(F(str(e[port][j])) for port in labels) / 1000
    return d


def prices(cases, row):
    total = sum(row.values())
    return {
        setting: {
            k: sum(energy[s] * n for s, n in row.items()) / total
            for k, energy in c.items()
        }
        for setting, c in sorted(cases.items())
    }


def incurred(worlds, selected):
    """Maximum cost versus the best arm in the SAME scenario and table."""
    return max(
        (v[k] - min(v.values()), scenario, k)
        for scenario, v in worlds.items()
        for k in selected
    )


def judge(cases, rows, policy, model):
    h = margins(rows[0])
    check(all(margins(x) == h for x in rows), "Claims combine distinct summaries")
    check(prior.reduce_policy(h, model) == policy, "Not a sealed decision")
    reference_action = advise(h, cases, BUDGET, 1)
    max_loss = F(0)
    max_fixed = F(0)
    witnesses = []
    for row in rows:
        frame = prices(cases, row)
        choices = prior.selected(h, model, policy, row)
        loss, scenario, chosen = incurred(frame, choices)
        no_read, _, _ = incurred(frame, [policy["fixed"]])
        max_loss = max(max_loss, loss)
        max_fixed = max(max_fixed, no_read)
        witnesses.append(
            {
                "choices": choices,
                "cost_fJ": str(loss),
                "fixed_loss_fJ": str(no_read),
                "scenario": scenario,
                "chosen": chosen,
                "best": sorted(
                    k
                    for k, v in frame[scenario].items()
                    if v == min(frame[scenario].values())
                ),
            }
        )
    return {
        "status": reference_action["status"],
        "eligible": reference_action["eligible"],
        "fixed_bound": reference_action["best_guarantee"]["now"],
        "policy_loss_fJ": str(max_loss),
        "fixed_policy_loss_fJ": str(max_fixed),
        "passed": max_loss <= BUDGET,
        "needs_count": policy["status"] == "count",
        "unnecessary_count": policy["status"] == "count"
        and reference_action["status"] == "decisive",
        "false_clear": policy["status"] == "decisive" and max_loss > BUDGET,
        "observations": witnesses,
    }


def audit_reference(records):
    check(digest(prior.FORECAST_FILE.read_bytes()) == FORECAST, "Different forecast")
    models = prior.locked()
    doc = json.loads(prior.FORECAST_FILE.read_bytes(), object_pairs_hook=unique)
    all_scores = {}
    balanced = [prior.balance(i) for i in (0, 1)]
    h = margins(balanced[0])
    for gap, method, menu, model in prior.scenarios(models):
        seal = doc["balanced_policies"][f"{gap}/{menu}/{method}"]
        policy = prior.reduce_policy(h, model)
        check(
            policy
            | {"choices": [prior.selected(h, model, policy, row) for row in balanced]}
            == seal,
            "Policy not frozen",
        )
        options = list(model)
        for scope in TARGETS:
            for setup, corners in SETUPS.items():
                if (scope, setup) != ("core", "nominal") and method != "schematic":
                    continue
                outcomes = costs(records, gap, options, scope, corners)
                judge_report = judge(outcomes, balanced, policy, model)
                all_scores[f"{scope}/{setup}/{gap}/{menu}/{method}"] = judge_report
    auxiliary = {}
    for title, rows in prior.frame():
        if title == "balanced":
            continue
        col = title.split("_")[-1]
        check(
            doc["projected_columns"][col]["histogram"] == rows[0],
            "Different workload projection",
        )
        for gap in models:
            for menu, options in prior.SCOPES.items():
                model = {k: models[gap]["schematic"][k] for k in options}
                cases = costs(records, gap, options, "core", ("tt",))
                policy = prior.reduce_policy(margins(rows[0]), model)
                verdict = judge(cases, rows, policy, model)
                auxiliary[f"{title}/{gap}/{menu}"] = {
                    k: verdict[k]
                    for k in ("status", "passed", "policy_loss_fJ", "false_clear")
                }
    raw = encode(records).encode()
    return {
        "schema": "sv-transfer-adjudication-1",
        "physical": False,
        "measurements": 0,
        "evidence": "sky130_transistor_simulations",
        "enrollment": len(records),
        "forecast_sha256": FORECAST,
        "decks_sha256": DECKS,
        "simulations_sha256": digest(raw),
        "scores": all_scores,
        "diagnostic": auxiliary,
    }


def compare(first, second):
    maximum = 0
    for k in first:
        x, y = first[k], second[k]
        for name in prior.STYLES:
            a, b = (row["readings"][name] for row in (x, y))
            for rail in ("core", "load", "source"):
                delta = max(
                    abs(m - n)
                    for m, n in zip(
                        a["supply_aJ"][rail], b["supply_aJ"][rail], strict=True
                    )
                )
                check(delta <= 1, ("Rail discrepancy over 1 aJ", k, name, rail, delta))
                maximum = max(maximum, delta)
            check(
                all(
                    abs(v - b["excursion_ppm"][sig]) <= 1000
                    for sig, v in a["excursion_ppm"].items()
                ),
                "Excursion discrepancy over 0.001 V/V",
            )
    return maximum


def show(report):
    for k, obj in report["scores"].items():
        if k.startswith("core/nominal") and k.endswith("schematic"):
            print(
                k,
                obj["status"],
                obj["eligible"],
                float(F(obj["policy_loss_fJ"])),
                obj["passed"],
            )
    print("No physical measurements.", report["enrollment"], "simulated decks.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--archive", type=Path, help="Package a complete simulation run once"
    )
    ap.add_argument("--new", type=Path, help="Independently compare a new run")
    args = ap.parse_args()
    if args.archive:
        registered = ingest(args.archive)
        score = audit_reference(registered)
        write_new(RUNS, encode(registered))
        write_new(REPORT, dump(score))
    reference_data = ingest(RUNS)
    check(encode(reference_data) == RUNS.read_text(), "Changed table encoding")
    decision = audit_reference(reference_data)
    check(dump(decision) == REPORT.read_text(), "Changed adjudication")
    if args.new:
        copy = ingest(args.new)
        residual = compare(reference_data, copy)
        other = audit_reference(copy)
        for field in ("scores", "diagnostic"):
            check(decision[field].keys() == other[field].keys(), "Changed score keys")
            for k, v in decision[field].items():
                check(
                    all(
                        other[field][k][s] == v[s]
                        for s in ("status", "passed", "false_clear")
                    ),
                    ("Changed decision", k),
                )
        print("Maximum rail error (aJ)", residual)
    show(decision)
