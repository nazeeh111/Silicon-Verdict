"""Test every active output position with the already frozen bus program."""

import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.carryspan import timing
from bench.carrytile import simulate
from bench.carrytile.targets import drive as inject
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import complete as C
from . import routes
from . import vectors as V

PUBLISHED = "77ac6e8d888d469f685a2a40b09efc549182d02a"
EXPECTED = "c789c73b1552ed89cd2690768d6665801fb0e69a528e8159a3b0ee70274304a0"


def stimulus():
    require(digest(C.LOCK.read_bytes()) == EXPECTED, "superseded stimuli")
    prediction = C.check()
    return {
        "steps.hex": prediction["steps.hex"],
        "masks.hex": prediction["masks.hex"],
        "stopped.sv": C.bench(),
    }


def exercise(program, net, folder):
    names = inject.registers(net)
    files, meta = simulate.sources(
        "routed", net, {**program, "terminals.vh": inject.terminals(names)}
    )
    args = meta["compile"]
    args[args.index(f"-DSTEPS={simulate.STEPS}")] = f"-DSTEPS={V.COUNT}"
    for name, buf in files.items():
        simulate.save(folder / name, buf)
    for step in ("compile", "run"):
        status = subprocess.run(
            meta[step], cwd=folder, timeout=2700, capture_output=True, check=False
        )
        require(
            status.returncode == 0,
            f"{step} error: {(status.stderr + status.stdout)[-600:]!r}",
        )
        meta[step + "_log"] = [digest(status.stdout), digest(status.stderr)]
    start = (
        f"PASS {V.FIRES} pulses {V.CLEAN} clean {C.TESTS} injections {C.SIZE} reads "
    )
    result = re.findall(
        "^" + re.escape(start) + r"(\d+) changed$", status.stdout.decode(), re.MULTILINE
    )
    require(len(result) == 1, "incomplete sweep")
    require(
        all((folder / k).read_bytes() == v for k, v in files.items()),
        "simulation rewrote inputs",
    )
    meta["changed"] = int(result[0])
    return (
        names,
        meta,
        (folder / "banks.bin").read_bytes(),
        (folder / "faults.bin").read_bytes(),
    )


def run(group, output, fetch):
    program = stimulus()
    verify(fetch)
    output.mkdir(exist_ok=False, parents=True)
    for mode in routes.GROUPS[group]:
        print(group, mode, "retention checks", flush=True)
        net = routes.source(group, mode, fetch)
        with TemporaryDirectory(dir=output.parent, ignore_cleanup_errors=True) as tmp:
            names, meta, normal, faults = exercise(program, net, Path(tmp))
        doc = {
            "schema": "sv-every-bit-v1",
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "mode": mode,
            "group": group,
            "freeze": EXPECTED,
            "published": PUBLISHED,
            "net": digest(net),
            "instances": names,
            "observer": meta,
            "normal": digest(normal),
            "faults": digest(faults),
        }
        for filename, payload in (
            ("reads.bin", normal),
            ("faults.bin", faults),
            ("full.json", formatted(doc)),
        ):
            simulate.save(output / (mode + "-" + filename), payload)
        print(
            mode,
            meta["changed"],
            "changed",
            len(normal),
            "ordinary bytes",
            len(faults),
            "injection and release bytes",
            flush=True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=routes.GROUPS)
    cli.add_argument("--output", type=Path, default=timing.REPORTS)
    cli.add_argument("--fetch", action="store_true")
    a = cli.parse_args()
    try:
        run(a.group, a.output, a.fetch)
    except Exception as exc:
        print(
            "::error title=Complete gate check::",
            type(exc).__name__,
            str(exc)[-460:].replace("\n", " "),
            flush=True,
        )
        raise
