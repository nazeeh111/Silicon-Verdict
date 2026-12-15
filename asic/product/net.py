"""Rebuild scalar paths using the CMOS5L Boolean functions at all three corners."""

import ast
import re
from collections import defaultdict
from functools import lru_cache

from benchmark.product.sources import need, sha
from benchmark.product.truth import INPUTS, MASK, compare
from characterization.exercise.model import Signal, logic
from characterization.library import CMOS, FIVE

DFF = "sg13cmos5l_dfrbpq_1"
ENTRY = re.compile(r"(?m)^\s*(sg13cmos5l_\w+)\s+(\S+)\s*\(([^;]*)\);")
PORT = re.compile(r"\.(\w+)\s*\(\s*([^\s()]*)\s*\)")


def clean(x):
    return x.strip().lstrip("\\")


@lru_cache(None)
def functions():
    table = {}
    for path, h in FIVE["files"].items():
        if not path.endswith(".lib"):
            continue
        src = (CMOS / path).read_bytes()
        need(sha(src) == h, "library digest")
        view = {}
        for cell, block in re.findall(
            r"^  cell \(([^)]+)\) \{\n(.*?)^  \}",
            src.decode(),
            re.MULTILINE | re.DOTALL,
        ):
            for pin, item in re.findall(
                r"^    pin \(([^)]+)\) \{\n(.*?)^    \}",
                block,
                re.MULTILINE | re.DOTALL,
            ):
                expr = re.findall(r'^      function : "([^"]+)";', item, re.MULTILINE)
                if not expr or expr[0] in ("IQ", "IQN"):
                    continue
                need(
                    len(expr) == 1 and (cell, pin) not in view,
                    "ambiguous Boolean output",
                )
                view[cell, pin] = expr[0]
        need(len(view) > 20, "Liberty parsing")
        table[path] = view
    need(len(table) == 3, "CMOS5L views")
    return list(table.values())


@lru_cache(None)
def cell(kind, pin):
    terms = {view[(kind, pin)] for view in functions()}
    need(len(terms) == 1, "corner-dependent function")
    expr = terms.pop()
    node = ast.parse(expr.translate(str.maketrans("!*+", "~&|")), mode="eval").body
    names = frozenset(n.id for n in ast.walk(node) if isinstance(n, ast.Name))
    return node, names, expr


def wire_map(text):
    result = {}
    need(
        len(ENTRY.findall(text))
        == len(re.findall(r"(?m)^\s*sg13cmos5l_\w+\s+", text))
        > 0,
        "unparsed cell",
    )
    for kind, name, block in ENTRY.findall(text):
        name = clean(name)
        pins = PORT.findall(block)
        need(
            name not in result
            and (
                pins
                or (
                    not block.strip()
                    and kind.startswith(("sg13cmos5l_fill", "sg13cmos5l_decap"))
                )
            )
            and len(pins) == len(dict(pins))
            and not PORT.sub("", block).strip(" ,\t\n\r"),
            "gate port syntax " + name,
        )
        ports = {pin: clean(w) for pin, w in pins if pin not in ("VDD", "VSS")}
        result[name] = (kind, ports)
    return result


class Net:
    def __init__(self, text, *, interfaces=None):
        self.pins = wire_map(text)
        self.outputs = {}
        self.flops = {}
        self.drivers = {}
        self.ins = {}
        self.loads = defaultdict(list)
        for name, (kind, ports) in self.pins.items():
            if kind == DFF:
                need(set(ports) == {"CLK", "D", "RESET_B", "Q"}, "register contract")
                self.flops[name] = ports
                out = "Q"
            else:
                if kind.startswith(
                    ("sg13cmos5l_fill", "sg13cmos5l_decap", "sg13cmos5l_antennanp")
                ):
                    continue
                cols = [pin for pin in ports if pin in ("Y", "X", "L_LO", "L_HI")]
                if not cols and name.startswith("clkload") and set(ports) == {"A"}:
                    continue
                need(len(cols) == 1, "output at " + name)
                out = cols[0]
                # A placement viewer needs only directions. Logic evaluation
                # still loads the corner-checked Liberty function in settle().
                if interfaces is None:
                    _, args, _ = cell(kind, out)
                else:
                    need((kind, out) in interfaces, "unknown interface " + kind)
                    args = interfaces[kind, out]
                need(args == set(ports) - {out}, "Boolean input mismatch " + name)
            q = ports[out]
            need(q and q not in self.drivers, "multiple drivers " + q)
            self.outputs[name] = q
            self.drivers[q] = name
            self.ins[name] = {pin: v for pin, v in ports.items() if pin != out}
            for k, v in self.ins[name].items():
                self.loads[v].append((name, k))

    def order(self, ends, stops=()):
        found = []
        done = set()
        leaves = set()
        path = set()

        def trace(wire):
            if wire in done:
                return
            need(wire not in path, "combinational loop")
            source = self.drivers.get(wire)
            if not source or source in self.flops or wire in stops:
                leaves.add(wire)
            else:
                path.add(wire)
                for sub in self.ins[source].values():
                    trace(sub)
                path.remove(wire)
                found.append(source)
            done.add(wire)

        for wire in ends:
            trace(wire)
        return found, leaves

    def output(self, k):
        return next(
            pin
            for pin, v in self.pins[k][1].items()
            if v == self.outputs[k] and pin not in self.ins[k]
        )

    def settle(self, order, inputs):
        state = dict(inputs)
        for k in order:
            node, _, _ = cell(self.pins[k][0], self.output(k))
            state[self.outputs[k]] = logic(
                node, {p: state[w] for p, w in self.ins[k].items()}
            )
        return state


class Isolated(Net):
    def __init__(self, text):
        super().__init__(text)
        self.launch = [f"bank{g}{i}" for g in "AB" for i in range(8)]
        self.capture = [f"bankZ{i}" for i in range(16)]
        need(set(self.flops) == set(self.launch + self.capture), "fixture flop names")
        self.leaves = [self.flops[k]["Q"] for k in self.launch]
        self.ends = [self.flops[k]["D"] for k in self.capture]
        self.gates, leaves = self.order(self.ends)
        need(leaves == set(self.leaves), "unexpected product cone dependence")
        self.values = self.evaluate(INPUTS)
        self.token = compare(tuple(self.values[k] for k in self.ends))
        self.second = self.evaluate([self.values[k] for k in self.ends])
        self.unknown = {}

    def evaluate(self, inputs):
        stimulus = {
            w: Signal(value, MASK) for w, value in zip(self.leaves, inputs, strict=True)
        }
        state = self.settle(self.gates, stimulus)
        need(all(s.stable == MASK for s in state.values()), "unset primary")
        return {k: v.value for k, v in state.items()}

    def stability(self, bit):
        if bit not in self.unknown:
            inputs = {
                w: Signal(INPUTS[i], 0 if i == bit else MASK)
                for i, w in enumerate(self.leaves)
            }
            state = self.settle(self.gates, inputs)
            need(
                all(s.value == self.values[w] for w, s in state.items()),
                "baseline mismatch",
            )
            self.unknown[bit] = {k: v.stable for k, v in state.items()}
        return self.unknown[bit]

    def path(self, record):
        # Sources in the timing reports are escaped differently from those in Verilog.
        start = re.match(r"(bank[AB][0-7]) \(", record)
        end = re.search(r"(?m)^Endpoint: (bankZ\d+) \(", record)
        need(start and end and "Path Type: max" in record, "setup path expected")
        src, dst = start[1], end[1]
        rows = record.split("data arrival time")[0].splitlines()
        pins = []
        for s in rows:
            match = re.search(r" ([v^]) (\S+)/(\w+) \((sg13cmos5l_\w+)\)$", s)
            if match:
                edge, inst, pin, typ = match.groups()
                inst = clean(inst)
                need(typ == self.pins[inst][0], "arc cell identity")
                pins.append((inst, pin, int(edge == "v")))
        i = next(j for j, x in enumerate(pins) if x[:2] == (src, "Q"))
        pins = pins[i:]
        need(pins[-1][:2] == (dst, "D") and len(pins) % 2 == 0, "arc endpoint")
        wires = []
        sides = set()
        for i in range(0, len(pins), 2):
            sender, out, before = pins[i]
            sink, arg, received = pins[i + 1]
            wire = self.pins[sender][1][out]
            need(
                out == self.output(sender)
                and self.ins[sink][arg] == wire
                and before == received,
                "chain discontinuity",
            )
            wires.append((wire, before))
            if i + 2 < len(pins):
                need(
                    sink == pins[i + 2][0] and sink in self.gates,
                    "wrong propagation cell",
                )
                sides.update(w for k, w in self.ins[sink].items() if k != arg)
        return {
            "pins": wires,
            "sides": sorted(sides),
            "launch": self.launch.index(src),
            "bit": self.capture.index(dst),
        }

    def paths(self, record):
        data = [self.path(item) for item in record.split("Startpoint: ")[1:]]
        need(sorted(r["bit"] for r in data) == list(range(16)), "path set")
        return sorted(data, key=lambda row: row["bit"])
