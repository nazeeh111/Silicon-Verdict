"""Run the same stopped-clock transactions against RTL and routed gates.

All times in the testbench serve logic simulation only. Neither execution
nor replay of this module connects to instruments or gives hardware approval.
"""

import argparse
import json
import subprocess
from pathlib import Path

from bench.fourway import catalog, wires
from bench.model import digest, require, sha
from firmware import fourway, one_tile

from . import graph

HERE = Path(__file__).resolve().parent
OUT = HERE / "records"
FAILURES = ("short", "extra", "missed_write", "wrong_arithmetic")


def probes():
    words = {}
    for tag, row in sorted(catalog.read()["vectors"].items()):
        if row["group"] == "shared":
            words.setdefault((row["a"], row["b"]), []).append(tag)
    require(
        len(words) == 626 and sum(map(len, words.values())) == 818, "probe coverage"
    )
    return words


class Program:
    """Independent register scoreboard for the adapter used by firmware."""

    def __init__(self, mode, policy, a, b):
        self.a = a
        self.b = b
        self.code = [(31, b)] + ([(19, 1)] if policy == "private" else []) + [(48, a)]
        self.scores = graph.state(mode, policy, a, b)
        self.actions = []
        self.reads = []
        self.pending = None
        self.edges = None
        self.burst = False

    def begin(self):
        require(not self.actions, "reused transaction")
        self.actions.append((0, 0, 0, 0, 0))
        return "ready_low"

    def slow(self, enable, op, value):
        if not enable:
            require(
                not self.burst and op == value == 0 and not self.pending, "unsafe reset"
            )
            self.pending = list(self.code)
            self.edges = 0
        elif self.pending:
            require(self.pending.pop(0) == (op, value), "incorrect preparation")
        else:
            require(
                (op, value) == (47, self.a) and self.edges in (0, 1, 2),
                "slow instruction",
            )
            self.edges += 1
        self.actions.append((1, int(enable), op, value, 0))

    def read(self, addr):
        require(
            self.pending == []
            and self.edges in (0, 1, 2, 3)
            and addr == len(self.reads) % 16,
            "read order",
        )
        result = self.scores[self.edges][addr]
        self.reads.append(result)
        self.actions.append((2, 0, addr, 0, result))
        return result

    def pair(self, cmd, value, period):
        require(
            not self.burst
            and self.pending == []
            and self.edges == 0
            and (cmd, value, period) == (47, self.a, 80000),
            "invalid pair",
        )
        self.burst = True
        self.edges = 2
        self.actions.append((3, 0, cmd, value, 0))
        return b"synthetic edges"

    def isolate(self):
        self.actions.append((4, 0, 0, 0, 0))
        return "isolated"


def simulate_case(mode, policy, a, b):
    dut = Program(mode, policy, a, b)
    tx = graph.packet(mode, policy, a, b)
    reply = one_tile.execute(dut, mode, tx, 80000, lambda *args: None)
    require(
        reply == {"same": True, "controls": True, "mismatch": []}
        and dut.burst
        and len(dut.reads) == 256
        and bytes(dut.reads[-32:]) == dut.scores[2] * 2
        and fourway.reply(mode, tx)[11:27] == dut.scores[2],
        "wrong trial",
    )
    return dut


def vectors(mode):
    commands = []
    scans = []
    edges = counter = 0
    index = []
    for (a, b), tags in probes().items():
        # Deliberately put the override case first to exercise the missed-write control.
        for policy in ("private", "broadcast"):
            trial = simulate_case(mode, policy, a, b)
            for op, r, c, v, w in trial.actions:
                commands.append(f"{counter} {op} {r} {c} {v} {w}\n")
                edges += {1: 1, 3: 2}.get(op, 0)
            scans.append(f"SCAN {counter} {bytes(trial.reads).hex()}\n")
            index.append([counter, policy, a, b, tags])
            counter += 1
    require(
        index[0][1] == "private" and index[0][3] != 1 and counter == 1252,
        "fault stimulus",
    )
    scans.append(f"DONE {counter} {len(commands)} {256 * counter} {edges}\n")
    inputs = "".join(commands).encode()
    output = "".join(scans).encode()
    return (
        inputs,
        output,
        {
            "schema": "sv-preload-bus-1",
            "layout": mode,
            "evidence": "asic_logic_simulation",
            "physical": False,
            "approved": False,
            "registered_probes": 818,
            "words": 626,
            "transactions": counter,
            "commands": len(commands),
            "scan_bytes": 256 * counter,
            "edges": edges,
            "stimulus": digest(inputs),
            "scans": digest(output),
            "trial_index": digest(json.dumps(index, separators=(",", ":")).encode()),
            "catalog": catalog.KEY,
            "bench": sha(wires.BENCH),
            "firmware": sha(Path(one_tile.__file__)),
            "compiler": sha(Path(fourway.__file__)),
            "rejected_per_version": list(FAILURES),
        },
    )


def corrupted(inputs, fault):
    if fault not in ("missed_write", "wrong_arithmetic"):
        return inputs
    lines = inputs.splitlines(keepends=True)
    if fault == "missed_write":
        lines.pop(lines.index(b"0 1 1 19 1 0\n"))
    else:
        i = next(j for j, line in enumerate(lines) if line.startswith(b"0 3 "))
        fields = lines[i + 7].split()
        require(fields[:4] == [b"0", b"2", b"0", b"6"], "fault location")
        fields[-1] = str(int(fields[-1]) ^ 1).encode()
        lines[i + 7] = b" ".join(fields) + b"\n"
    return b"".join(lines)


def replay(mode, dest=None):
    inputs, expected, result = vectors(mode)
    lib, versions, rtl = wires.roots(mode, False)
    require(
        digest(versions["source"]) == rtl
        and digest(versions["routed"]) == catalog.read()["layouts"][mode]["netlist"],
        "wrong netlist",
    )
    result["designs"] = {k: digest(v) for k, v in versions.items()}
    result["cells"] = {k: digest(v) for k, v in lib.items()}
    if dest is not None:
        dest.mkdir(parents=True, exist_ok=False)
        for k, v in lib.items():
            (dest / k).write_bytes(v)
        (dest / "wires.sv").write_bytes(wires.BENCH.read_bytes())
        for name, data in versions.items():
            (dest / (name + ".v")).write_bytes(data)
            macros = ["-DGL_TEST", "-DFUNCTIONAL", "-DSIM"] if name == "routed" else []
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-s",
                    "stopped_wires",
                    *macros,
                    "-o",
                    name + ".vvp",
                    *wires.LIBRARY,
                    name + ".v",
                    "wires.sv",
                ],
                cwd=dest,
                check=True,
                timeout=1800,
            )
            for fault in (*FAILURES, None):
                (dest / "records.txt").write_bytes(corrupted(inputs, fault))
                controls = ["+" + fault] if fault in ("short", "extra") else []
                p = subprocess.run(
                    ["vvp", name + ".vvp", *controls],
                    cwd=dest,
                    capture_output=True,
                    check=False,
                    timeout=5400,
                )
                raw = p.stdout + p.stderr
                (dest / f"{name}-{fault or 'pass'}.log").write_bytes(raw)
                if fault:
                    require(
                        p.returncode != 0 and b"read mismatch case=0 " in raw,
                        "undetected " + fault,
                    )
                    if fault in ("missed_write", "wrong_arithmetic"):
                        address = 3 if fault == "missed_write" else 6
                        require(
                            f" address={address} ".encode() in raw, "wrong failing byte"
                        )
                else:
                    require(
                        p.returncode == 0
                        and raw.startswith(expected)
                        and all(
                            line.startswith(b"wires.sv:") and b"$finish called" in line
                            for line in raw[len(expected) :].splitlines()
                        ),
                        "wrong readout " + repr(raw[-130:]),
                    )
                print(mode, name, fault or "passed", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=graph.MODES)
    parser.add_argument("--run", type=Path, help="run Icarus in a fresh directory")
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    data = replay(args.mode, args.run)
    encoded = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()
    path = OUT / ("bus-" + args.mode + ".json")
    if args.record:
        require(args.run is not None, "rerun for a new record")
        with path.open("xb") as out:
            out.write(encoded)
    require(path.read_bytes() == encoded, "bus receipt differs")
    print(
        "Tested" if args.run else "Reconstructed",
        data["transactions"],
        "transactions",
        data["scan_bytes"],
        "read bytes per version",
        digest(encoded),
    )


if __name__ == "__main__":
    main()
