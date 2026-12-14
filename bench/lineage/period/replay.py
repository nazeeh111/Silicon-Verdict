"""Run the locked pin checks and case-constrained reports on both Johnson layouts."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from characterization.exercise import gates
from characterization.exercise.model import Net, vector
from characterization.library import verify
from characterization.paired.replay import command, evaluate
from characterization.toggle.run import library
from manufacturing import monitor
from manufacturing.records import TOP, digest, formatted, require
from .. import physical
from . import model as m, backwards

PREDICTIONS = "48fa146e868df2b0b54dec181244f708fb931ce51b2b5dc95d3c2caaa34e8598"
BUILD = monitor.ROOT / "build/period-replay"
OUT = BUILD / "reports"


def lock():
    raw = (m.ROOT / "selection.json").read_bytes()
    require(digest(raw) == PREDICTIONS, "predictions changed")
    data = json.loads(raw)
    require(
        data["plan"] == m.PLAN == digest((m.ROOT / "plan.md").read_bytes())
        and data["static_manifest"] == monitor.PIN
        and data["physical"] is data["approved_for_submission"] is False
        and set(data["layouts"]) == set(m.LAYOUTS),
        "changed population",
    )
    with gzip.open(m.ROOT / "census.json.gz", "rb") as f:
        body = f.read(64_000_000)
    require(digest(body) == data["census_sha256"], "unverified inventory")
    return data["layouts"], json.loads(body)


def setup(name, plan, files, record):
    require(
        plan["gds_sha256"] == record["gds_sha256"]
        and plan["netlist_sha256"] == record["netlist_sha256"],
        "wrong instance",
    )
    d = BUILD / name
    d.mkdir(parents=True, exist_ok=True)
    for dest, s, field in [
        ("chip.v", f"submission/{TOP}.v", "netlist_sha256"),
        ("chip.spef", f"submission/{TOP}.nom.spef", "spef_sha256"),
        ("chip.sdc", f"final/sdc/{TOP}.sdc", "sdc_sha256"),
    ]:
        raw = files[s]
        require(digest(raw) == record[field], "wrong " + s)
        (d / dest).write_bytes(raw)
    for c in m.CORNERS:
        raw = library(c).read_bytes()
        require(digest(raw) == record["timing"][c]["library_sha256"], "wrong library")
        (d / (c + ".lib")).write_bytes(raw)
    return d


def request(path, c, queries):
    script = command("period", path).replace(" cells.lib\n", " ../" + c + ".lib\n")
    for obj in ("chip.v", "chip.sdc", "chip.spef"):
        script = script.replace(" " + obj + "\n", " ../" + obj + "\n")
    key = digest(script.encode())
    other = queries.setdefault(key, (path, script, c))
    require(
        other[0]["path"] == path["path"] and other[1] == script,
        "one query identifies different pin chains",
    )
    return key


def requests(plan):
    scenes = defaultdict(list)
    links = {}
    queries = {}
    for case, row in sorted(plan["comparisons"].items()):
        choices = row["chosen"]
        require(
            set(choices) == (set(m.POLICIES) if row["counts"]["eligible"] else set()),
            "missing selection",
        )
        for method, choice in sorted(choices.items()):
            old = choice["initial"]
            pair = (old, old ^ (1 << choice["flipped"]))
            require(vector(pair) == choice["stimulus"], "mismatched stimulus")
            require(
                [p["lane"] for p in choice["paths"]] == row["lanes"], "unmatched lane"
            )
            scenes[pair].extend(choice["paths"])
            for c in m.CORNERS:
                for path in choice["paths"]:
                    links[f"{case}/{method}/{c}/{path['lane']}"] = request(
                        path, c, queries
                    )
    return scenes, links, queries


def exercise(name, raw, scenes, *, prefix="period_"):
    # Preserve each distinct operand pair. The same scene may verify multiple claims.
    if not scenes:
        return None
    device = Net(raw, 400)
    with TemporaryDirectory(dir=BUILD, ignore_cleanup_errors=True) as tmp:
        project = physical.TRIALS[name].materialize(Path(tmp))
        template = (project / "test/tb.sv").read_text()
    return gates.execute(
        prefix + name, raw, device, scenes, True, True, template=template
    )


def timing(sta, work, queries, jobs, *, classify=None):
    def analyze(key):
        path, script, c = queries[key]
        d = work / key
        d.mkdir(exist_ok=True)
        (d / "run.tcl").write_text(script)
        (d / "result.json").write_bytes(b"")
        proc = subprocess.run(
            [sta, "-no_init", "-no_splash", "-exit", "run.tcl"],
            cwd=d,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=360,
        )
        (d / "process.log").write_text(proc.stdout)
        require(
            proc.returncode == 0
            and "END_PROBE" in proc.stdout
            and "Error:" not in proc.stdout
            and "Warning:" not in proc.stdout,
            "timing process failed " + key + " " + proc.stdout[-750:],
        )
        raw = (d / "result.json").read_bytes()
        result = (
            evaluate("period", path, raw)
            if classify is None
            else classify(path, script, raw)
        )
        return key, raw.decode(), dict(corner=c, **result, sha256=digest(raw))

    reports = {}
    results = {}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for k, raw, row in pool.map(analyze, sorted(queries)):
            reports[k] = raw
            results[k] = row
            if len(reports) % 24 == 0:
                print("Timed", len(reports), "/", len(queries), flush=True)
    require(queries.keys() == results.keys(), "dropped timing query")
    return reports, results


def run(fetch=False, sta=None, jobs=1):
    plans, census = lock()
    records = monitor.validated()
    verify()
    for name, plan in sorted(plans.items()):
        info, files = monitor.inspect(name, fetch)
        record = records[name]
        require(
            all(record[k] == v for k, v in info.items()), "unmatched implementation"
        )
        work = setup(name, plan, files, record)
        raw = (work / "chip.v").read_bytes()
        measured = backwards.recount(raw, m.LAYOUTS[name], plan["comparisons"], census)
        require(
            formatted(measured) == (m.ROOT / (name + "-logic.json")).read_bytes(),
            "disputed eligibility",
        )
        scenes, links, queries = requests(plan)
        logic = exercise(name, raw, scenes)
        print(
            name,
            len(links),
            "claims",
            len(queries),
            "unique STA requests",
            logic,
            flush=True,
        )
        outcome = dict(
            predictions=PREDICTIONS,
            layout=name,
            physical=False,
            submitted=False,
            simulation=logic,
            assignments=links,
        )
        (work / "gate.json").write_bytes(formatted(outcome))
        if sta:
            reports, values = timing(sta.resolve(), work, queries, jobs)
            outcome["measurements"] = values
            OUT.mkdir(parents=True, exist_ok=True)
            for key, table in (("paths", reports), ("periods", outcome)):
                payload = formatted(table)
                filename = name + "-" + key + ".json"
                (OUT / filename).write_bytes(payload)
                print(filename, len(payload), digest(payload), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--sta", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    args = p.parse_args()
    run(args.fetch, args.sta, args.jobs)
