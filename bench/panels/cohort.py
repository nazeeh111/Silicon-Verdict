"""Freeze a rectangular roster and audit complete, absent and interrupted runs."""

import re
from argparse import ArgumentParser
from pathlib import Path

from ..model import digest, dumps, label, loads, names, require, sha
from . import analysis, archive, catalog, estimates, plan

SCORE_FILES = (
    "model.py",
    "trace.py",
    "recording.py",
    "feedback/protocol.py",
    *(
        "panels/" + s + ".py"
        for s in [
            "archive",
            "analysis",
            "estimates",
            "plan",
            "model",
            "catalog",
            "compressed",
            "cohort",
        ]
    ),
)
CONDITION = (
    "voltage_mv",
    "temperature_c",
    "tolerance_mv",
    "tolerance_c",
    "sweep_ps",
    "guard_ps",
    "repeats",
)
MISSING = ("absent", "interrupted")


def inputs(root, key):
    p = root / "plans" / key
    return p / "plan.json", p / "procedure.txt"


def data_path(root, key):
    return root / "raw" / key


def design(frame):
    """A die may appear once in each registered environment of one design."""
    require(frame, "empty roster")
    names_seen = set()
    known = {}
    conditions = {}
    grid = {}
    shared = None
    for key, f in sorted(frame.items()):
        require(
            label(key) and key == f["run_id"] and key.casefold() not in names_seen,
            "run identifier",
        )
        names_seen.add(key.casefold())
        values = {
            k: f[k]
            for k in (
                "source",
                "layout",
                "selected",
                "procedure",
                "firmware",
                "catalog",
            )
        }
        if "suite" in f:
            values["suite"] = f["suite"]
        extra = f["exposure"]
        if extra:
            values["hardware"] = {
                k: extra[k] for k in ("integrated_gds_sha256", "interface_sha256")
            }
        if shared is None:
            shared = values
        require(dumps(values) == dumps(shared), "incompatible procedures or design")
        condition = f["condition_id"]
        case = {k: f[k] for k in CONDITION}
        case["energy"] = f["calibration"]["energy"]
        case["forecast"] = extra
        require(
            dumps(conditions.setdefault(condition, case)) == dumps(case),
            "condition or forecast mismatch",
        )
        die = (f["lot_id"], f["device_id"])
        require(
            known.setdefault(die, f["lab_id"]) == f["lab_id"],
            "die duplicated across labs",
        )
        require((die, condition) not in grid, "repeated device and condition")
        grid[die, condition] = key
    require(len(grid) == len(known) * len(conditions), "incomplete condition grid")
    require(
        len({(v["voltage_mv"], v["temperature_c"]) for v in conditions.values()})
        == len(conditions),
        "aliased environment labels",
    )
    subjects = [
        {
            "lot": lot,
            "die": device,
            "lab": lab,
            "schedule": {k: grid[(lot, device), k] for k in sorted(conditions)},
        }
        for (lot, device), lab in sorted(known.items())
    ]
    return {"common": shared, "conditions": conditions, "subjects": subjects}


def inventory(root):
    base = root / "plans"
    require(base.is_dir() and not base.is_symlink(), "missing plan directory")
    catalogued = {}
    plans = {}
    for path in sorted(base.iterdir()):
        require(
            label(path.name) and path.is_dir() and not path.is_symlink(), "plan name"
        )
        lock, doc = inputs(root, path.name)
        require(
            set(path.iterdir()) == {lock, doc}
            and all(x.is_file() and not x.is_symlink() for x in [lock, doc]),
            "unregistered run file",
        )
        pin = sha(lock)
        plans[path.name] = plan.resolve(lock, doc, pin)
        catalogued[path.name] = pin
    info = design(plans)
    ledger = {
        "schema": "sv-registered-roster-1",
        **info,
        "plans": catalogued,
        "reader": {name: sha(catalog.HOME.parent / name) for name in SCORE_FILES},
        "source": info["common"]["source"],
        "authorizes_operation": False,
    }
    return ledger, plans


def freeze(root):
    require(
        not (root / "raw").exists() and not (root / "outcomes.json").exists(),
        "freeze before acquisition",
    )
    ledger, _ = inventory(root)
    raw = archive.line(ledger)
    with (root / "roster.json").open("xb") as f:
        f.write(raw)
    return digest(raw)


def roster(root, published):
    raw = (root / "roster.json").read_bytes()
    require(published == digest(raw), "wrong public roster")
    data, plans = inventory(root)
    require(archive.line(data) == raw, "changed plan set, registration or reader")
    return data, plans


def interrupted(folder):
    require(folder.is_dir() and not folder.is_symlink(), "missing partial run")
    items = list(folder.iterdir())
    require(
        items
        and all(p.is_file() and not p.is_symlink() for p in items)
        and (folder / "events.jsonl") in items,
        "partial evidence inventory",
    )
    with (folder / "events.jsonl").open("rb") as f:
        require(not any(b'"complete":' in row for row in f), "completed run withheld")
    return digest(archive.line({p.name: sha(p) for p in items}))


def single(f, entry):
    info = {
        "die": f["device_id"],
        "lot": f["lot_id"],
        "lab": f["lab_id"],
        "condition": f["condition_id"],
        "run": f["run_id"],
    }
    for name, arm in f["profile"]["arms"].items():
        choice, keep, _ = analysis.forecast(f, name)
        group = name.split("-")[0]
        if entry["kind"] in MISSING:
            outcome = entry["kind"]
            worst = outcome
            cost = None
            quality = []
        else:
            body = entry["scores"][name]
            outcome = body["status"]
            worst = body["worst_copy"]["order"]
            cost = body["worst_copy"]["regret_ps"]
            quality = [b[0] for b in body["thresholds_ps"].values()]
            require(body["screening_passed"] is keep, "comparison screen changed")
        yield {
            **info,
            "task": group,
            "tag": name,
            "methods": arm["methods"],
            "witness": arm["witness"],
            "status": outcome,
            "worst_copy": worst,
            "regret_ps": cost,
            "copy_quality": quality,
            "forecast": arm["methods"][choice],
            "eligible": keep,
        }


def score(root, published, outcome_pin):
    data, plans = roster(root, published)
    raw = (root / "outcomes.json").read_bytes()
    require(digest(raw) == outcome_pin, "wrong published outcomes")
    manifest = loads(raw)
    names(manifest, "schema roster results")
    require(
        manifest["schema"] == "sv-registered-outcomes-1"
        and manifest["roster"] == published
        and isinstance(manifest["results"], dict)
        and manifest["results"].keys() == plans.keys(),
        "missing or extra run",
    )
    rawdir = root / "raw"
    expected = {k for k, v in manifest["results"].items() if v["kind"] != "absent"}
    require(
        rawdir.is_dir()
        and not rawdir.is_symlink()
        and {d.name for d in rawdir.iterdir()} == expected,
        "unlisted or hidden recording",
    )
    rows = []
    seen = set()
    for key, f in plans.items():
        entry = manifest["results"][key]
        folder = data_path(root, key)
        kind = entry["kind"]
        if kind == "absent":
            names(entry, "kind reason")
        elif kind == "interrupted":
            names(entry, "kind reason inventory")
            require(
                entry["inventory"] == interrupted(folder), "different partial evidence"
            )
            with (folder / "events.jsonl").open("rb") as stream:
                require(
                    stream.readline()
                    == archive.line(plan.metadata(f, data["plans"][key])),
                    "wrong partial recording",
                )
        else:
            names(entry, "kind end")
            require(
                kind == "complete"
                and isinstance(entry["end"], str)
                and re.fullmatch(plan.HEX, entry["end"])
                and entry["end"] not in seen,
                "invalid or repeated recording",
            )
            run = archive.replay(
                *inputs(root, key), data["plans"][key], folder, entry["end"]
            )
            seen.add(entry["end"])
            entry = dict(entry, scores=run["summary"])
        if kind in MISSING:
            require(label(entry["reason"]), "missing reason code")
        rows.extend(single(f, entry))
    return {
        "schema": "sv-die-comparison-1",
        "source": data["source"],
        "roster": published,
        "outcomes": outcome_pin,
        "layout": data["common"]["layout"],
        "origin_verified": False,
        "authorized": False,
        "eligible_for_training": False,
        "runs": len(plans),
        "complete": len(seen),
        "rows": rows,
        **estimates.estimate(rows),
    }


def main():
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    for name in ("freeze", "check", "score", "exercise"):
        arg = sub.add_parser(name)
        arg.add_argument("root", type=Path)
        if name in ("score", "check"):
            arg.add_argument("published")
        if name == "score":
            arg.add_argument("outcomes")
    arg = sub.add_parser("interrupted")
    arg.add_argument("directory", type=Path)
    a = cli.parse_args()
    if a.command == "freeze":
        print(freeze(a.root))
    elif a.command == "check":
        data, _ = roster(a.root, a.published)
        print(
            data["source"],
            len(data["subjects"]),
            "devices",
            len(data["conditions"]),
            "conditions",
        )
    elif a.command == "score":
        print(dumps(score(a.root, a.published, a.outcomes)))
    elif a.command == "interrupted":
        print(interrupted(a.directory))
    else:
        from . import practice

        practice.demo(a.root)


if __name__ == "__main__":
    main()
