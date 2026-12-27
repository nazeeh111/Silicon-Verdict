"""Build the exact complement of the earlier 110-source placement list."""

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
from ..remaining import population
from . import predict
from .decision import METHODS

BATCHES = tuple("abcdefghi")
REVISION = "d158cdeafa686be36d1e448e621e8745c0add86b"
SEAL = "b83a60720789f080fc2c1e40d7b714646cb3cfe844255f344f21bfd7d2158edf"
CHOICES = "22b084817efbad4f2009550ff66c370ca0a01c910831d8983ef58548927a1cdf"


def load():
    need(
        sha(predict.LOCK) == SEAL and sha(predict.TARGET) == CHOICES,
        "not the public decision set",
    )
    return predict.checked()


def partition(doc):
    ordered = sorted(doc["cases"])
    need(len(ordered) == 37, "unexpected menu count")
    sources = population.tasks()[1]
    batches = {}
    for ix, batch in enumerate(BATCHES):
        start = 4 * ix
        tasks = ordered[start : start + (5 if ix == 8 else 4)]
        queue = {}
        for task in tasks:
            jobs = doc["cases"][task]["jobs"]
            need(jobs == [task + "-" + name for name in METHODS], "candidate roster")
            queue.update({job: sources[job] for job in jobs})
        batches[batch] = queue
    need(
        len(set().union(*batches.values())) == sum(map(len, batches.values())) == 370,
        "missing or repeated task",
    )
    return batches


def identity(batch, tools):
    need(batch in BATCHES and tools["phase"] == batch, "wrong batch")
    root = predict.HERE
    paths = (
        "place.py",
        "place.sh",
        "attempts.py",
        "../route.py",
        "../../fanout/recipe.py",
        "../../fanout/audit.py",
    )
    return {
        "phase": batch,
        "tools": tools,
        "published": REVISION,
        "prediction": SEAL,
        "choices": CHOICES,
        "plan": predict.PLAN,
        "population": sha(population.FRAME),
        "source": {k: sha(root.parent / k) for k in synthesis.METHODS},
        "flow": {k: sha(root / k) for k in paths},
        "clock": sha(recipe.script().encode()),
    }


def run(batch, jobs, screen):
    asic.flow.pdk(False)
    output = engine.RECORDS
    output.mkdir(exist_ok=False, parents=True)
    script = recipe.install("route0")
    put(output / "tools.json", canonical(identity(batch, engine.toolchain(batch))))
    rows = {}
    for n, (job, (i, v, text)) in enumerate(jobs.items(), 1):
        with TemporaryDirectory(dir=BUILD, prefix="select-") as temp:
            folder = Path(temp)
            error = None
            try:
                route.collect(folder, i, v, text, screen[job], script)
            except (
                RuntimeError,
                ValueError,
                OSError,
                subprocess.SubprocessError,
            ) as exc:
                error = type(exc).__name__ + ": " + str(exc)
            # Preserve returned files even if an orientation was interrupted.
            files, length = synthesis.capture(
                batch, job, folder, text, error, {"tree.tcl": script.read_text()}
            )
            if error:
                print("Incomplete", job, error, flush=True)
                continue
            rows[job] = route.inspect(files, i, v, text, screen[job])
            print(batch, n, job, rows[job]["issues"], length, flush=True)
    need(rows.keys() == jobs.keys(), "partial route")
    put(output / "summary.json", canonical(rows))
    need(len(list(output.glob("*.json"))) == len(jobs) + 2, "wrong report inventory")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=BATCHES)
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    choices, before = load()
    selected = partition(choices)[args.batch]
    print(
        args.batch,
        len(selected),
        sorted({k.split("-")[0] for k in selected}),
        flush=True,
    )
    if not args.list:
        run(args.batch, selected, before)
