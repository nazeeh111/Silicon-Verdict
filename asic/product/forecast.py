"""Freeze the linked pair forecasts before the first integrated layout."""

import argparse
import gzip
import json
from itertools import combinations

from benchmark.product import evidence, rank
from benchmark.product.sources import DATA, dump, need, put, sha

from . import coverage, device, preflight, stage

OUTPUT = coverage.OUTPUT / "integrated-forecast.json"
ACTIVATION = "67e41e581364329551ecc7712db7e56fcfc40c4fada9c5dc8c28f8f59d285b6c"
FALLBACK = None
PIN = "69815dc975099b7f47f9fbdf02156616d5779a61b1bfc2b81a967b9a2617ec55"


def unit_pair(a, b, table):
    first, second = table[a], table[b]
    sign = rank.order(first, second)
    gap = first - second if sign is not None else None
    return {
        "first": first,
        "second": second,
        "difference": gap,
        "decision": {-1: "first", 1: "second", 0: "tie", None: "unresolved"}[sign],
    }


def predictions(prior, later):
    choices = {role: prior["choices"][role] for role in device.NAMES}
    labels = list(choices.values())
    need(len(set(labels)) == 3, "three distinct implementations")
    table = {k: {m: prior["forecasts"][m][k] for m in labels} for k in rank.PREDICT}
    for key, row in later["times_fs"].items():
        table[key + "_fs"] = {m: row[m] for m in labels}
    pairs = {}
    for a, b in combinations(labels, 2):
        pair = a + "/" + b
        pairs[pair] = {k: unit_pair(a, b, row) for k, row in table.items()}
    return {
        "choices": choices,
        "predictions": pairs,
        "primary_estimator": "worse_tt_fs",
        "tie_rule": "exact",
        "sensitivity_radius_fs": 25000,
        "primary_endpoint": "worse_each_copy_data_to_own_state_typical",
        "assignment": [labels[i] for i in device.ORDER],
    }


def projects(fetch=False):
    # Each checkout carries a verified copy of the source. Independent
    # reconstruction from the original screened gate archives is optional.
    preflight.replay()
    text = json.loads(gzip.decompress(preflight.BUNDLE.read_bytes()))["src/project.v"]
    result = {mode: stage.assemble(mode, text) for mode in stage.TARGETS}
    hashes = {
        mode: {k: sha(v) for k, v in files.items()} for mode, files in result.items()
    }
    need(
        hashes == json.loads(stage.BIND.read_bytes())["files"],
        "inconsistent staged sources",
    )
    if fetch:
        need(stage.inspect(True) == result, "independent screen archive mismatch")
    return result


def issue_book():
    prior = evidence.prior()
    result = evidence.report()
    isolated = DATA / "outcome.json"
    need(
        result["before"] == device.LOCK
        and sha((device.BASE / "activation.md").read_bytes()) == ACTIVATION
        and sha((device.BASE / "plan.md").read_bytes()) == coverage.PLAN
        and sha((device.BASE / "protocol.md").read_bytes()) == device.PROTOCOL,
        "experiment changed",
    )
    return {
        "schema": "sv-masked-forecast-1",
        "physical": False,
        "approved": False,
        "plan": coverage.PLAN,
        "protocol": device.PROTOCOL,
        "analysis": ACTIVATION,
        "selected": device.LOCK,
        "placement": sha(isolated.read_bytes()),
        "qualification": sha(preflight.REPORT.read_bytes()),
        "controller": sha(device.BINDING.read_bytes()),
        "designs": sha(stage.BIND.read_bytes()),
        **predictions(prior, result),
    }


def check(write=False, fetch=False):
    jobs = projects(fetch)
    record = issue_book()
    b = dump(record)
    if write:
        put(OUTPUT, b)
    need(
        OUTPUT.read_bytes() == b and (sha(b) == PIN or (write and PIN is None)),
        "unbound or altered forecast",
    )
    return record, jobs


def allowed(mode):
    need(mode in stage.TARGETS, "unexpected option")
    if mode == "maskwide":
        failure = coverage.OUTPUT / "fit-failure.json"
        need(
            FALLBACK and sha(failure.read_bytes()) == FALLBACK,
            "wide option requires failed fit evidence",
        )
        row = json.loads(failure.read_bytes())
        need(
            row["project"] == "mask"
            and row["condition"] == "failed_fit"
            and row["forecast"] == PIN
            and row["result"] == "failure",
            "invalid wide option",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    action = p.add_mutually_exclusive_group()
    action.add_argument("--issue", action="store_true")
    action.add_argument("--stage", choices=stage.TARGETS)
    args = p.parse_args()
    if args.stage:
        allowed(args.stage)
    row, jobs = check(args.issue, args.fetch)
    print("DISCLOSED", sha(OUTPUT.read_bytes()))
    for k, metrics in row["predictions"].items():
        print(k, metrics["mapped_fs"], metrics["worse_tt_fs"])
    if args.stage:
        print(device.emit(device.BUILD / args.stage, jobs[args.stage]))
