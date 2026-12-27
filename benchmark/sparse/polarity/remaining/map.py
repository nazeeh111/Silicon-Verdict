"""Use the frozen synthesis fixture on precisely the unused tasks."""

import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.product import asic
from benchmark.product.sources import put

from ... import engine
from ...program import BUILD, canonical, need, sha
from .. import proof
from .. import synthesis as lab
from . import population as P

FRAME = "419191defafcf7fff4832ec6f74e39f85bd677418704b297765a0c970a5ab2b0"


def identity(phase, tools):
    need(sha(P.FRAME) == FRAME and phase in P.PARTS, "unexpected batch")
    return {
        "plan": P.PLAN,
        "registration": P.REG,
        "population": FRAME,
        "phase": phase,
        "tools": tools,
        "base": {k: sha(P.sample.HOME / k) for k in lab.METHODS},
        "additions": {
            k: sha(P.HOME / k) for k in ("population.py", "map.py", "map.sh")
        },
    }


def run(tag, logic):
    jobs = P.mappings(tag)
    need(len(jobs) == 160 and sha(P.FRAME) == FRAME, "lost job")
    if logic:
        for n, (label, (i, v, text)) in enumerate(jobs.items(), 1):
            folder = BUILD / "logic" / label
            folder.mkdir(parents=True)
            proof.simulate(folder, i, v, text)
            if not n % 10:
                print(tag, n, "verified simulations", flush=True)
        return
    asic.flow.pdk(False)
    output = engine.RECORDS
    output.mkdir(exist_ok=False, parents=True)
    put(output / "tools.json", canonical(identity(tag, engine.toolchain(tag))))
    rows = {}
    total = 0
    for n, (label, (i, v, text)) in enumerate(jobs.items(), 1):
        with TemporaryDirectory(dir=BUILD, prefix="unused-") as temp:
            root = Path(temp)
            error = None
            try:
                lab.implement(root, text)
                proof.pair(root, "net.v", P.sample.coefficients(i, v))
                engine.sta(root, "net.v", "tt")
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                error = str(exc)
            logs = engine.contents(BUILD / "logic" / label)
            files, size = lab.capture(
                tag,
                label,
                root,
                text,
                error,
                {"logic/" + k: d for k, d in logs.items()},
            )
            total += size
            if error:
                print("Failed", label, error, flush=True)
                continue
            rows[label] = lab.inspect(files, i, v, text)
            print(tag, n, label, total, "bytes", flush=True)
    need(rows.keys() == jobs.keys(), "partial mapping run")
    put(output / "summary.json", canonical(rows))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=P.PARTS)
    cli.add_argument("--simulate", action="store_true")
    a = cli.parse_args()
    run(a.phase, a.simulate)
