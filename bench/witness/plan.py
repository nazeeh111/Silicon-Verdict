"""Separate registration for the private-control five-probe experiment.

Plans for the original broadcast procedure cannot be replayed as these runs.
The recorded integration must carry its own timing estimates and controls.
"""

from itertools import pairwise
from pathlib import Path

from firmware import fourway

from ..fourpair import roster
from ..fourway import catalog
from ..fourway import plan as base
from ..model import digest, dumps, loads, names, require, sha

HOME = Path(__file__).resolve().parent
ROOT = HOME.parents[1]
PROOF = ROOT / "asic/controlpreload/records/proof.json"
PIN = "b93355ab97733f5fc71177588984651123c2501dabc94fdb944fd108a34829c9"
POLICY = "address-3-value-1"
VIEWS = ("ff", "tt", "ss")
ENDPOINTS = ("bit", "byte")
sequence = base.sequence
inputs = base.inputs
EXAMPLE = base.EXAMPLE
EXPERIMENT = base.EXPERIMENT


def probes():
    require(sha(PROOF) == PIN, "unknown menu provenance")
    result = loads(PROOF.read_bytes())["results"]["private/order"]["levels"]["robust"]
    tags = result["minimum"]
    require(
        len(tags) == 5
        and tags == sorted(set(tags))
        and result["control_margin_fs"] > 50000,
        "invalid witness",
    )
    return tags


def sources():
    extra = [
        "bench/fourpair/" + k + ".py"
        for k in ("roster", "evidence", "decision", "independent", "ranks")
    ]
    extra.extend(
        "bench/witness/" + k + ".py" for k in ("plan", "capture", "score", "cohort")
    )
    return {**base.sources(), **{k: sha(ROOT / k) for k in extra}}


def basis(config, procedure, folder):
    require(config["selected"] == probes(), "all five probes required")
    return {
        **base.binding(config, procedure, folder),
        "schema": "sv-witness-basis-1",
        "monitor_policy": POLICY,
        "probe_source_sha256": PIN,
        "reader": sources(),
    }


def screen(config, choice):
    """Use unrounded femtoseconds, the whole sweep and separate copies."""
    names(choice, "order costs")
    order = choice["order"]
    require(
        type(order) is list and sorted(order) == sorted(catalog.NAMES),
        "strict method permutation",
    )
    costs = choice["costs"]
    require(
        type(costs) is dict and set(costs) == set(config["selected"]), "missing probe"
    )
    for views in costs.values():
        names(views, "ff tt ss")
    calibration = config["calibration"]
    threshold = max(base.MARK, 2000 * calibration["tolerance_ps"])
    slots = fourway.POSITIONS[config["layout"]]
    details = {}
    for v in VIEWS:
        lanes = [0] * 8
        ceiling = 1000 * calibration["min_period_ps"]
        for key in config["selected"]:
            item = costs[key][v]
            names(item, "control_fs lanes_fs")
            values = item["lanes_fs"]
            require(
                type(values) is list
                and len(values) == 8
                and all(
                    type(n) is int and n > 0 for n in [item["control_fs"], *values]
                ),
                "invalid endpoint costs",
            )
            lanes = [max(a, b) for a, b in zip(lanes, values, strict=True)]
            ceiling = max(ceiling, item["control_fs"])
        methods = {
            name: max(x for x, j in zip(lanes, slots, strict=True) if i == j)
            for i, name in enumerate(catalog.NAMES)
        }
        required = min(methods[b] - methods[a] for a, b in pairwise(order))
        guard = min(lanes) - ceiling
        inside = 1000 * (min(config["sweep_ps"]) + calibration["tolerance_ps"]) < min(
            lanes
        ) and 1000 * (max(config["sweep_ps"]) - calibration["tolerance_ps"]) > max(
            lanes
        )
        details[v] = {
            "lanes_fs": lanes,
            "methods_fs": methods,
            "reference_fs": ceiling,
            "order_gap_fs": required,
            "clearance_fs": guard,
            "inside_sweep": inside,
            "passed": min(required, guard) > threshold and inside,
        }
    return {
        "order": order,
        "pick": order[0],
        "threshold_fs": threshold,
        "passed": all(d["passed"] for d in details.values()),
        "corners": details,
    }


def build(config, procedure, folder=None):
    profile = base.profile(config)
    require(config["selected"] == probes(), "five-probe population")
    require(type(procedure) is bytes and procedure.strip(), "missing procedure")
    exposure = None
    if folder is not None:
        expected = basis(config, procedure, folder)
        target = roster.regular(folder / "predictions.json")
        doc = loads(target.read_bytes())
        names(doc, "basis choices")
        require(dumps(doc["basis"]) == dumps(expected), "different integration binding")
        choices = doc["choices"]
        names(choices, "bit byte")
        exposure = {
            "basis": expected,
            "choices": choices,
            "prediction": sha(target),
            "screens": {k: screen(config, choices[k]) for k in ENDPOINTS},
        }
    return {
        **config,
        "schema": "sv-witness-plan-1",
        "profile": profile,
        "catalog": catalog.KEY,
        "policy": POLICY,
        "witness": PIN,
        "exposure": exposure,
        "authorizes_operation": False,
        "source": EXPERIMENT if exposure else EXAMPLE,
        "sources": sources(),
        "procedure": digest(procedure),
    }


def resolve(lock, procedure, pin):
    doc = roster.pinned(lock, pin)
    config = {k: doc[k] for k in base.SETTINGS.split()}
    directory = (
        None
        if doc["exposure"] is None
        else roster.directory(lock.parent / "integration")
    )
    rebuilt = build(config, roster.regular(procedure).read_bytes(), directory)
    require(dumps(doc) == dumps(rebuilt), "different reader, settings or registration")
    return doc


def metadata(f, pin):
    return {
        **base.metadata(f, pin),
        "schema": "sv-witness-events-1",
        "policy": POLICY,
        "witness": PIN,
    }
