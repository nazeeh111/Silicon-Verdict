"""Freeze a single family, device, environment and final integration before testing."""

from pathlib import Path

from firmware import mixed, stopped

from ..feedback import protocol
from ..model import digest, dumps, loads, names, require, sha
from . import catalog

SETTINGS = protocol.SETTINGS + " selected"
EXAMPLE = "offline_fixture"
EXPERIMENT = "operator_declaration"
FILES = ("integrated.gds", "interface.txt", "timing.rpt", "calibration.txt")
ENDPOINT = "held_both_functions_second_target_bit"
THRESHOLD_FS = 50_000


def profile(config):
    names(config, SETTINGS)
    menu = catalog.read(config["layout"])
    ids = config["selected"]
    require(
        type(ids) is list
        and ids
        and all(type(k) is str and k in menu["vectors"] for k in ids)
        and sorted(set(ids)) == ids,
        "select sorted, distinct, registered tests",
    )
    cases = {k: menu["vectors"][k] for k in ids}
    require(
        len({v["family"] for v in cases.values()}) == 1,
        "separate period grid per family",
    )
    protocol.validate_conditions(config, len(cases))
    if config["calibration"]["energy"] is not None:
        require(
            (3 + len(config["sweep_ps"])) * config["repeats"] * len(cases) <= 100_000,
            "too many test and power events",
        )
    return {"arms": cases, "gds": menu["gds"], "netlist": menu["netlist"]}


def screen(case, declaration, cfg):
    """Conservative separation for both positional comparisons at every corner."""
    names(declaration, "winner corners")
    methods = case["methods"]
    require(declaration["winner"] in methods, "unknown predicted method")
    pick = methods.index(declaration["winner"])
    corners = declaration["corners"]
    names(corners, "ff tt ss")
    separation, clearance = [], []
    for corner in corners.values():
        names(corner, "control_fs lanes_fs")
        t = corner["lanes_fs"]
        ceiling = corner["control_fs"]
        require(
            type(t) is list
            and len(t) == 4
            and all(type(u) is int and u > 0 for u in [*t, ceiling]),
            "four positive required periods and control limit, in fs",
        )
        ceiling = max(ceiling, 1000 * cfg["calibration"]["min_period_ps"])
        for j in (0, 1):
            winner, other = t[2 * pick + j], t[2 * (1 - pick) + j]
            separation.append(other - winner)
            clearance.append(winner - ceiling)
    return {
        "winner": pick,
        "min_lead_fs": min(separation),
        "min_clearance_fs": min(clearance),
        "passed": min(*separation, *clearance) > THRESHOLD_FS,
    }


def binding(config, folder):
    """The preimage, excluding predictions. Bind to actual local files, never just IDs."""
    menu = profile(config)
    manifest = {}
    for file in FILES:
        p = folder / file
        require(
            p.is_file() and not p.is_symlink() and p.stat().st_size > 0,
            "missing integration record",
        )
        manifest[file] = sha(p)
    require(
        len(set(manifest.values())) == len(FILES)
        and manifest["integrated.gds"] != menu["gds"],
        "expected distinct integration records and the final die",
    )
    return {
        "macro": menu["gds"],
        "catalog": catalog.KEY,
        "endpoint": ENDPOINT,
        "config": config,
        "files": manifest,
        "screen_fs": THRESHOLD_FS,
    }


def integration(config, folder):
    header = binding(config, folder)
    src = folder / "predictions.json"
    require(src.is_file() and not src.is_symlink(), "missing predictions")
    raw = src.read_bytes()
    d = loads(raw)
    names(d, "basis comparisons")
    require(dumps(d["basis"]) == dumps(header), "prediction for different run or files")
    rows = d["comparisons"]
    arms = profile(config)["arms"]
    require(
        type(rows) is dict and rows.keys() == arms.keys(), "missing or extra comparison"
    )
    checked = {k: screen(v, rows[k], config) for k, v in arms.items()}
    return {
        "files": header["files"],
        "prediction_hash": digest(raw),
        "comparisons": rows,
        "screens": checked,
    }


def sources():
    files = [Path(x.__file__) for x in (mixed, stopped, protocol, catalog)]
    root = Path(__file__).resolve().parent
    files.extend(
        root / name
        for name in (
            "model.py",
            "plan.py",
            "reader.py",
            "analysis.py",
            "../recording.py",
            "../trace.py",
            "../model.py",
        )
    )
    return {str(p.resolve().relative_to(root.parents[1])): sha(p) for p in files}


def build(config, procedure, folder=None):
    ledger = profile(config)
    require(type(procedure) is bytes and procedure.strip(), "missing procedure")
    hardware = integration(config, folder) if folder is not None else None
    return dict(
        config,
        profile=ledger,
        exposure=hardware,
        source=EXAMPLE if hardware is None else EXPERIMENT,
        schema="sv-dual-plan-1",
        catalog=catalog.KEY,
        procedure=digest(procedure),
        authorizes_operation=False,
        sources=sources(),
        endpoint=ENDPOINT,
    )


def resolve(lock, procedure, pin):
    raw = lock.read_bytes()
    require(type(pin) is str and digest(raw) == pin, "wrong public plan digest")
    f = loads(raw)
    names(
        f,
        SETTINGS
        + " profile exposure source schema catalog procedure authorizes_operation sources endpoint",
    )
    cfg = {k: f[k] for k in SETTINGS.split()}
    folder = None if f["exposure"] is None else lock.parent / "integration"
    require(
        dumps(build(cfg, procedure.read_bytes(), folder)) == dumps(f),
        "different inputs, software or prediction",
    )
    return f


def sequence(f):
    refs, guard = f["calibration"]["reference_ps"], f["guard_ps"]
    ids = f["selected"]
    yield ["before", None, 0, refs]
    for tag in ids:
        yield ["guard", tag, 0, guard]

    def key(row):
        return digest(dumps([f["seed"], row]).encode())

    for rep in range(f["repeats"]):
        blocks = [["sample", tag, rep, p] for tag in ids for p in f["sweep_ps"]]
        if f["calibration"]["energy"] is not None:
            blocks.extend(["rail", tag, rep, guard] for tag in ids)
        for block in sorted(blocks, key=key):
            if block[0] == "rail":
                yield from sorted(
                    ([op, *block[1:]] for op in ("idle", "first", "second")), key=key
                )
            else:
                yield block
    for tag in reversed(ids):
        yield ["guard", tag, 1, guard]
    yield ["after", None, 0, refs]


def inputs(f, event):
    kind, tag, _, _ = event
    arm = f["profile"]["arms"][tag]
    shift = 0 if arm["family"] == "product" else 2
    enabled = {
        "sample": 15,
        "guard": 15,
        "first": 1 << shift,
        "second": 2 << shift,
        "idle": 0,
    }[kind]
    return arm, enabled


def metadata(f, pin):
    return {
        "schema": "sv-dual-events-1",
        "plan": pin,
        "endpoint": f["endpoint"],
        "source": f["source"],
        "layout": f["layout"],
        "family": f["profile"]["arms"][f["selected"][0]]["family"],
        "run": f["run_id"],
        "device": f["device_id"],
        "lab": f["lab_id"],
        "lot": f["lot_id"],
        "condition": f["condition_id"],
        "origin_verified": False,
        "authorized": False,
        "eligible_for_training": False,
    }
