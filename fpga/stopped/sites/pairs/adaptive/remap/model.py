"""A second reading of every remapped transition from iCEbox expressions."""

from collections import Counter
from itertools import combinations

from .... import check, control, echo, network, simulate, transition
from ....check import formatted, need, sha
from ... import oracle
from . import synthesis as s

IMAGES = {
    "four": "b3527d5787cb4be4b8ff57aaf42c19322825d9921d65cf91b27278d32fb9adcd",
    "exchange4": "1dbbb26b701ec6a025ef635e96c3e24f7f118295d5735be06abb3679c2fc781b",
}
LOGIC = {
    "four": "03ee796e87a3daa29069d3fa36118bd661d160edff142d82a9b53a9a3e5d314c",
    "exchange4": "287bd17b91ce5ac44db650189d7fcf99364c320ccd5c7896672d433d8887f53f",
}


LINUX_LOGIC = {
    "four": "9e530bd002ae15c97193c6ddc894e2f0b7fc361a334c0c6e31120db510a5b8d9",
    "exchange4": "85f169487a11187e5eb5b0f1f3f38a3410e0131b75b843262a723be48da8d28a",
}


def identity(mode, origin):
    """An explicit build origin selects one registered pair, never a fallback."""
    if origin == "linux":
        from .hosts import LINUX

        return LINUX[mode], LINUX_LOGIC[mode]
    need(origin == "macos", "unregistered build host")
    return IMAGES[mode], LOGIC[mode]


class Gates(network.Network):
    """Use the earlier scalar grammar with separate image and count checks."""

    def __init__(self, mode, source, *, origin="macos"):
        need(sha(source) == identity(mode, origin)[1], "alternative image identity")
        self.regs, self.alias, self.gates, self.cache = {}, {}, {}, {}
        drivers = set(network.INPUTS)
        positions = set()
        for line in source.decode("ascii").splitlines():
            if not line or line.startswith(
                ("module ", "endmodule", "input ", "output ", "reg ", "wire ", "//")
            ):
                continue
            tag = None
            if m := network.GATE.fullmatch(line):
                name = m[1]
                need(m[2] == "LUT", "carry output")
                tag = (m[2], network.loc(m, 3))
                self.gates[name] = network.Gate(*tag, *network.parse(m[6]))
            elif m := network.REG.fullmatch(line):
                name = m[6]
                tag = ("FF", network.loc(m))
                self.regs[name] = network.Register(tag[1], m[4], m[5], m[7], m[8], m[9])
            elif m := network.ALIAS.fullmatch(line):
                name = m[4]
                tag = ("FF", network.loc(m))
                self.alias[name] = m[5]
            elif m := network.CONST.fullmatch(line):
                name = m[1]
                self.alias[name] = m[2]
            else:
                raise ValueError("unknown remapped equation " + line[:100])
            need(
                name not in drivers and tag not in positions, "nonunique logic resource"
            )
            drivers.add(name)
            if tag:
                positions.add(tag)
        need(
            Counter(v.clock for v in self.regs.values()) == {"CLK": 389, "BURST": 144},
            "clock count",
        )
        need(
            all(k in drivers for g in self.gates.values() for k in g.inputs),
            "unbound operand",
        )
        need(
            len(self.gates) == {"four": 1633, "exchange4": 1656}[mode],
            "decoded LUT count",
        )


def panel(net, report):
    owners = {k: set() for k in net.gates}
    for lane in report["lanes"]:
        for bit in lane["data"]["bits"]:
            for k in bit["nodes"]:
                owners[k].add(lane["address"])
    outputs = sorted(
        (k for k, v in owners.items() if len(v) >= 2),
        key=lambda q: (net.gates[q].kind, *net.gates[q].site),
    )
    return [
        {
            "q": k,
            "location": [net.gates[k].kind, *net.gates[k].site],
            "addresses": sorted(owners[k]),
        }
        for k in outputs
    ]


def population(n):
    return (
        [(0, 0)]
        + [(i, 0) for i in range(1, n + 1)]
        + list(combinations(range(1, n + 1), 2))
    )


def state(mode, root, *, origin="macos"):
    """Recover labels from passive data, including a complete pin-frame transcript."""
    s.pinned()
    data = (root / "post.v").read_bytes()
    image, logic = identity(mode, origin)
    need(sha(data) == logic, "decoded netlist")
    need(sha((root / "image.bin").read_bytes()) == image, "packed bitstream")
    for name, blob in s.inputs(mode, data).items():
        need((root / name).read_bytes() == blob, "probe association " + name)
    observed, arm = control.split((root / "observe.log").read_text())
    held, wire = simulate.read(observed)
    need(
        (root / "arm.bin").read_bytes() == arm
        and (root / "held.bin").read_bytes() == held
        and (root / "serial.bin").read_bytes() == wire,
        "capture mismatch",
    )
    mapping = check.bind(mode, check.sites(data), wire, held)
    labels = control.label(control.controls(data.decode("ascii")), arm, wire)
    need(
        (root / "arithmetic.json").read_bytes() == formatted(mapping)
        and (root / "inputs.json").read_bytes() == formatted(labels),
        "assignment mismatch",
    )
    return data, held, mapping, control.validate_labels(labels)


class Trial(transition.Trial):
    def __init__(self, mode, root, *, origin="macos"):
        self.mode = mode
        self.origin = origin
        self.image, self.logic = identity(mode, origin)
        self.source, held, self.mapping, self.inputs = state(mode, root, origin=origin)
        self.reduced = {"held.bin": held}
        self.net = Gates(mode, self.source, origin=origin)
        self.report = self.net.report(self.mapping)
        need(set(self.inputs) == set(self.report["clock_inputs"]), "control boundary")
        self.regs = [r["q"] for r in self.mapping]
        self.anchors = {r["q"]: transition.Q[r["bit"]] for r in self.mapping}
        for lane in self.report["lanes"]:
            for field in ("data", "enable", "reset"):
                entry = lane[field]
                need(
                    not entry["other_burst"]
                    and all(self.inputs.get(k) != "token" for k in entry["inputs"]),
                    "unexpected dependence on token or another lane",
                )
        self.echoes = echo.identify(self)
        self.state = echo.assignments(self, self.echoes)
        self.panel = panel(self.net, self.report)
        self.cases = population(len(self.panel))
        need(
            len(self.state) == 80 and len(self.panel) >= 2,
            "missing response or intervention",
        )


def responses(trial):
    """Invert outputs in the parsed graph, retaining fan-out and upstream effects."""
    gates = trial.net.gates
    for a, b in trial.cases:
        changed = {}
        try:
            for number in (a, b):
                if number:
                    wire = trial.panel[number - 1]["q"]
                    gate = gates[wire]
                    changed[wire] = gate
                    gates[wire] = gate._replace(tree=("!", gate.tree))
            bits = trial.updates(47, trial.state)
        finally:
            gates.update(changed)
        need(len(bits) == 80, "capture width")
        yield tuple(oracle.octets(bits[k : k + 8]) for k in range(0, 80, 8))


def audit(mode, root):
    trial = Trial(mode, root)
    report = trial.verify()
    proof = {
        **report,
        "sites": len(trial.panel),
        "cases": len(trial.cases),
        "echoes": trial.echoes,
        "panel": trial.panel,
    }
    print(
        mode,
        proof["byte_updates"],
        "byte transitions,",
        proof["sites"],
        "shared LUTs,",
        proof["cases"],
        "cases",
    )
    return proof
