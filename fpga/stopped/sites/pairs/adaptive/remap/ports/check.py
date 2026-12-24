"""Standalone verifier for the two cross-platform netlist correspondences.

Uses the pinned Verilog and passive labels, never the intervention tables
or the graph matcher. Run with python3 -IB check.py. Only the scalar
conditional grammar observed in these four decoded files is accepted.
"""

import io
import json
import re
import tarfile
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = "f9705fccc3a82c53d807b0cafb5759f52f6e2c96472ae16980cb97332cd1a359"
HASHES = {
    "four": (
        "2c93d4b51b61b593934b9cd9f8aa48d09a63da0f9bffd8d79ded6104bb8055b4",
        "668a6c42e355a6db5d6ae8d6eaec68cb9af9b236664e1ef2e996b2b612cd0cb8",
        "616e71402d5ae1f20b8a33f8d811649df15ce68f26c716c1798228fad183c8e1",
    ),
    "exchange4": (
        "76fb9531016b38416b421890e6244cb72b48395461a723a1ff31833870c5654e",
        "78dfac7743116eab42f237ff74cf4930325f88d3fb2edde814f71b8aa56c2c3d",
        "085eb92eeae1214d0735942ce0f57643a2fe32d787133581cec8b85f56f97c72",
    ),
}
OUTPUTS = ("TX", "LEDR_N", "LEDG_N")
INPUTS = ("RX", "BTN_N", "CLK", "BURST")
SYMBOL = r"(?:n\d+|[A-Z_]+)"
TOKEN = re.compile(r"1'b[01]|[?!:()]|" + SYMBOL)


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(b):
    return sha256(b).hexdigest()


def values(expr, mapping, pins):
    """Evaluate the full truth vector by reducing innermost multiplexers."""
    slots = 1 << len(pins)
    mask = (1 << slots) - 1
    lookup = {"1'b0": 0, "1'b1": mask}
    for pos, key in enumerate(pins):
        lookup[key] = sum(1 << j for j in range(slots) if j & (1 << pos))
    tokens = TOKEN.findall(expr)
    need("".join(tokens) == expr.replace(" ", ""), "expression grammar")
    stack = []
    for t in tokens:
        if t in ("(", "?", ":", "!"):
            stack.append(t)
            continue
        if t == ")":
            no = stack.pop()
            need(stack.pop() == ":", "mux else")
            yes = stack.pop()
            need(stack.pop() == "?", "mux then")
            cond = stack.pop()
            need(stack.pop() == "(", "mux start")
            val = (yes & cond) | (no & (mask ^ cond))
        else:
            val = lookup[mapping(t)]
        while stack and stack[-1] == "!":
            val ^= mask
            stack.pop()
        stack.append(val)
    need(len(stack) == 1 and type(stack[0]) is int, "expression end")
    return stack[0]


class Circuit:
    def __init__(self, files):
        self.source = files["post.v"]
        self.gates = {}
        self.sites = {}
        self.regs = {}
        self.alias = {}
        declared = {}
        for line in self.source.decode("ascii").splitlines():
            if not line or line.startswith(
                ("module ", "input ", "output ", "wire ", "endmodule")
            ):
                continue
            if line.startswith("reg "):
                for field in line[4:-1].split(", "):
                    name, zero = field.split(" = ")
                    need(zero == "0" and name not in declared, "initialization")
                    declared[name] = 0
            elif line.startswith("assign "):
                left, right = line[7:-1].split(" = ")
                tag, rhs = right.split(" */ ")
                start, kind, x, y, z = tag.split()
                need(
                    start == "/*" and kind == "LUT" and left not in self.gates,
                    "LUT assignment",
                )
                self.sites[left] = tuple(map(int, (x, y, z)))
                self.gates[left] = rhs
            else:
                tag, rest = line[:-1].split(" */ ")
                need(tag.startswith("/* FF "), "cell")
                if rest.startswith("assign "):
                    key, val = rest[7:].split(" = ")
                    need(key not in self.alias, "bypass alias")
                    self.alias[key] = val
                    continue
                m = re.fullmatch(
                    r"always @\(posedge (\w+)\) if \((\S+)\) (\w+) <= (\S+) \? (1'b[01]) : (\S+)",
                    rest,
                )
                need(m and m[3] not in self.regs, "register definition")
                self.regs[m[3]] = (m[1], m[2], m[4], m[5], m[6])
        need(
            set(declared) == set(self.regs)
            and Counter(row[0] for row in self.regs.values())
            == {"CLK": 389, "BURST": 144},
            "register inventory",
        )
        need(len(set(self.sites.values())) == len(self.gates), "locations")
        need(
            not set(self.regs) & self.gates.keys()
            and not (self.regs.keys() | self.gates.keys()) & self.alias.keys(),
            "duplicate nets",
        )
        self.labels = {
            r["q"]: (r["address"], r["bit"])
            for r in json.loads(files["arithmetic.json"])
        }
        self.labels.update(
            {r["q"]: r["signal"] for r in json.loads(files["inputs.json"])}
        )
        need(
            len(self.labels) == 86 and self.labels.keys() <= self.regs.keys(),
            "anchor labels",
        )
        self.direct = {
            k: {self.root(x) for x in re.findall(SYMBOL, v)}
            for k, v in self.gates.items()
        }
        self.panel = self.shared()

    def root(self, name):
        visited = set()
        while name in self.alias:
            need(name not in visited, "alias cycle")
            visited.add(name)
            name = self.alias[name]
        need(
            name in self.regs
            or name in self.gates
            or name in INPUTS
            or name in ("1'b0", "1'b1"),
            "unknown node",
        )
        return name

    def shared(self):
        # Propagate each address upstream from D, stopping at every register.
        fan = defaultdict(set)

        def visit(k, a):
            if k not in self.gates or a in fan[k]:
                return
            fan[k].add(a)
            for pin in self.direct[k]:
                visit(pin, a)

        for q, label in self.labels.items():
            if isinstance(label, tuple):
                visit(self.root(self.regs[q][-1]), label[0])
        return sorted((k for k in fan if len(fan[k]) >= 2), key=self.sites.__getitem__)


def verify(a, b, cert):
    mapping = cert["mapping"]
    need(cert["circuit_sha256"] == [sha(a.source), sha(b.source)], "source order")
    need(
        set(mapping) == a.regs.keys() | a.gates.keys()
        and set(mapping.values()) == b.regs.keys() | b.gates.keys()
        and len(set(mapping.values())) == len(mapping),
        "bijection",
    )

    def tr(name):
        symbol = a.root(name)
        return mapping.get(symbol, symbol)

    need(all(tr(k) == b.root(k) for k in OUTPUTS + INPUTS), "named pin")
    need({tr(k): v for k, v in a.labels.items()} == b.labels, "passive labels")
    for q, reg in a.regs.items():
        need(
            tr(q) in b.regs
            and tuple(map(tr, reg)) == tuple(map(b.root, b.regs[tr(q)])),
            "register input",
        )
    count = 0
    for k, lhs in a.gates.items():
        target = tr(k)
        pins = sorted(map(tr, a.direct[k]))
        need(len(pins) <= 4 and pins == sorted(b.direct[target]), "pin incidence")
        need(
            values(lhs, tr, pins) == values(b.gates[target], b.root, pins),
            "LUT truth table",
        )
        count += 1 << len(pins)
    order = [0] + [1 + b.panel.index(tr(k)) for k in a.panel]
    need(
        order == cert["perm"] and sorted(order) == list(range(len(b.panel) + 1)),
        "shared-site order",
    )
    return {
        "registers": len(a.regs),
        "luts": len(a.gates),
        "truth_rows": count,
        "sites": len(order) - 1,
        "renumbered": sum(i != k for i, k in enumerate(order)),
    }


def read(mode):
    docs = []
    old = HERE.parent / "records" / mode / "experiment.tar.gz"
    for file, digest in zip(
        (old, HERE / (mode + ".tar.gz")), HASHES[mode][:2], strict=True
    ):
        src = file.read_bytes()
        need(sha(src) == digest, "netlist package")
        with tarfile.open(fileobj=io.BytesIO(src), mode="r:gz") as archive:
            docs.append(
                Circuit(
                    {
                        k: archive.extractfile(k).read()
                        for k in ("post.v", "inputs.json", "arithmetic.json")
                    }
                )
            )
    raw = (HERE / (mode + ".json")).read_bytes()
    need(
        sha(raw) == HASHES[mode][2]
        and sha((HERE.parent / "relabelling-plan.md").read_bytes()) == PLAN,
        "frozen map",
    )
    doc = json.loads(raw)
    need(
        doc["plan"] == PLAN
        and doc["mode"] == mode
        and doc["from"] == "macos"
        and doc["to"] == "linux",
        "identity",
    )
    return *docs, doc


if __name__ == "__main__":
    for mode in HASHES:
        print(mode, verify(*read(mode)))
