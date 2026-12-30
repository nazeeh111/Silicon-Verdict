"""Rerun the experiment in a separate directory without changing published receipts.

select runs the smoothing queue and seals only jobs it actually requested.
audit reads that seal before executing exactly its unrequested complement.
panel remaps the earlier family and runs development then the two held panels.
"""

import argparse
import itertools
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction as Q
from pathlib import Path

import design as d
import formal
import freeze
import live
import routes
import selected
import smooth
import verify

M = d.METHODS
S = d.SEEDS
need = d.need
FIRST = "selection.json"
LAST = "audit.json"
PANEL = "panel.json"


def write(path, obj):
    content = d.encode(obj)
    if not path.exists():
        with path.open("xb") as f:
            f.write(content)
    need(path.read_bytes() == content, "receipt differs. Use a new run folder")


def versions():
    out = {}
    for executable, flag in [
        ("iverilog", "-V"),
        ("vvp", "-V"),
        ("yosys", "-V"),
        ("nextpnr-ice40", "--version"),
    ]:
        raw = subprocess.run(
            [executable, flag],
            cwd=WHERE,
            capture_output=True,
            timeout=60,
            check=True,
            env={**os.environ, "HOME": ".", "TMPDIR": "."},
        )
        lines = (raw.stdout + raw.stderr).decode(errors="replace").splitlines()
        out[executable] = next(
            x for x in lines if "version" in x.lower() or "yosys " in x.lower()
        )
    return out


def physical(pair, design):
    return WHERE / d.code(*pair, design)


def graph(pair, m, symmetric):
    directory = physical(pair, m)
    family = smooth if symmetric else d
    if not (directory / "map.json").exists():
        family.synth(directory, *pair, m)
    need((directory / "top.v").read_text() == family.rtl(*pair, m), "stale HDL")
    need((directory / "test.sv").read_text() == family.bench(*pair), "stale test")
    need((directory / "pins.pcf").read_text() == d.pcf(), "changed pins")
    need(
        b"PASS 2079" in (directory / "simulation.log").read_bytes(),
        "simulation did not pass",
    )
    raw = (directory / "map.json").read_bytes()
    data = d.compact(raw)
    row = formal.verify(data, *pair, symmetric=symmetric)
    row["map_sha256"] = d.sha(raw)
    row["graph_sha256"] = d.sha(d.encode(data))
    return row


def perform(pair, m, s):
    directory = physical(pair, m)
    key = d.code(*pair, m) + "-" + str(s)
    report = directory / f"seed-{s}.json"
    if not report.exists():
        d.route(directory, s)
    need(
        b"Program finished normally" in report.with_suffix(".log").read_bytes(),
        "tool failure",
    )
    raw = report.read_bytes()
    score, _, _ = verify.period(raw.decode("ascii"))
    need(score == routes.parse(raw)[0], "contradictory period")
    return key, {
        "period": str(score),
        "sha256": d.sha(raw),
        "portable_sha256": d.sha(freeze.public_report(raw)),
    }


def observed():
    result = set()
    for p in WHERE.glob("*/seed-*.json"):
        need(p.is_file() and not p.is_symlink(), "report type")
        need(
            p.name in {f"seed-{s}.json" for s in S} and not p.parent.is_symlink(),
            "unexpected report",
        )
        result.add(p.parent.name + "-" + p.stem.split("-")[-1])
    return result


def examine(jobs, graphs, originals, raw_archive):
    differences = []
    for key, data in jobs.items():
        if key not in originals:
            differences.append([key, "different query set"])
            continue
        v = originals[key]
        for field in ("period", "sha256"):
            current = data["portable_sha256"] if field == "sha256" else data[field]
            if current != v[field]:
                differences.append([key, field])
    for name, metrics in graphs.items():
        if metrics["graph_sha256"] != d.sha(d.encode(raw_archive[name]["graph"])):
            differences.append([name, "logic mapping"])
    return differences


def select(cases):
    need(not (WHERE / LAST).exists(), "selection stage is closed")
    old = verify.read(FIRST, WHERE) if (WHERE / FIRST).is_file() else None
    if old is not None:
        need(set(old["reports"]) == observed(), "changed reports since selection")
    graphs = {}
    jobs = {}
    record = {}
    for pair in cases:
        for m in M:
            graphs[d.code(*pair, m)] = graph(pair, m, True)

        def run(ab, name, s):
            key, r = perform(ab, name, s)
            need(key not in jobs, "duplicate job")
            jobs[key] = r
            print("SELECT", key, r["period"], flush=True)
            return Q(r["period"])

        record[freeze.key(pair)] = live.request(pair, run)
    need(set(jobs) == observed(), "unrequested outcome in run directory")
    # Only now inspect the published selection to compare this new run.
    baseline = verify.read("selective.json.z")
    original = verify.read("stops.json")["tasks"]
    differences = examine(jobs, graphs, baseline, verify.read("symmetric.json.z"))
    differences.extend(
        [k, "choice or path"] for k, row in record.items() if original[k] != row
    )
    payload = {
        "maps": graphs,
        "reports": jobs,
        "choices": record,
        "differences": differences,
    }
    write(WHERE / FIRST, payload)
    print(
        "Sealed",
        len(jobs),
        "jobs",
        len(differences),
        "differences",
        d.sha((WHERE / FIRST).read_bytes()),
    )


def audit(cases):
    frozen = verify.read(FIRST, WHERE)
    original = frozen["reports"]
    # Read and validate on-disk observations. A missing receipt must not
    # rerun a selective job during audit.
    need(original.keys() <= observed(), "missing earlier reports")
    need(set(frozen["choices"]) == {freeze.key(p) for p in cases}, "different case set")
    checked = set()
    maps = set()
    later = {}
    wins = {}
    for pair in cases:
        label = freeze.key(pair)
        verdict = frozen["choices"][label]
        for m in M:
            name = d.code(*pair, m)
            need((physical(pair, m) / "map.json").is_file(), "missing original map")
            verify.same(graph(pair, m, True), frozen["maps"][name])
            maps.add(name)

        def replay(ab, m, s):
            name = live.tag(ab, m, s)
            need(
                name in original and live_path(ab, m, s).is_file(), "prior job missing"
            )
            key, raw = perform(ab, m, s)
            verify.same(raw, original[key])
            checked.add(key)
            return Q(raw["period"])

        verify.same(live.request(pair, replay), verdict)
    need(
        set(original) == checked and set(frozen["maps"]) == maps,
        "extra entries in selection",
    )
    missing = {
        live.tag(pair, m, s)
        for pair in cases
        for m, s in frozen["choices"][freeze.key(pair)]["unrouted"]
    }
    need(observed() <= checked | missing, "unrelated route reports")
    if (WHERE / LAST).exists():
        prior = verify.read(LAST, WHERE)
        need(
            prior["selection_sha256"] == d.sha((WHERE / FIRST).read_bytes())
            and observed() == checked | missing,
            "completed audit changed",
        )
    for pair in cases:
        label = freeze.key(pair)
        verdict = frozen["choices"][label]
        for method, seed in verdict["unrouted"]:
            need(live.tag(pair, method, seed) not in original, "repeated earlier job")
            name, item = perform(pair, method, seed)
            later[name] = item
            print("AUDIT", name, item["period"], flush=True)
        complete = original | later
        values = {
            m: max(Q(complete[live.tag(pair, m, s)]["period"]) for s in S) for m in M
        }
        picked = verdict["design"]
        regret = values[picked] / min(values.values()) - 1
        need(10000 * regret <= 201, "tolerance violated")
        wins[label] = {
            "choice": picked,
            "excess": str(regret),
            "maxima": {k: str(v) for k, v in values.items()},
        }
    need(
        set(original) | set(later) == observed() and len(observed()) == 12 * len(cases),
        "unexpected job set",
    )
    references = verify.read("selective.json.z") | verify.read("deferred.json.z")
    differences = examine(original | later, {}, references, {})
    write(
        WHERE / LAST,
        {
            "selection_sha256": d.sha((WHERE / FIRST).read_bytes()),
            "scores": wins,
            "reports": later,
            "differences": differences,
        },
    )
    print(
        "Audited",
        len(later),
        "jobs",
        len(differences),
        "period or report differences",
        flush=True,
    )


def live_path(ab, m, s):
    return physical(ab, m) / f"seed-{s}.json"


def panel(jobs):
    inputs = d.draw()
    if (WHERE / PANEL).is_file():
        previous = verify.read(PANEL, WHERE)
        need(set(previous["reports"]) == observed(), "completed panel changed")
        need((WHERE / "predictions.json").is_file(), "missing forecasts")

    def mapping(job):
        ab, m = job
        return d.code(*ab, m), graph(ab, m, False)

    def route(job):
        return perform(*job)

    with ThreadPoolExecutor(max_workers=jobs) as executor:
        maps = {}
        for name, data in executor.map(mapping, itertools.product(inputs, M)):
            maps[name] = data
            print("MAP", name, flush=True)
        rows = {freeze.key(p): {m: maps[d.code(*p, m)] for m in M} for p in inputs}
        draw = freeze.split(rows)
        reports = {}
        for stage in ("development", "reference", "challenge"):
            for name, data in executor.map(route, itertools.product(draw[stage], M, S)):
                reports[name] = data
                print(stage, name, flush=True)
            if stage == "development":
                scores = {
                    freeze.key(p): {
                        m: [Q(reports[live.tag(p, m, s)]["period"]) for s in S]
                        for m in M
                    }
                    for p in draw[stage]
                }
                # Use solely the new training data. Store only the forecasts,
                # never the published digest fields added by the original writer.
                pred = freeze.prediction(rows, scores)
                write(
                    WHERE / "predictions.json",
                    {
                        k: pred[k]
                        for k in ("coefficients", "panels", "seed_order", "split")
                    },
                )
    need(set(reports) == observed(), "unexpected additional reports")
    all_routes = verify.read("train.json.z") | verify.read("held.json.z")
    diff = examine(reports, maps, all_routes, verify.read("mapped.json.z"))
    supplied = verify.read("orders.json")
    diff.extend(
        ["forecast", k]
        for k in ("coefficients", "panels", "seed_order", "split")
        if supplied[k] != pred[k]
    )
    write(WHERE / PANEL, {"maps": maps, "reports": reports, "differences": diff})
    print(
        "Verified",
        len(maps),
        "maps and",
        len(reports),
        "routes with",
        len(diff),
        "differences.",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("select", "audit", "panel"))
    cli.add_argument("output", type=Path)
    cli.add_argument("--jobs", type=int, choices=(1, 2, 3, 4), default=1)
    cli.add_argument("--case", choices=selected.tasks())
    opts = cli.parse_args()
    need(opts.stage != "panel" or opts.case is None, "panel requires the full draw")
    need(opts.stage == "panel" or opts.jobs == 1, "live jobs must be sequential")
    WHERE = opts.output.resolve()
    family = "antisymmetric" if opts.stage == "panel" else "symmetric"
    if not WHERE.exists():
        need(opts.stage != "audit", "no previous run")
        WHERE.mkdir(parents=True)
    else:
        need((WHERE / "run.json").is_file(), "use a new output directory")
    identity = {
        "family": family,
        "case": opts.case,
        "pins": d.sha(d.pcf().encode()),
        "tools": versions(),
    }
    write(WHERE / "run.json", identity)
    if family == "antisymmetric":
        panel(opts.jobs)
    else:
        targets = [
            ab for ab in smooth.cases() if not opts.case or freeze.key(ab) == opts.case
        ]
        if opts.stage == "select":
            select(targets)
        else:
            audit(targets)
