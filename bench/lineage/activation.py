"""Link the control screen to exercise of each limiting pin chain."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from characterization.exercise import gates, model, polarity, symbolic
from characterization.library import verify
from manufacturing import monitor as intervention
from manufacturing.records import TOP, digest, formatted, require
from . import endpoints, physical, screen, stimuli
from ..study import BANKS


HERE = Path(__file__).resolve().parent
BUILD = HERE.parents[1] / "build/monitor-exercise"
PLAN = "407def02f9155fe18825a688a18c8c5475f0362064a4f55e1dd75a3b30c48324"
WORKLOAD = "150c74f3d438824861d8437394bf37db71af945f874eb1e98760a2c0e1eb0074"


def check_program():
    require(
        digest((HERE / "exercise.md").read_bytes()) == PLAN, "analysis plan changed"
    )
    require(digest(model.WORKLOAD.read_bytes()) == WORKLOAD, "changed workload")


def assets(which, driver, fetch):
    if driver == "binary":
        item = physical.TRIALS[which]
        base, files, _ = item.inspect(fetch)
        record = json.loads(item.PUBLIC.read_bytes())
        commit, lock, tag, _ = physical.LOCKS[which]
    else:
        require(driver == "johnson", "unknown monitor")
        base, files = intervention.inspect(which, fetch)
        record = json.loads(
            (intervention.STORE / which / "implementation.json").read_bytes()
        )
        tag = "monitor_" + which
        commit, lock = intervention.AUDIT, intervention.PIN
    require(all(record[k] == v for k, v in base.items()), "wrong implementation")
    reports = endpoints.load(commit, lock, fetch)
    prefix = f"audit/experiments/{tag}/"
    endpoints.recount(record, files, reports, prefix)
    net = files["submission/" + TOP + ".v"]
    groups, _ = endpoints.state(net, record["transition"]["registers"])
    views = {c: reports[prefix + c + "/held_max.json"] for c in screen.CORNERS}
    return files, record, net, groups, views


def summarize(layout, rows, pairs):
    """Every contrast reports margin, individual bank and joint criteria separately."""
    require(len(pairs) == 18 and len(rows) >= 36, "incomplete exercise")
    controls = screen.outline(layout)["diagnostics"]["held"]
    result = []
    for members, bank in zip(BANKS, controls["banks"], strict=True):
        direct = members[0]
        (static,) = [v for v in bank["screens"] if v["radius_ps"] == 25]
        for arm, subset in (
            ("all", members),
            ("conventional", (direct, members[1])),
            ("graph", (direct, members[2])),
        ):
            lanes = {k for copies in subset for k in copies}
            cases = [row for row in rows if row["lane"] in lanes]
            paired = [item for item in pairs if tuple(item["lanes"]) in subset]
            require(
                len(paired) == 3 * len(subset)
                and {(row["lane"], row["corner"]) for row in cases}
                == {(lane, c) for c in screen.CORNERS for lane in lanes},
                "missing corner",
            )
            possible = (
                static["complete"]
                if arm == "all"
                else static["comparisons"][arm]["winner"] is not None
            )
            ok = [r for r in cases if not r["dispute"] and r["robust"]]
            result.append(
                {
                    "task": bank["task"],
                    "arm": arm,
                    "static": possible,
                    "paths": len(cases),
                    "stable_paths": len(ok),
                    "direction": all(
                        r["direction"] and not r["dispute"] for r in cases
                    ),
                    "settled": all(r["settled"] and not r["dispute"] for r in cases),
                    "stable": len(ok) == len(cases),
                    "shared": all(r["same_pair"] and not r["disputed"] for r in paired),
                    "missing_slots": sum(
                        not r["same_pair"] or r["disputed"] for r in paired
                    ),
                    "surviving": possible and len(ok) == len(cases),
                }
            )
    return result


def run_case(name, driver, sta, fetch, stored=None):
    files, record, net, groups, views = assets(name, driver, fetch)
    key = "study_" + name + "_" + driver
    ring = driver == "johnson"
    if sta:
        signed = polarity.measure(
            sta, key, record, net, groups, views, lambda k: files[k]
        )
    else:
        require(stored is not None, "missing signed data")
        signed = stored["directions"]
    device = model.Net(net, record["transition"]["registers"])
    focus = stimuli.limits(views, groups, signed, device)
    scenes = defaultdict(list)
    logic = {}
    queries = {}
    builder = physical.TRIALS[name]
    for lane in range(2, 14):
        logic[lane], queries[lane] = stimuli.single(
            lane, builder.PAIR[int(lane >= 8)], device, focus[lane], scenes
        )
    rows = [r for k in range(2, 14) for r, _ in focus[k]]
    pairs = stimuli.joint(logic, queries, scenes)
    with TemporaryDirectory(dir=BUILD, ignore_cleanup_errors=True) as d:
        chip = builder.materialize(Path(d))
        template = (chip / "test/tb.sv").read_text()
    simulation = (
        gates.execute(key, net, device, scenes, ring, True, template=template)
        if scenes
        else None
    )
    decision = summarize(record, rows, pairs)
    print(
        name,
        driver,
        len(rows),
        "limiting paths",
        Counter(k for r in rows for k in symbolic.LEVELS if r[k]),
        sum(p["same_pair"] for p in pairs),
        "joint of",
        len(pairs),
        flush=True,
    )
    return {
        "name": name,
        "monitor": driver,
        "gds_sha256": record["gds_sha256"],
        "netlist_sha256": digest(net),
        "directions": signed,
        "results": rows,
        "pairs": pairs,
        "simulation": simulation,
        "screen": decision,
    }


def run(sta=None, fetch=False):
    check_program()
    verify()
    BUILD.mkdir(exist_ok=True, parents=True)
    for name in physical.TRIALS:
        for driver in ("binary", "johnson"):
            key = f"{name}-{driver}.json"
            expected = HERE / "exercise" / key
            saved = json.loads(expected.read_bytes()) if expected.is_file() else None
            report = run_case(name, driver, sta, fetch, saved)
            report.update(
                plan=PLAN, reference=WORKLOAD, physical=False, approved_for_use=False
            )
            raw = formatted(report)
            (BUILD / key).write_bytes(raw)
            print(key, digest(raw), flush=True)
            if saved:
                require(raw == expected.read_bytes(), "different exercise outcome")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sta", type=Path)
    cli.add_argument("--fetch", action="store_true")
    o = cli.parse_args()
    run(o.sta, o.fetch)
