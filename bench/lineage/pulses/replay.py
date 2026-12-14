"""Gate-level simulation and independently constrained timing of executed control paths."""

from argparse import ArgumentParser
from collections import defaultdict
import gzip
import json
from pathlib import Path

from characterization.library import verify
from characterization.exercise.model import vector
from manufacturing import monitor
from manufacturing.records import digest, formatted, require, TOP

from ..period import backwards, model as m, replay
from . import controls, choose

LOCK = "fc5852c3213c8b65474e1676eb3249b91cb184fef5cdfb2c0de1b7e0c1a662a1"
DIR = choose.WORK / "reports"


def plans():
    payload = (controls.BASE / "stimuli.json").read_bytes()
    require(digest(payload) == LOCK, "wrong prediction")
    data = json.loads(payload)
    require(
        data["plan"]
        == controls.PLAN
        == digest((controls.BASE / "plan.md").read_bytes())
        and data["baseline"] == replay.PREDICTIONS
        and data["physical"] is False
        and data["approved_for_submission"] is False
        and data["decision"] == "HOLD"
        and set(data["layouts"]) == set(m.LAYOUTS),
        "not this comparison",
    )
    with gzip.open(controls.BASE / "classes.json.gz", "rb") as src:
        body = src.read(20_000_000)
    require(digest(body) == data["partitions"], "different reference assignments")
    return data["layouts"], json.loads(body)


def requests(plan, *, policies=choose.POLICIES):
    scenes = defaultdict(list)
    links = {}
    queries = {}
    for case, row in sorted(plan["comparisons"].items()):
        require(set(row["chosen"]) == set(policies), "dropped comparator")
        for method, item in sorted(row["chosen"].items()):
            if item is None:
                continue
            old = item["initial"]
            pair = old, old ^ (1 << item["flipped"])
            require(vector(pair) == item["stimulus"], "different operand transition")
            paths = {str(p["lane"]): p for p in item["paths"]}
            require(list(paths) == list(map(str, row["lanes"])), "dropped copy")
            for k in item["control_paths"]:
                desc = plan["logic"]["controls"][k]
                require(
                    digest(formatted(desc)) == k and desc["register"] not in paths,
                    "changed reference",
                )
                paths[desc["register"]] = desc
            require(
                set(paths) - set(map(str, row["lanes"]))
                == set(plan["logic"]["census"][item["flipped"]]["switching"]),
                "unaccounted internal transition",
            )
            scenes[pair].extend(paths.values())
            for corner in m.CORNERS:
                for label, path in paths.items():
                    links[f"{case}/{method}/{corner}/{label}"] = replay.request(
                        path, corner, queries
                    )
    return scenes, links, queries


def run(sta=None, fetch=False, jobs=1):
    verify()
    locked, _ = plans()
    ref, catalog = replay.lock()
    data = monitor.validated()
    for name, plan in sorted(locked.items()):
        info, files = monitor.inspect(name, fetch)
        require(all(v == data[name][k] for k, v in info.items()), "different design")
        work = replay.setup(name, ref[name], files, data[name])
        raw = files["submission/" + TOP + ".v"]
        backwards.recount(raw, m.LAYOUTS[name], plan["comparisons"], catalog)
        scenes, links, queries = requests(plan)
        result = replay.exercise(name, raw, scenes, prefix="pulses_")
        print(
            name,
            len(links),
            "claims",
            len(queries),
            "fresh queries",
            result,
            flush=True,
        )
        readings = dict(
            lock=LOCK,
            physical=False,
            approved=False,
            label=name,
            gate=result,
            links=links,
        )
        (work / "pulses-gates.json").write_bytes(formatted(readings))
        if sta:
            measured, readings["results"] = replay.timing(
                sta.resolve(), work, queries, jobs
            )
            DIR.mkdir(parents=True, exist_ok=True)
            for tag, d in (("paths", measured), ("timing", readings)):
                payload = formatted(d)
                f = DIR / (name + "-" + tag + ".json")
                f.write_bytes(payload)
                print(f.name, len(payload), digest(payload), flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--sta", type=Path)
    cli.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    opts = cli.parse_args()
    run(opts.sta, opts.fetch, opts.jobs)
