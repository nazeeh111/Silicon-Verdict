"""Run functional Icarus fault trials and paired internal-port observations."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.carryspan import timing
from asic.carrytile import probe
from asic.carrytile.density78 import audit as shared
from asic.carrytile.density82 import audit as second
from bench.carrytile import simulate
from bench.carrytile.targets import drive as inject
from characterization.library import verify
from firmware import carrytile
from manufacturing.records import digest, formatted, require

from . import routes
from . import vectors as V

FROZEN = "89fecfadfda97737bedf1e3918eaf74b70c4126c"
HASH = "2de548a6c972ba054af8a57df9f2c090e79bd8ea31e553139e92b5abc2bab158"


def exercise(net, names, root, streams):
    inputs = {
        "steps.hex": streams["steps.hex"],
        "masks.hex": streams["masks.hex"],
        "stopped.sv": V.bench(),
        "terminals.vh": inject.terminals(names),
    }
    files, meta = simulate.sources("routed", net, inputs)
    args = meta["compile"]
    args[args.index(f"-DSTEPS={simulate.STEPS}")] = f"-DSTEPS={V.COUNT}"
    for name, buf in files.items():
        simulate.save(root / name, buf)
    for step in ("compile", "run"):
        action = subprocess.run(
            meta[step], cwd=root, capture_output=True, timeout=2400, check=False
        )
        require(
            action.returncode == 0,
            f"{step}: {(action.stderr + action.stdout)[-800:]!r}",
        )
        meta[step + "_log"] = [digest(action.stdout), digest(action.stderr)]
    prefix = (
        f"PASS {V.FIRES} pulses {V.CLEAN} clean {V.TESTS} injections {V.FORCED} reads "
    )
    labels = re.findall(
        "^" + re.escape(prefix) + r"(\d+) changed$",
        action.stdout.decode(),
        re.MULTILINE,
    )
    require(len(labels) == 1, "incomplete retention simulation")
    meta["changed"] = int(labels[0])
    require(
        all((root / name).read_bytes() == buf for name, buf in files.items()),
        "simulation edited sources",
    )
    return meta, (root / "banks.bin").read_bytes(), (root / "faults.bin").read_bytes()


def capture(group, mode, net, basis, output, streams):
    names = inject.registers(net)
    with TemporaryDirectory(dir=output.parent, ignore_cleanup_errors=True) as tmp:
        meta, normal, forced = exercise(net, names, Path(tmp), streams)
    label = mode + "-"
    simulate.save(output / (label + "reads.bin"), normal)
    simulate.save(output / (label + "faults.bin"), forced)
    print(mode, len(normal), len(forced), meta["changed"], "visible", flush=True)
    test = probe.bench(basis["names"])
    if group == routes.TRANSFER:
        with TemporaryDirectory(dir=output.parent, ignore_cleanup_errors=True) as tmp:
            original = probe.execute(Path(tmp), net, test, *carrytile.commands())
        basis.update(banks=original["BANK"], pins=original["PORTS"])
        simulate.save(output / (label + "basis.json"), formatted(basis))
    routes.audit_basis(group, mode, basis)
    require(digest(net) == basis["net"], "probe identity")
    with TemporaryDirectory(dir=output.parent, ignore_cleanup_errors=True) as tmp:
        result = probe.execute(
            Path(tmp),
            net,
            test,
            streams["commands.txt"],
            json.loads(streams["expected.json"]),
        )
    doc = {
        "schema": "sv-complement-capture-v1",
        "group": group,
        "mode": mode,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "registration": FROZEN,
        "freeze": HASH,
        "basis": digest(formatted(basis)),
        "net": digest(net),
        "bench": digest(test),
        "instances": names,
        "normal": digest(normal),
        "faults": digest(forced),
        "simulator": meta,
        "pins": result["PORTS"],
        "banks": result["BANK"],
    }
    simulate.save(output / (label + "result.json"), formatted(doc))
    print(mode, len(doc["pins"]), "internal-port vectors", flush=True)


def run(group, output, fetch):
    require(V.verify() == HASH, "different probes")
    verify(fetch)
    streams = V.streams()
    output.mkdir(parents=True, exist_ok=False)
    if group == routes.TRANSFER:
        take, raw = shared.inputs(routes.second, second.PIN, second.SOURCE, True, fetch)
    for mode in routes.GROUPS[group]:
        print(group, mode, "retrieving exact prior wires", flush=True)
        net = routes.source(group, mode, fetch)
        basis = (
            routes.earlier(mode)
            if group == routes.ORIGINAL
            else routes.baseline(mode, net, raw, take)
        )
        capture(group, mode, net, basis, output, streams)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=routes.GROUPS)
    cli.add_argument("--output", type=Path, default=timing.REPORTS)
    cli.add_argument("--fetch", action="store_true")
    opt = cli.parse_args()
    try:
        run(opt.group, opt.output, opt.fetch)
    except Exception as e:
        print(
            "::error title=Gate test::",
            type(e).__name__,
            str(e)[-420:].replace("\n", " "),
            flush=True,
        )
        raise
