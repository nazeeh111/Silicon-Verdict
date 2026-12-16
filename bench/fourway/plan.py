"""Bind the event order and both prediction endpoints to an immutable plan."""

from pathlib import Path

from firmware import fourway as fw
from firmware import one_tile

from ..feedback import protocol
from ..model import digest, dumps, loads, names, require, sha
from . import catalog

SETTINGS = protocol.SETTINGS + " selected"
EXAMPLE = "offline_fixture"
EXPERIMENT = "operator_declaration"
FILES = ("integrated.gds", "interface.txt", "timing.rpt", "calibration.txt")
ENDPOINTS = ("bit", "byte")
MARK = 50000


def profile(config):
    names(config, SETTINGS)
    mode = config["layout"]
    require(mode in catalog.LAYOUTS, "unknown layout")
    menu = catalog.read()
    ids = config["selected"]
    require(
        type(ids) is list
        and ids
        and all(type(x) is str and x in menu["vectors"] for x in ids)
        and sorted(set(ids)) == ids,
        "select distinct sorted probes",
    )
    arms = {i: menu["vectors"][i] for i in ids}
    protocol.validate_conditions(config, len(arms))
    extra = 5 if config["calibration"]["energy"] else 0
    require(
        (len(config["sweep_ps"]) + extra) * config["repeats"] * len(ids) <= 100000,
        "maximum campaign size",
    )
    return {**menu["layouts"][mode], "arms": arms}


def binding(config, procedure, folder):
    meta = profile(config)
    require(type(procedure) is bytes and procedure.strip(), "empty procedure")
    checks = {}
    for name in FILES:
        file = folder / name
        require(
            file.is_file() and not file.is_symlink() and file.stat().st_size > 0,
            "missing integration file " + name,
        )
        checks[name] = sha(file)
    require(
        not folder.is_symlink()
        and len(set(checks.values())) == len(FILES)
        and checks["integrated.gds"]
        not in {r["gds"] for r in catalog.read()["layouts"].values()},
        "final integrated evidence required",
    )
    return {
        "macro": meta["gds"],
        "netlist": meta["netlist"],
        "catalog": catalog.KEY,
        "procedure": digest(procedure),
        "config": config,
        "files": checks,
        "endpoints": list(ENDPOINTS),
        "min_gap_fs": MARK,
    }


def check_order(mode, config, record):
    names(record, "pick corners")
    pick = record["pick"]
    require(pick in catalog.NAMES, "unknown choice")
    estimates = record["corners"]
    names(estimates, "ff tt ss")
    leads = []
    clearance = []
    for row in estimates.values():
        names(row, "control_fs lanes_fs")
        data, control = row["lanes_fs"], row["control_fs"]
        require(
            type(data) is list
            and len(data) == 8
            and all(type(x) is int and x > 0 for x in [*data, control]),
            "eight unrounded lane periods and reference maximum required",
        )
        costs = {
            method: max(
                data[j] for j, owner in enumerate(fw.POSITIONS[mode]) if owner == i
            )
            for i, method in enumerate(catalog.NAMES)
        }
        ceiling = max(control, 1000 * config["calibration"]["min_period_ps"])
        leads.append(min(v for m, v in costs.items() if m != pick) - costs[pick])
        clearance.extend(v - ceiling for v in costs.values())
    # A choice refers to both active copies succeeding. The entire bank of
    # monitors and the external generator can censor the first usable pass.
    threshold = max(MARK, 2000 * config["calibration"]["tolerance_ps"])
    return {
        "pick": pick,
        "lead_fs": min(leads),
        "above_controls_fs": min(clearance),
        "requirement_fs": threshold,
        "passed": min(*leads, *clearance) > threshold,
    }


def integration(config, procedure, folder):
    spec = binding(config, procedure, folder)
    path = folder / "predictions.json"
    require(path.is_file() and not path.is_symlink(), "predictions missing")
    record = loads(path.read_bytes())
    names(record, "basis choices")
    require(dumps(record["basis"]) == dumps(spec), "different prediction basis")
    pred = record["choices"]
    require(
        type(pred) is dict and set(pred) == set(config["selected"]),
        "all cases required",
    )
    screens = {}
    for tag, endpoint in pred.items():
        names(endpoint, "bit byte")
        screens[tag] = {
            k: check_order(config["layout"], config, endpoint[k]) for k in ENDPOINTS
        }
    return {"basis": spec, "prediction": sha(path), "choices": pred, "screens": screens}


def sources():
    root = Path(__file__).resolve().parent
    files = [Path(t.__file__) for t in (fw, one_tile, catalog, protocol)]
    files.extend(
        root / name
        for name in (
            "plan.py",
            "capture.py",
            "analysis.py",
            "../recording.py",
            "../trace.py",
            "../model.py",
            "../feedback/acquire.py",
            "../../firmware/feedback.py",
        )
    )
    return {
        str(file.resolve().relative_to(root.parents[1])): sha(file) for file in files
    }


def build(config, procedure, folder=None):
    ledger = profile(config)
    require(type(procedure) is bytes and procedure.strip(), "empty procedure")
    reviews = integration(config, procedure, folder) if folder is not None else None
    return {
        **config,
        "schema": "sv-one-tile-plan-1",
        "profile": ledger,
        "exposure": reviews,
        "procedure": digest(procedure),
        "source": EXPERIMENT if reviews else EXAMPLE,
        "catalog": catalog.KEY,
        "sources": sources(),
        "authorizes_operation": False,
    }


def resolve(lock, procedure, pin):
    require(
        not lock.is_symlink() and not procedure.is_symlink(), "regular files required"
    )
    original = lock.read_bytes()
    require(type(pin) is str and digest(original) == pin, "wrong published plan")
    f = loads(original)
    names(
        f,
        SETTINGS
        + " schema profile exposure procedure source catalog sources authorizes_operation",
    )
    cfg = {k: f[k] for k in SETTINGS.split()}
    folder = None if f["exposure"] is None else lock.parent / "integration"
    require(
        dumps(f) == dumps(build(cfg, procedure.read_bytes(), folder)),
        "changed study input",
    )
    return f


def sequence(f):
    ref = f["calibration"]["reference_ps"]
    guard = f["guard_ps"]
    yield ["before", None, 0, ref]
    for k in f["selected"]:
        yield ["guard", k, 0, guard]

    def order(item):
        return digest(dumps([f["seed"], item]).encode())

    for rep in range(f["repeats"]):
        block = [["sample", k, rep, p] for k in f["selected"] for p in f["sweep_ps"]]
        if f["calibration"]["energy"] is not None:
            block.extend(["rail", k, rep, guard] for k in f["selected"])
        for entry in sorted(block, key=order):
            if entry[0] == "rail":
                yield from sorted(
                    ([kind, *entry[1:]] for kind in ("idle", *catalog.NAMES)), key=order
                )
            else:
                yield entry
    for k in reversed(f["selected"]):
        yield ["guard", k, 1, guard]
    yield ["after", None, 0, ref]


def inputs(f, event):
    kind, k, _, _ = event
    return f["profile"]["arms"][k], (
        {
            "guard": 15,
            "sample": 15,
            "idle": 0,
            **{method: 1 << i for i, method in enumerate(catalog.NAMES)},
        }
    )[kind]


def metadata(f, pin):
    return {
        "schema": "sv-one-tile-events-1",
        "plan": pin,
        "source": f["source"],
        "layout": f["layout"],
        "device": f["device_id"],
        "run": f["run_id"],
        "lab": f["lab_id"],
        "lot": f["lot_id"],
        "condition": f["condition_id"],
        "origin_verified": False,
        "authorized": False,
        "eligible_for_training": False,
    }
