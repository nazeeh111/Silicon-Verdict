"""Run both orientations on whole menus, in the order of the published union."""

import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.product import asic
from benchmark.product.sources import put

from ... import engine
from ...fanout import recipe
from ...program import BUILD, canonical, need, sha
from .. import route, synthesis
from . import population as P
from . import predict

REVISION = "8bca2ff28e756df6230af0d1ea00246c1ad5a173"
SEAL = "c8af46b0cc7771fdac56084c132a3f4d195e4a2ddec508c3f1732a4163fc644d"
BALLOTS = "d4d1404f1ecfa3dc377ae68e8e0e98279c703be309af8d779c63b6b7e95d6849"
GROUPS = ("a", "b", "c")


def load():
    need(sha(predict.LOCK) == SEAL and sha(predict.PRED) == BALLOTS, "different freeze")
    return predict.check()


def partition(doc):
    distinct = P.tasks()[1]
    required = [
        n
        for n, c in sorted(doc["cases"].items())
        if any(
            c["votes"][k]["chosen"] != c["votes"]["mapped"]["chosen"]
            for k in predict.RULES
        )
    ]
    need(
        required == doc["required"] and len(required) == 11, "not the registered union"
    )
    batches = {}
    for index, phase in enumerate(GROUPS):
        jobs = [
            j
            for n in required[4 * index : 4 * (index + 1)]
            for j in doc["cases"][n]["jobs"]
        ]
        group = {j: distinct[j] for j in jobs}
        need(len(group) == len(jobs), "duplicate source")
        batches[phase] = group
    menu = {j for j in distinct if j.split("-")[0] in required}
    need(
        set().union(*batches.values()) == menu
        and len(menu) == sum(map(len, batches.values())) == 110,
        "missing or unrequested candidate",
    )
    return batches


def identity(phase, tools):
    need(phase in GROUPS, "non-placement phase")
    return {
        "phase": phase,
        "plan": P.PLAN,
        "population": sha(P.FRAME),
        "tools": tools,
        "method": route.identity(phase, tools),
        "choices": BALLOTS,
        "prediction": SEAL,
        "published": REVISION,
        "programs": {
            p: sha(P.HOME / p)
            for p in ("place.py", "place.sh", "audit.py", "predict.py")
        },
    }


def place(phase, jobs, screen):
    asic.flow.pdk(False)
    output = engine.RECORDS
    output.mkdir(exist_ok=False, parents=True)
    script = recipe.install("route0")
    put(output / "tools.json", canonical(identity(phase, engine.toolchain(phase))))
    rows = {}
    size = 0
    for n, (job, (i, v, text)) in enumerate(jobs.items(), 1):
        with TemporaryDirectory(dir=BUILD, prefix="select-") as temp:
            folder = Path(temp)
            error = None
            try:
                route.collect(folder, i, v, text, screen[job], script)
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                error = str(exc)
            files, length = synthesis.capture(
                phase, job, folder, text, error, {"tree.tcl": script.read_text()}
            )
            size += length
            if error:
                print("Failed", job, error, flush=True)
                continue
            merged = route.inspect(files, i, v, text, screen[job])
            rows[job] = merged
            print(phase, n, job, merged["issues"], size, "bytes", flush=True)
    need(rows.keys() == jobs.keys(), "partial route")
    put(output / "summary.json", canonical(rows))
    need(len(list(output.glob("*.json"))) == len(jobs) + 2, "unknown jobs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=GROUPS)
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    choices, prior = load()
    selected = partition(choices)[args.phase]
    print(
        args.phase,
        len(selected),
        sorted({k.split("-")[0] for k in selected}),
        flush=True,
    )
    if not args.list:
        place(args.phase, selected, prior)
