"""Compare pulse-selection decisions keeping control failures in the denominator."""

import argparse
from itertools import permutations

from manufacturing.records import formatted, require

from ..capture import assess as original
from . import protocol as p
from . import records

TARGET = p.HERE / "results.json"


def compare(case, c, method, traces):
    assignment = case["corner"][c]
    choices = {
        "wide": "wide",
        "initial": "initial",
        "center": method,
        "fine": method + "-fine",
    }
    obs = {name: traces[key] for name, key in choices.items() if key in traces}
    graded = original.eligible(case, c, obs)
    correct = 0
    category = "unqualified"
    if graded["eligible"]:
        actual = graded["bits"]
        require(
            len(actual) == 4 and all(type(x) is int and x in (0, 1) for x in actual),
            "invalid readout",
        )
        correct = sum(graded["matches"]["target"])
        if correct == 4:
            category = "target"
        elif actual[0] != actual[1] or actual[2] != actual[3]:
            category = "split"
        elif correct == 0:
            category = "reverse"
        else:
            category = "new" if actual[0] == case["new"] else "old"
    return {
        **graded,
        "correct_bits": correct,
        "success": correct == 4,
        "category": category,
        "prediction": assignment["conditions"][method],
        "target": assignment["bits"]["target"],
        "controls_and_probe": obs,
    }


def aggregate(scores):
    reports = {}
    for name, choices in scores.items():
        successes = [k for k, v in choices.items() if v["success"]]
        reports[name] = {
            "cells_of_6": len(successes),
            "correct_bits_of_24": sum(t["correct_bits"] for t in choices.values()),
            "eligible_of_6": sum(t["eligible"] for t in choices.values()),
            "across_corners_of_2": sum(
                all(key + "/" + c in successes for c in p.VIEWS) for key in p.STIMULI
            ),
            "splits": sum(t["category"] == "split" for t in choices.values()),
            "protected_of_6": sum(
                not t["prediction"]["failed"] for t in choices.values()
            ),
            "lost_control_guards": [
                k
                for k, t in choices.items()
                if any("control" in f for f in t["prediction"]["failed"])
            ],
            "successful": successes,
        }
    changes = {}
    for method, other in permutations(p.POLICIES, 2):
        table = {"win": [], "both": [], "neither": [], "loss": []}
        for k in scores[method]:
            a, b = [scores[n][k]["success"] for n in (method, other)]
            outcome = (
                ("both" if a else "neither") if a == b else ("win" if a else "loss")
            )
            table[outcome].append(k)
        changes[method + "-" + other] = table
    return {"summary": reports, "paired": changes}


def score(traces, registry):
    require(
        traces.keys() <= records.launches().keys()
        and all(set(t) == set(p.STIMULI) for t in traces.values()),
        "unregistered capture",
    )
    scores = {k: {} for k in p.POLICIES}
    for key, case in registry["cases"].items():
        for c in p.VIEWS:
            current = {
                mode: traces[c + "/" + mode][key]
                for mode in p.CONDITIONS
                if c + "/" + mode in traces
            }
            for name in p.POLICIES:
                scores[name][key + "/" + c] = compare(case, c, name, current)
    require(all(len(cells) == 6 for cells in scores.values()), "incomplete population")
    return {
        "plan": p.PLAN,
        "source": p.LOCK,
        "runs": records.JOBS,
        "records": records.INDEX,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "complete": len(traces) == 24,
        "evidence": "reduced_circuit_simulation",
        "cases": scores,
        "scores": aggregate(scores) if len(traces) == 24 else None,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for s in ("write", "fetch", "raw"):
        cli.add_argument("--" + s, action="store_true")
    args = cli.parse_args()
    require(not args.write or args.raw or args.fetch, "missing raw waveforms")
    report = score(records.replay(args.raw, args.fetch), p.fixed())
    if args.write:
        with TARGET.open("xb") as f:
            f.write(formatted(report))
    require(formatted(report) == TARGET.read_bytes(), "inconsistent outcomes")
    print(report["scores"]["summary"])
