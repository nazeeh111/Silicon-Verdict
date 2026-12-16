"""Run the frozen byte filters and preserve each completed call before scoring."""

import argparse
import itertools
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from unittest.mock import patch

import cohort as c

p = c.policy
f = c.f
run = c.run
old = f.PROJECT
need = c.require


@contextmanager
def assigned(book):
    """Retain the old wrappers and path depth with a new nonoverlapping roster."""
    generators = book["programs"]
    tasks = {key: p.point(key) for key in book["sample"]}

    def compiler(x, y, m):
        prog = f.program(x, y, m)
        rec = generators[f"k{x}x{y}"][m]
        need(
            f.sha(prog.render().encode()) == rec["source"]
            and [list(k) for k in prog.ops] == rec["ops"],
            "wrong source",
        )
        return prog

    jobs = tuple(itertools.product(tasks, p.METHODS))
    need(
        len(jobs) == len(set(jobs)) == 440 and set(tasks) == set(generators),
        "job roster",
    )
    with (
        patch.multiple(
            old,
            TASKS=tasks,
            JOBS=jobs,
            BUILD=c.BUILD,
            OUT=c.OUT,
            DATA=c.DATA,
            Graph=compiler,
        ),
        patch.multiple(
            run, OUT=c.OUT, BUILD=c.BUILD, BOOK=c.BOOK, PREDICTIONS=c.DECISIONS
        ),
        patch.object(f, "BOOK", c.BOOK),
        old.tool_context(),
        c.previous.reader(),
    ):
        need(old is run.engine.p and run.journal.f.BOOK == c.BOOK, "different compiler")
        yield jobs


def check_one(job, metadata, raw, history):
    run.journal.check(job, history, raw)
    return run.check_ice(job, metadata, raw)


def fpga(jobs):
    c.OUT.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=3) as pool:
        attempts = run.journal.preserve(jobs, pool)
    data = {
        **c.FACTS,
        "book": f.hashfile(c.BOOK),
        "tools": {
            tool: subprocess.check_output(
                [tool, key], stderr=subprocess.STDOUT, text=True
            ).strip()
            for tool, key in [("yosys", "-V"), ("nextpnr-ice40", "--version")]
        },
        "jobs": {run.job_name(j): a for j, a in zip(jobs, attempts, strict=True)},
    }
    (c.OUT / "fpga.json").write_bytes(f.encoded(data))
    need(all(z["success"] for z in attempts), "incomplete FPGA attempts")
    verified = {}
    for j, a in zip(jobs, attempts, strict=True):
        verified[run.job_name(j)] = check_one(
            j,
            a,
            (c.OUT / run.signals.name(*j)).read_bytes(),
            (c.OUT / run.journal.status(j)).read_bytes(),
        )
    (c.OUT / "checked.json").write_bytes(f.encoded(verified))
    print(
        len(jobs),
        "FPGA controls and",
        3 * len(jobs),
        "route estimates checked",
        flush=True,
    )


def execute(jobs, stage, pre):
    old.flow.pdk(False)
    c.OUT.mkdir(parents=True, exist_ok=True)
    versions = run.engine.versions()
    mapping = stage == "map"
    need(mapping == (pre is None), "prior panel")
    if pre is not None:
        need(pre["tools"] == versions, "toolchain drift")
    prior = pre["observations"] if pre else None
    with ThreadPoolExecutor(max_workers=3) as pool:
        status = list(pool.map(lambda job: run.operate(job, stage, prior), jobs))
    observed = {}
    if mapping:
        ice = json.loads((c.OUT / "fpga.json").read_bytes())
    for j, ok in zip(jobs, status, strict=True):
        k = run.job_name(j)
        body = (c.OUT / (k + ".json")).read_bytes()
        item = run.decode(j, stage, body, prior[k] if prior else None)
        need(ok == ("failure" not in item), "failure disclosure")
        if mapping:
            item["fpga"] = ice["jobs"][k]["row"]
            item["snapshot"] = f.sha(body)
        observed[k] = item
    panel = {
        **c.FACTS,
        "tools": versions,
        "phase": stage,
        "book": f.hashfile(c.BOOK),
        "inputs": f.hashfile(c.HERE / "inputs.json"),
        "before": None if mapping else f.hashfile(c.DECISIONS),
        "observations": observed,
    }
    with (c.OUT / "panel.json").open("xb") as out:
        out.write(f.encoded(panel))
    print(len(observed), "attempts", status.count(False), "failures", flush=True)
    need(all(status), "incomplete stage")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=(*c.STAGES, "fpga"))
    options = parser.parse_args()
    import freeze_cutoff

    freeze_cutoff.verify()
    book, fit = c.read()
    preparation = None
    if options.stage in p.CONTEXTS:
        import receipts_cutoff

        preparation = receipts_cutoff.verify_forecast(book, fit)
    with assigned(book) as roster:
        if options.stage == "fpga":
            fpga(roster)
        else:
            execute(roster, options.stage, preparation)
