"""Bind a rectangular inventory of dies, conditions and one-tile assignments."""

from collections import defaultdict
from itertools import combinations
from pathlib import Path

from ..fourway import catalog, plan
from ..model import digest, dumps, label, loads, require, sha
from ..recording import line

LAYOUTS = catalog.LAYOUTS
ENV = ("voltage_mv", "temperature_c", "tolerance_mv", "tolerance_c")
DESIGN = ("catalog", "procedure", "selected", "sources")
GRID = ("sweep_ps", "repeats", "guard_ps")


def regular(path):
    require(path.is_file() and not path.is_symlink(), "regular file required")
    return path


def directory(path):
    require(path.is_dir() and not path.is_symlink(), "regular directory required")
    return path


def absent(path):
    return not path.exists() and not path.is_symlink()


def paths(root, key):
    here = root / "plans" / key
    return here / "plan.json", here / "procedure.txt"


def write(path, data):
    raw = line(data)
    with path.open("xb") as handle:
        handle.write(raw)
    return digest(raw)


def pinned(path, pin):
    raw = regular(path).read_bytes()
    require(digest(raw) == pin, "incorrect external digest for " + path.name)
    data = loads(raw)
    require(raw == line(data), "noncanonical commitment")
    return data


def common(index, key, record, message):
    require(dumps(index.setdefault(key, record)) == dumps(record), message)


def manifest(f):
    """Timing and forecast can depend on assignment and condition."""
    exposure = f["exposure"]
    if exposure is None:
        return None
    files = exposure["basis"]["files"]
    return {
        "timing": files["timing.rpt"],
        "interface": files["interface.txt"],
        "choices": exposure["choices"],
    }


def balanced(pairs, seed):
    """Match on the same die and balance the first assignment per stratum."""
    strata = defaultdict(list)
    for lab, lot, die, condition in pairs:
        strata[lab, lot, condition].append(die)
    blocks = []
    for group, dies in sorted(strata.items()):
        lab, lot, condition = group

        def roll(x, group=group):
            return digest(line([seed, list(group), x]))

        first = int(roll(None), 16) % 2
        for j, die in enumerate(sorted(dies, key=roll)):
            runs = pairs[lab, lot, die, condition]
            require(set(runs) == set(LAYOUTS), "missing planned assignment")
            modes = LAYOUTS if (first + j) % 2 == 0 else LAYOUTS[::-1]
            blocks.append(
                {
                    "lab": lab,
                    "lot": lot,
                    "die": die,
                    "condition": condition,
                    "runs": runs,
                    "sequence": [runs[m] for m in modes],
                }
            )
    return blocks


def arrange(plans, seed):
    require(
        type(seed) is int and 0 <= seed < 2**64 and plans,
        "empty roster or invalid seed",
    )
    pairs = defaultdict(dict)
    dies, conditions, grids, methods, calibration = {}, {}, {}, {}, {}
    identity = {}
    aliases = {}
    for key, f in sorted(plans.items()):
        require(label(key) and key == f["run_id"], "run identity")
        for field in ("lab_id", "lot_id", "device_id", "condition_id", "run_id"):
            value = f[field]
            common(
                aliases, (field, value.casefold()), value, "case-ambiguous identifiers"
            )
        lab, lot, die, condition = (
            f[k] for k in ("lab_id", "lot_id", "device_id", "condition_id")
        )
        mode = f["layout"]
        require(mode in LAYOUTS, "unknown assignment")
        spec = f["exposure"]
        require(
            f["source"] == (plan.EXAMPLE if spec is None else plan.EXPERIMENT),
            "wrong source",
        )
        for field in (*DESIGN, "source"):
            common(identity, field, f[field], "different " + field)
        files = spec["basis"]["files"] if spec is not None else {}
        common(
            identity, "integrated_gds", files.get("integrated.gds"), "different carrier"
        )
        common(dies, (lot, die), lab, "one die assigned to two labs")
        common(conditions, condition, {k: f[k] for k in ENV}, "condition changed")
        rail = f["calibration"]["energy"]
        grid = {k: f[k] for k in GRID}
        grid["energy"] = (
            None
            if rail is None
            else {k: rail[k] for k in ("rail", "start_ps", "stop_ps")}
        )
        common(grids, condition, grid, "different grid or rail")
        common(
            methods,
            (mode, condition),
            manifest(f),
            "different interface or prediction within assignment",
        )
        block = (lab, lot, die, condition)
        common(
            calibration,
            block,
            [f["calibration"], files.get("calibration.txt")],
            "unmatched calibration",
        )
        require(mode not in pairs[block], "repeated assignment")
        pairs[block][mode] = key
    require(
        len(pairs) == len(conditions) * len(dies),
        "incomplete die and environment matrix",
    )
    for left, right in combinations(conditions.values(), 2):
        require(
            abs(left["voltage_mv"] - right["voltage_mv"])
            > left["tolerance_mv"] + right["tolerance_mv"]
            or abs(left["temperature_c"] - right["temperature_c"])
            > left["tolerance_c"] + right["tolerance_c"],
            "overlapping condition limits",
        )
    return {
        "seed": seed,
        "source": identity["source"],
        "carrier": identity["integrated_gds"],
        "selected": identity["selected"],
        "devices": len(dies),
        "conditions": conditions,
        "grids": grids,
        "blocks": balanced(pairs, seed),
    }


def inventory(root, seed):
    folder = directory(directory(root) / "plans")
    plans = {}
    pins = {}
    for sub in sorted(folder.iterdir()):
        key = directory(sub).name
        require(label(key), "invalid run name")
        lock, procedure = paths(root, key)
        pin = sha(regular(lock))
        pack = sub / "integration"
        items = {"plan.json", "procedure.txt"}
        if not absent(pack):
            items.add("integration")
            require(
                {p.name for p in directory(pack).iterdir()}
                == {*plan.FILES, "predictions.json"},
                "integration inventory",
            )
        require({p.name for p in sub.iterdir()} == items, "plan directory inventory")
        run = plan.resolve(lock, regular(procedure), pin)
        require(
            (run["source"] == plan.EXPERIMENT) == ("integration" in items),
            "different plan scope",
        )
        plans[key] = run
        pins[key] = pin
    reader = {
        name: sha(Path(__file__).with_name(name))
        for name in (
            "roster.py",
            "evidence.py",
            "decision.py",
            "ranks.py",
            "independent.py",
        )
    }
    return {
        "schema": "sv-four-pair-1",
        "origin_verified": False,
        "authorizes_operation": False,
        "plans": pins,
        "reader": reader,
        **arrange(plans, seed),
    }, plans


def freeze(root, seed):
    require(
        all(absent(root / k) for k in ("raw", "exceptions.json", "outcomes.json")),
        "freeze before acquisition",
    )
    data, _ = inventory(root, seed)
    return write(root / "roster.json", data)


def reopen(root, pin):
    record = pinned(root / "roster.json", pin)
    known, plans = inventory(root, record["seed"])
    require(line(record) == line(known), "changed plan, roster or reader")
    return known, plans
