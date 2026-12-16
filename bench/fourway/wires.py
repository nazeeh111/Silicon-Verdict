"""Drive each distinct trial through both exact one-tile implementations.

The fixed-duration waits settle logic only. A readback cannot measure timing.
"""

import argparse
import gzip
import subprocess
from pathlib import Path

from firmware import fourway as fw
from firmware import one_tile

from ..model import digest, dumps, loads, require, sha
from . import capture, catalog

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LIBRARY = ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v")
FAULTS = ("short", "extra", "preflight")
BENCH = HERE.parent / "mixed/wires.sv"


class Bus:
    def __init__(self, mode, arm, mask):
        self.mode, self.arm, self.mask = mode, arm, mask
        self.actions = []
        self.live = False
        self.state = None

    def begin(self):
        self.live = True
        self.actions.append((0, 0, 0, 0, 0))
        return "ready_low"

    def slow(self, release, cmd, value):
        require(self.live, "unclaimed bus")
        self.actions.append((1, int(release), cmd, value, 0))
        if not release:
            require(cmd == value == 0, "reset")
            self.state = None
        elif cmd == 31:
            require(value == self.arm["b"], "preload")
            self.state = -1
        elif cmd == 48:
            require(value == self.arm["a"] and self.state == -1, "arm")
            self.state = 0
        else:
            require(
                cmd == 32 + self.mask
                and value == self.arm["a"]
                and self.state in (0, 1, 2),
                "preflight",
            )
            self.state += 1

    def read(self, index):
        require(self.live and self.state in (0, 1, 2, 3), "read while unarmed")
        state = capture.expected(self.mode, self.arm, self.mask, self.state)
        self.actions.append((2, 0, index, 0, state[index]))
        return state[index]

    def pair(self, cmd, value, period):
        require(
            self.state == 0
            and cmd == 32 + self.mask
            and value == self.arm["a"]
            and period == 80000,
            "pair",
        )
        self.actions.append((3, 0, cmd, value, 0))
        self.state = 2
        return b"logic only"

    def isolate(self):
        self.actions.append((4, 0, 0, 0, 0))
        self.live = False
        return "isolated"


def trials(mode):
    packets = {}
    for tag, arm in sorted(catalog.read()["vectors"].items()):
        masks = (
            range(16) if arm["group"] != "shared" or tag in catalog.ALIASES else (15,)
        )
        for mask in masks:
            tx = capture.command(mode, arm, mask)
            if tx not in packets:
                packets[tx] = [arm, mask, []]
            packets[tx][2].append(tag)
    require(
        len({t for _, _, tags in packets.values() for t in tags}) == 851,
        "missing candidates",
    )
    return packets


def vectors(mode):
    commands = []
    scans = []
    edges = 0
    packets = trials(mode)
    for i, (tx, (arm, mask, _)) in enumerate(packets.items()):
        adapter = Bus(mode, arm, mask)
        reads = []
        result = one_tile.execute(
            adapter,
            mode,
            tx,
            80000,
            lambda tag, v, bucket=reads: bucket.append((tag, v)),
        )
        require(
            not adapter.live
            and not result["mismatch"]
            and [name for name, _ in reads]
            == [name for name, _ in capture.template(mode)],
            "scan script",
        )
        values = []
        for op, r, c, a, q in adapter.actions:
            commands.append(f"{i} {op} {r} {c} {a} {q}\n")
            if op == 2:
                values.append(q)
            if op in (1, 3):
                edges += 1 if op == 1 else 2
        require(
            len(values) == 256 and sum(row[0] == 3 for row in adapter.actions) == 1,
            "trial",
        )
        scans.append(f"SCAN {i} {bytes(values).hex()}\n")
    cases = len(packets)
    scans.append(f"DONE {cases} {len(commands)} {cases * 256} {edges}\n")
    return (
        "".join(commands).encode(),
        "".join(scans).encode(),
        {
            "tests": cases,
            "actions": len(commands),
            "read_bytes": cases * 256,
            "edges": edges,
            "catalog": catalog.KEY,
            "bench": sha(BENCH),
            "transport": sha(Path(fw.__file__)),
            "driver": sha(Path(one_tile.__file__)),
            "scoreboard": sha(Path(capture.__file__)),
        },
    )


def roots(mode, fetch):
    dossier = ROOT.parent
    if ROOT.name == "operator" and (dossier / "review.json").is_file():
        info = loads((dossier / "review.json").read_bytes())
        require(
            info["layout"] == mode
            and info["decision"] == "HOLD"
            and info["approved_for_submission"] is False,
            "wrong package",
        )
        return (
            {k: (dossier / "models" / k).read_bytes() for k in LIBRARY},
            {
                "source": (dossier / "source/src/project.v").read_bytes(),
                "routed": (dossier / "models/routed.v").read_bytes(),
            },
            info["rtl_sha256"],
        )
    from manufacturing.panels import vault
    from manufacturing.records import from_zip

    data = vault.read(mode, fetch=fetch)
    source = data["source/src/project.v"]
    net = from_zip(data["original/tt_submission.zip"])[
        "tt_submission/tt_um_silicon_verdict.v"
    ]
    return (
        {k: data["models/" + k] for k in LIBRARY},
        {"source": source, "routed": net},
        digest(source),
    )


def execute(mode, folder, fetch=False):
    inputs, expected, stats = vectors(mode)
    print(mode, "commands", stats["tests"], "reads", stats["read_bytes"], flush=True)
    files, versions, rtl = roots(mode, fetch)
    require(
        digest(versions["source"]) == rtl
        and digest(versions["routed"]) == catalog.read()["layouts"][mode]["netlist"],
        "design binding",
    )
    folder.mkdir(exist_ok=False, parents=True)
    for k, b in files.items():
        (folder / k).write_bytes(b)
    (folder / "wires.sv").write_bytes(BENCH.read_bytes())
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
