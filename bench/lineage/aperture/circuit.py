"""Apply the established transient closure to the 400-flop practice layout."""

import re

from characterization.exercise.model import Net
from characterization.transient.reduce import Circuit
from manufacturing import monitor
from manufacturing.records import TOP, digest, require


class Johnson(Net):
    def __init__(self, raw):
        super().__init__(raw, 400)
        # Keep all six clock balancing loads in the receiver inventory. They have
        # no connected output, so never recurse through them as signal sources.
        for name, wire in re.findall(
            r"^ sg13cmos5l_buf_\d+ (clkload\d+) \(\.A\(([^()]+)\)\);",
            raw.decode(),
            re.MULTILINE,
        ):
            require(name in self.kind and name not in self.pins, "clock load")
            self.pins[name] = {"A": wire}
            self.out[name] = None
        require(
            sum(v is None for v in self.out.values()) == 6,
            "expected six clock balancing buffers",
        )
        self.registers = {
            g: (self.pins[g]["Q"], self.pins[g])
            for g, q in self.out.items()
            if q == "Q"
        }
        require(len(self.registers) == 400, "lost storage")


def sources(doc, fetch=False):
    origin, files = monitor.inspect("later", fetch)
    ref = monitor.validated()["later"]
    require(all(ref[k] == v for k, v in origin.items()), "different layout receipt")
    verilog = files["submission/" + TOP + ".v"]
    rc = files["submission/" + TOP + ".nom.spef"]
    return inputs(doc, verilog, rc, ref)


def inputs(doc, verilog, rc, ref):
    require(
        digest(verilog) == ref["netlist_sha256"]
        and digest(rc) == ref["spef_sha256"]
        and doc["gds_sha256"] == ref["gds_sha256"],
        "input provenance",
    )
    return ref, verilog, None, rc


def labels(trial):
    bit = (trial["stimulus"][1] ^ trial["stimulus"][3]).bit_length() - 1
    require(bit in (1, 3) and len(set(trial["lanes"])) == 4, "wrong stimulus")
    targets = [f"lane_{i}.sampled[7]" for i in trial["lanes"]]
    refs = [f"lane_{i}.sampled[{bit}]" for i in (1, 14)]
    monitor_bits = [f"monitor.{n}[{i}]" for n in ["hi", "lo"] for i in range(7)] + [
        "edges[3]",
        "edges[7]",
    ]
    return targets, refs, monitor_bits


def create(files, trial):
    targets, refs, monitor_bits = labels(trial)
    roots = targets + refs + monitor_bits
    circuit = Circuit(files, roots, network=Johnson, expected=400)
    require(set(roots) <= circuit.state.keys(), "missing root")
    require(
        all(s in roots or not (".sampled[" in s) for s in circuit.state),
        "unrelated capture",
    )
    return circuit
