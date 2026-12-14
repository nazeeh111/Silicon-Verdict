"""Rebuild each locked trace on the intact gates. Run paired min and max STA."""

import argparse
import json
from pathlib import Path

from characterization.library import verify
from manufacturing import monitor
from manufacturing.records import TOP, digest, formatted, require

from ..period import replay as engine
from ..pulses import replay as pulses
from . import inventory

OUT = monitor.ROOT / "build/stored/reports"


def requests(plan):
    scenes, origins, queries = pulses.requests(plan, policies=inventory.METHODS)
    links = {}
    all_queries = dict(queries)
    for name, k in origins.items():
        path, script, c = queries[k]
        require(script.count(" -path_delay max ") == 1, "unknown STA command")
        other = script.replace(" -path_delay max ", " -path_delay min ")
        h = digest(other.encode())
        require(h not in queries, "delay collision")
        old = all_queries.setdefault(h, (path, other, c))
        require(
            old[0]["path"] == path["path"] and old[1:] == (other, c),
            "ambiguous pin chain",
        )
        links[name] = {"max": k, "min": h}
    require(len(all_queries) == 2 * len(queries), "unpaired timing")
    return scenes, links, all_queries


def classify(path, script, raw):
    delay = "min" if " -path_delay min " in script else "max"
    checks = json.loads(raw)["checks"]
    require(len(checks) <= 1, "ambiguous answer")
    status = "missing"
    if checks:
        row = checks[0]
        require(row["path_type"] == delay and row["type"] == "check", "wrong check")
        asked = [
            (p, ("v" if sense else "^"))
            for name, sense, u, v in path["path"]
            for p in (u, v)
        ]
        reported = [(part["pin"], part["sv_transition"]) for part in row["source_path"]]
        exact = (
            reported == asked
            and row["startpoint"] == path["launch_q"]
            and row["endpoint"] == path["capture_d"]
        )
        status = "exact" if exact else "divergent"
    return {"type": delay, "status": status}


def run(sta=None, fetch=False, jobs=1):
    verify()
    _, plans, ref = inventory.validate(raw=True, fetch=fetch)
    data = monitor.validated()
    for name, plan in sorted(plans.items()):
        info, files = monitor.inspect(name, False)
        require(all(data[name][k] == v for k, v in info.items()), "different circuit")
        work = engine.setup(name, ref[name], files, data[name])
        scenes, links, queries = requests(plan)
        net = files["submission/" + TOP + ".v"]
        truth = engine.exercise(name, net, scenes, prefix="stored_")
        print(name, len(links), "pairs", len(queries), "queries", truth, flush=True)
        meta = {
            "lock": inventory.LOCK,
            "label": name,
            "gate": truth,
            "approved": False,
            "physical": False,
            "links": links,
        }
        (work / "stored-gates.json").write_bytes(formatted(meta))
        if sta:
            paths, meta["results"] = engine.timing(
                sta.resolve(), work, queries, jobs, classify=classify
            )
            OUT.mkdir(parents=True, exist_ok=True)
            for label, rows in (("timing", meta), ("paths", paths)):
                raw = formatted(rows)
                path = OUT / (name + "-" + label + ".json")
                path.write_bytes(raw)
                print(path.name, len(raw), digest(raw), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sta", type=Path)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    opts = cli.parse_args()
    run(opts.sta, opts.fetch, opts.jobs)
