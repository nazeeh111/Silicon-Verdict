"""Run the real stopped-clock driver through both source RTL and the delivered netlist."""

import argparse
import gzip
import subprocess
from pathlib import Path

from firmware import stopped

from ..model import digest, dumps, loads, require, sha
from . import catalog, model

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LIBRARY = ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v")
FAULTS = ("short", "extra", "preflight")


def trials(mode):
    seen = set()
    for k, arm in sorted(catalog.read(mode)["vectors"].items()):
        if arm["group"] == "transfer":
            masks = range(16)
        else:
            masks = (0, 1, 2, 15) if arm["family"] == "product" else (0, 4, 8, 15)
        for mask in masks:
            header = model.packet(arm, mask)
            if header not in seen:
                seen.add(header)
                yield k, arm, mask


def vectors(mode):
    inputs = []
    lines = []
    clocks = reads = count = 0
    for tag, arm, mask in trials(mode):
        record = model.exercise(mode, arm, mask)
        words = []
        for op, release, cmd, value, reply in record:
            inputs.append(f"{count} {op} {release} {cmd} {value} {reply}\n")
            if op == 2:
                words.append(reply)
                reads += 1
            if op in (1, 3):
                clocks += 1 if op == 1 else 2
        require(
            len(words) == 256 and sum(t[0] == 3 for t in record) == 1,
            "stopped scans " + tag,
        )
        lines.append(f"SCAN {count} {bytes(words).hex()}\n")
        count += 1
    lines.append(f"DONE {count} {len(inputs)} {reads} {clocks}\n")
    return (
        "".join(inputs).encode(),
        "".join(lines).encode(),
        {
            "tests": count,
            "actions": len(inputs),
            "read_bytes": reads,
            "edges": clocks,
            "catalog": catalog.KEY,
            "bench": sha(HERE / "wires.sv"),
            "driver": sha(Path(stopped.__file__)),
            "model": sha(Path(model.__file__)),
            "transport": sha(Path(model.mixed.__file__)),
        },
    )


def roots(mode, fetch):
    dossier = ROOT.parent
    if ROOT.name == "operator" and (dossier / "review.json").is_file():
        meta = loads((dossier / "review.json").read_bytes())
        require(
            meta["layout"] == mode
            and meta["approved_for_submission"] is False
            and meta["decision"] == "HOLD",
            "different review",
        )
        return (
            {k: (dossier / "models" / k).read_bytes() for k in LIBRARY},
            {
                "source": (dossier / "source/src/project.v").read_bytes(),
                "routed": (dossier / "models/routed.v").read_bytes(),
            },
            meta["rtl_sha256"],
        )
    from characterization import library
    from manufacturing.panels import bounds
    from manufacturing.records import from_zip, tree

    library.verify(fetch)
    files = bounds.package(mode, fetch)[0]
    receipt = bounds.locations(mode)[1] / (mode + "-report.json")
    report = loads(receipt.read_bytes())
    blob = tree(report["run_receipt"]["kit_tree"], fetch)["tt_submission.zip"]
    require(digest(blob) == report["kit_sha256"], "original kit")
    return (
        {k: (library.CMOS / "verilog" / k).read_bytes() for k in LIBRARY},
        {
            "source": from_zip(blob)["src/project.v"],
            "routed": files["submission/tt_um_silicon_verdict.v"],
        },
        report["rtl_sha256"],
    )


def execute(mode, folder, fetch=False):
    inputs, expected, stats = vectors(mode)
    print(mode, "commands", stats["tests"], "reads", stats["read_bytes"], flush=True)
    files, versions, rtl = roots(mode, fetch)
    require(
        digest(versions["source"]) == rtl
        and digest(versions["routed"]) == catalog.read(mode)["netlist"],
        "design binding",
    )
    folder.mkdir(exist_ok=False, parents=True)
    for k, b in files.items():
        (folder / k).write_bytes(b)
    (folder / "wires.sv").write_bytes((HERE / "wires.sv").read_bytes())
    trial = folder / "records.txt"
    trial.write_bytes(inputs)
    observations = {}
    for kind, body in versions.items():
        (folder / "design.v").write_bytes(body)
        macros = ["-DGL_TEST", "-DFUNCTIONAL", "-DSIM"] if kind == "routed" else []
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "stopped_wires",
                *macros,
                "-o",
                kind + ".vvp",
                *LIBRARY,
                "design.v",
                "wires.sv",
            ],
            cwd=folder,
            check=True,
            timeout=1800,
        )
        for fault in (*FAULTS, None):
            if fault == "preflight":
                chunks = inputs.splitlines(keepends=True)
                first = next(j for j, t in enumerate(chunks) if t.split()[1] == b"2")
                fields = chunks[first].split()
                fields[-1] = str(int(fields[-1]) ^ 1).encode()
                chunks[first] = b" ".join(fields) + b"\n"
                trial.write_bytes(b"".join(chunks))
            try:
                proc = subprocess.run(
                    ["vvp", kind + ".vvp", *(["+" + fault] if fault else [])],
                    cwd=folder,
                    check=False,
                    timeout=10800,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                )
            finally:
                if fault == "preflight":
                    trial.write_bytes(inputs)
            log = proc.stdout
            if fault:
                require(
                    proc.returncode != 0 and b"read mismatch case=0 " in log,
                    "fault did not cause read mismatch",
                )
            else:
                require(
                    proc.returncode == 0
                    and log.startswith(expected)
                    and all(
                        x.startswith(b"wires.sv:") and b"$finish called" in x
                        for x in log[len(expected) :].splitlines()
                    ),
                    "bus replay failed " + log[-140:].decode(errors="replace"),
                )
                observations[kind] = digest(log[: len(expected)])
            print(mode, kind, fault or "passed", flush=True)
    doc = {
        "evidence": "logic_simulation",
        "physical": False,
        "approved": False,
        "layout": mode,
        **stats,
        "stimulus": digest(inputs),
        "readback": observations,
        "faults": list(FAULTS),
        "cells": {t: digest(b) for t, b in files.items()},
        "netlist": digest(versions["routed"]),
        "source": rtl,
    }
    require(len(set(observations.values())) == 1, "mismatched design replies")
    (folder / "scans.txt.gz").write_bytes(gzip.compress(expected, mtime=0))
    (folder / "result.json").write_text(dumps(doc) + "\n")
    return doc


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("layout", choices=catalog.LAYOUTS)
    p.add_argument("directory", type=Path)
    p.add_argument("--fetch", action="store_true")
    x = p.parse_args()
    print(dumps(execute(x.layout, x.directory, x.fetch)))
