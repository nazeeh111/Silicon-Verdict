"""Issue Yosys, iCE40 and isolated IHP experiments on the frozen roster."""

import argparse
import itertools
import json
import subprocess
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from unittest.mock import patch

import decisions
import frame as f

# isort: split
import engine
import judgment
import net_check
import recipe_guard
import signals

import journal
import presentation
from frame import BOOK, BUILD, DATA, METHODS, OUT, encoded, hashfile, require, sha

p = f.PROJECT
PREDICTIONS = DATA / "forecast.json"
MAPPED = DATA / "map.json"
INSPECTED = DATA / "map-receipt.json"
SUFFIXES = {".v", ".log", ".ys", ".spef", ".def", ".rpt"}
EXCEPTIONS = (
    RuntimeError,
    ValueError,
    KeyError,
    IndexError,
    OSError,
    AssertionError,
    subprocess.SubprocessError,
)


def identities(v, t):
    h = {a: sha(presentation.transform(v, t, a).encode()) for a in f.ORDER}
    require(len(set(h.values())) == 4, "non-distinct representations")
    return h


def job_name(key):
    return "_".join(key)


def full():
    return f.read()


@contextmanager
def register(book):
    tasks = {t: f.task(t) for t in book["sample"] + book["stress"]}

    def graph(x, y, m):
        h = f.program(x, y, m)
        require(
            sha(h.render().encode()) == book["programs"][f"k{x}x{y}"][m]["source"],
            "program drift",
        )
        return h

    jobs = tuple(itertools.product(tasks, METHODS))
    with (
        patch.multiple(
            p, TASKS=tasks, JOBS=jobs, BUILD=BUILD, OUT=OUT, DATA=DATA, Graph=graph
        ),
        p.tool_context(),
    ):
        require(
            len(p.JOBS) == len(set(p.JOBS)) == 160 and engine.p is p,
            "different experiment",
        )
        yield jobs


def check_ice(job, item, blob):
    t, m = job
    row = item["row"]
    g = p.Graph(*p.TASKS[t], m)
    c = p.circuits
    require(
        row["rtl_sha256"] == sha(g.render().encode())
        and item["source"]
        == sha((g.render() + c.designs.miter(t) + c.designs.WRAP).encode())
        and item["pcf"] == sha(c.designs.PCF.encode())
        and item["success"] is True
        and row["adders"] == g.adders
        and row["exhaustive"] == 65536
        and row["sat"] == "pass"
        and row["route_ps"] == sorted(row[f"seed_{i}_ps"] for i in signals.SEEDS)[1],
        "different FPGA input",
    )
    return signals.inspect(p, t, m, item, blob)


def fpga(jobs):
    OUT.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=3) as workers:
        data = journal.preserve(jobs, workers)
    identity = {
        "source": hashfile(BOOK),
        "physical": False,
        "approved": False,
        "trials": {job_name(j): o for j, o in zip(jobs, data, strict=True)},
        "tools": {
            k: subprocess.check_output(
                [k, v], stderr=subprocess.STDOUT, text=True
            ).strip()
            for k, v in (("yosys", "-V"), ("nextpnr-ice40", "--version"))
        },
    }
    (OUT / "fpga.json").write_bytes(encoded(identity))
    require(all(v["success"] for v in data), "incomplete FPGA controls")
    for j in jobs:
        journal.check(
            j,
            (OUT / journal.status(j)).read_bytes(),
            (OUT / signals.name(*j)).read_bytes(),
        )
    report = {
        job_name(j): check_ice(j, d, (OUT / signals.name(*j)).read_bytes())
        for j, d in zip(jobs, data, strict=True)
    }
    (OUT / "network.json").write_bytes(encoded(report))
    print("160 FPGA graphs checked", flush=True)


def canonical(files, route):
    return {
        k: files["canonical." + k]
        if route and k in ("net.v", "proof.log", "proof.ys")
        else v
        for k, v in files.items()
        if "/" not in k and not k.startswith("canonical.")
    }


def prepare(t, m, files, stage, record):
    base = canonical(files, stage != "map")
    marker = {
        "task": t,
        "method": m,
        "success": True,
        "stage": "prepare",
        "mapped_proof": record["mapped_proof"],
    }
    recipe_guard.verify(p, t, m, "prepare", marker, base, depth=3, full=True)
    info = p.reader.prepare(base, "mirror", t, m)
    judgment.timing(info["ideal"])
    return info, identities(base["net.v"], t)


def preserved(directory):
    return {
        file.relative_to(directory).as_posix(): file.read_text(errors="strict")
        for file in sorted(directory.rglob("*"))
        if file.is_file() and file.suffix in SUFFIXES
    }


def decode(job, phase, blob, prior=None):
    """Re-read tool logs, proof commands, DEF/SPEF connectivity and full reports."""
    t, m = job
    mark, files = p.reader.unpack(blob)
    require(
        (mark["stage"], mark["task"], mark["method"]) == (phase, t, m)
        and mark["physical"] is False,
        "record mix",
    )
    if not mark["success"]:
        require(
            mark["success"] is False and mark.get("error"), "missing failure reason"
        )
        return {"failure": mark["error"], "snapshot": sha(blob)}
    mapping, ids = prepare(t, m, files, phase, mark)
    if phase == "map":
        require(set(files) == set(canonical(files, False)), "placement before issuance")
        return {"map": mapping, "identities": ids}
    mode, side = phase.split("-")
    require(
        mapping == prior["map"] and ids == prior["identities"],
        "different preprocessing",
    )
    require({q.split("/")[0] for q in files if "/" in q} == {side}, "unexpected route")
    presentation.verify(files["canonical.net.v"], t, mode, files["net.v"])
    require(sha(files["net.v"].encode()) == ids[mode], "wrong treatment")
    recipe_guard.verify(
        p,
        t,
        m,
        side,
        {**mark, "stage": side, "mapped_proof": mark["presentation_proof"]},
        files,
        depth=3,
        full=True,
    )
    outcome = p.reader.physical(files, side)
    outcome["connectivity"] = net_check.inspect(files, side, outcome)
    return {
        "presentation": ids[mode],
        "issues": judgment.qualify(outcome),
        "routed": outcome,
        "snapshot": sha(blob),
    }


def operate(job, phase, prior):
    t, m = job
    root = BUILD / job_name(job)
    meta = {"stage": phase, "task": t, "method": m, "physical": False, "success": False}
    try:
        meta["mapped_proof"] = p.flow.mapped(root, *p.TASKS[t], m)
        p.flow.analyze(root, "net.v", "tt")
        if phase != "map":
            mode, side = phase.split("-")
            key = prior[job_name(job)]
            base = preserved(root)
            mapping, ids = prepare(t, m, base, "map", meta)
            require(
                mapping == key["map"] and ids == key["identities"],
                "remapping before route",
            )
            for name in ("proof.ys", "proof.log", "net.v"):
                (root / name).rename(root / ("canonical." + name))
            v = presentation.transform(base["net.v"], t, mode)
            (root / "net.v").write_text(v)
            require(hashfile(root / "net.v") == ids[mode], "presentation digest")
            meta["presentation_proof"] = p.flow.prove(root, "net.v")
            meta[side] = p.flow.layout(root, side)
        meta["success"] = True
    except EXCEPTIONS:
        meta["error"] = traceback.format_exc()[-1900:]
        print("FAILED", t, m, meta["error"], flush=True)
    raw = preserved(root)
    require(all("/Users/" not in v for v in raw.values()), "host path in report")
    packet = json.loads(signals.encode(t, m, raw))
    packet["receipt"] = meta
    blob = encoded(packet)
    with (OUT / (job_name(job) + ".json")).open("xb") as handle:
        handle.write(blob)
    print(phase, t, m, "completed" if meta["success"] else "failed", flush=True)
    return meta["success"]


def inputs(book):
    from evidence import provenance

    previous = json.loads(MAPPED.read_bytes())
    provenance("map", book, json.loads(INSPECTED.read_bytes()), previous)
    require(
        previous["phase"] == "map"
        and previous["source"] == hashfile(BOOK)
        and previous["approved"] is previous["physical"] is False
        and previous["tools"]["image"] == engine.IMAGE,
        "unverified allocation",
    )
    expected = {
        "source": hashfile(BOOK),
        "map": hashfile(MAPPED),
        "schedule": hashfile(INSPECTED),
        "evidence": "before_routing",
        "physical": False,
        "approved": False,
        "decisions": decisions.choices(book, previous["observations"]),
    }
    return previous, expected


def verify(book):
    previous, expected = inputs(book)
    require(
        PREDICTIONS.read_bytes() == encoded(expected), "original route choices required"
    )
    return previous


def execute(book, jobs, phase):
    require(phase in f.STAGES, "wrong physical stage")
    OUT.mkdir(exist_ok=True, parents=True)
    p.flow.pdk(False)
    tools = engine.versions()
    before = None
    if phase != "map":
        prep = verify(book)
        require(prep["tools"] == tools, "changed toolchain")
        before = prep["observations"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        status = list(pool.map(lambda job: operate(job, phase, before), jobs))
    rows = {}
    for job, ok in zip(jobs, status, strict=True):
        name = job_name(job)
        rows[name] = decode(
            job,
            phase,
            (OUT / (name + ".json")).read_bytes(),
            None if before is None else before[name],
        )
        require(ok == ("failure" not in rows[name]), "inconsistent job result")
    if phase == "map":
        ice = json.loads((OUT / "fpga.json").read_bytes())
        for name, v in rows.items():
            v["fpga"] = ice["trials"][name]["row"]
    doc = {
        "phase": phase,
        "tools": tools,
        "source": hashfile(BOOK),
        "approved": False,
        "evidence": "modeled_asic",
        "physical": False,
        "before": hashfile(PREDICTIONS) if before else None,
        "observations": rows,
    }
    (OUT / "panel.json").write_bytes(encoded(doc))
    print(len(rows), "records and", status.count(False), "failures", flush=True)
    require(phase != "map" or all(status), "cannot forecast from missing data")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=(*f.STAGES, "fpga", "verify"))
    opts = cli.parse_args()
    design = full()
    with register(design) as batch:
        if opts.stage == "fpga":
            fpga(batch)
        elif opts.stage == "verify":
            verify(design)
        else:
            execute(design, batch, opts.stage)
