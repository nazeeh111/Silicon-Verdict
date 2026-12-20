"""Exact logic support of carry launches, over the 64 independent operand bits.

Settle controls before the data wave reaches the arithmetic. Give every Q
bank the same B. Model A and B by interleaved variables with A0 first.
A robust witness requires a matching transition on every listed pin and
certified constant off-path inputs. This is a logic criterion, not a
guarantee about glitches, clock shape, or physical setup time.
"""

import re
from typing import NamedTuple

from asic.offset.excite import DIRECTION
from benchmark.trace.bitproof import Diagram
from characterization.exercise.model import expression
from characterization.exercise.polarity import SENSE

from . import proof, stage
from .stage import require

TOTAL = 1 << 64
COMPLEMENT = 1 << 32
TERMS = ("endpoint", "settled", "robust")


def interleave(a, b):
    require(0 <= a < COMPLEMENT and 0 <= b < COMPLEMENT, "outside operands")
    return sum(
        (((v >> i) & 1) << (2 * i + k)) for k, v in enumerate((a, b)) for i in range(32)
    )


def pair(word):
    return [sum(((word >> (2 * i + k)) & 1) << i for i in range(32)) for k in (0, 1)]


class Level(NamedTuple):
    initial: int
    final: int
    stable: int


class Space(Diagram):
    def __init__(self):
        super().__init__()
        self.a = [self.node(2 * i) for i in range(32)]
        self.b = [self.node(2 * i + 1) for i in range(32)]
        self.counts = {0: 0, 1: TOTAL}
        self.samples = [interleave(*ab) for ab in stage.stimuli()]
        self.complement = self.both(
            *(self.gate("^", x, y) for x, y in zip(self.a, self.b, strict=True))
        )
        require(
            len(self.samples) == 68 and self.count(self.complement) == COMPLEMENT,
            "bad operand space",
        )
        self.cache = {}

    def neg(self, x):
        return self.gate("^", x, 1)

    def both(self, *args):
        root = 1
        for arg in args:
            root = self.gate("&", root, arg)
        return root

    def count(self, root):
        if root not in self.counts:
            index, lo, hi = self.nodes[root]
            require(index < 64, "unknown variable in count")
            # Every child is independent of this variable and any earlier
            # variables. Averaging the two full-space child counts therefore
            # handles skipped indices, including terminal nodes.
            n = self.count(lo) + self.count(hi)
            require(n % 2 == 0, "invalid parity")
            self.counts[root] = n // 2
        return self.counts[root]

    def describe(self, root):
        if root in self.cache:
            return self.cache[root]
        subset = self.both(self.complement, root)
        n, k = self.count(root), self.count(subset)
        require(
            0 <= k <= min(COMPLEMENT, n) and n - k <= TOTAL - COMPLEMENT,
            "support bounds",
        )
        witness = None
        if root:
            assignment = self.witness(subset or root)
            witness = pair(assignment)
            require(
                interleave(*witness) == assignment
                and self.evaluate(root, assignment) == 1
                and (not k or witness[0] ^ witness[1] == COMPLEMENT - 1),
                "witness",
            )
        mask = sum(self.evaluate(root, v) << j for j, v in enumerate(self.samples))
        summary = {
            "count": str(n),
            "complement": k,
            "example": witness,
            "reference": (mask & 0xFFFFFFFF).bit_count(),
            "stress": ((mask >> 32) & 0xFFFFFFFF).bit_count(),
            "examples": (mask >> 64).bit_count(),
            "panel_mask": f"{mask:017x}",
        }
        self.cache[root] = summary
        return summary

    def summarize(self, roots):
        initial, directed, robust = roots
        require(
            self.both(robust, directed) == robust
            and self.both(directed, initial) == directed,
            "support nesting",
        )
        return {
            label: self.describe(value)
            for label, value in zip(TERMS, roots, strict=True)
        }

    def common(self, rows):
        require(rows and all(len(k) == 3 for k in rows), "no endpoints")
        return self.summarize(
            tuple(self.both(*items) for items in zip(*rows, strict=True))
        )

    def sums(self, carry):
        out = []
        for a, b in zip(self.a, self.b, strict=True):
            p = self.gate("^", a, b)
            out.append(self.gate("^", p, carry))
            carry = self.gate("|", self.both(a, b), self.both(p, carry))
        return out


class Logic:
    """Evaluate Liberty Boolean expressions over pairs of BDD functions."""

    def __init__(self, d):
        self.d = d

    @staticmethod
    def level(value):
        if isinstance(value, Level):
            return value
        require(value in (0, 1), "unknown logic literal")
        return Level(value, value, 1)

    def gate(self, op, left, right):
        a, b = map(self.level, (left, right))
        d = self.d
        stable = d.both(a.stable, b.stable)
        if op in ("&", "|"):
            for x in (a, b):
                controlling = x.initial if op == "|" else d.neg(x.initial)
                stable = d.gate("|", stable, d.both(controlling, x.stable))
        return Level(
            d.gate(op, a.initial, b.initial), d.gate(op, a.final, b.final), stable
        )


class Network(proof.Network):
    def __init__(self, net):
        text = net.decode()
        super().__init__(text)
        self.state = self.bybit
        self.index_cells(text)

    def index_cells(self, text):
        self.kind = {
            n: k for k, n in re.findall(r"(?m)^\s*(sg13cmos5l_\w+)\s+(\w+)\s*\(", text)
        }
        self.out = {n: p for n, (_, p, _) in self.cells.items()}
        self.pins = {n: p for n, (_, _, p) in self.cells.items()}
        for n, k in self.kind.items():
            if re.fullmatch(r"clkload[0-9]+", n):
                require(
                    k.startswith(("sg13cmos5l_inv_", "sg13cmos5l_buf_")), "clock stub"
                )
                self.out[n] = "Y" if k.startswith("sg13cmos5l_inv_") else "X"

    def source(self, n, p):
        wire = self.pins[n][p]
        if wire not in self.drivers:
            return wire
        cell = self.drivers[wire]
        return cell + "." + self.out[cell]

    def evaluate(self, space, sign, copy, *, width=256):
        require(width in (64, 128, 256), "unknown lane bank")
        launch = DIRECTION[sign]
        model = Logic(space)
        signals = {}

        def leaf(n):
            if n == 288:
                return Level(launch, 1 - launch, 0)
            if n < 256:
                level = space.b[n % 32]
            elif n < 288:
                level = space.a[n - 256]
            elif 290 <= n < 314 or 330 <= n < 334:
                level = int(n in (290, 291, 292, 293, 331) or (copy and n == 297))
            else:
                raise ValueError("unexpected register in arithmetic cone " + str(n))
            return Level(level, level, 1)

        def visit(wire):
            if wire in signals:
                return signals[wire]
            name = self.drivers.get(wire)
            if name is None:
                if wire in ("rst_n", "ena"):
                    fixed = 1
                else:
                    m = re.fullmatch(r"(ui|uio)_in\[([0-7])\]", wire)
                    require(m, "unknown port " + wire)
                    fixed = ((0xC1 if m[1] == "uio" else 0xAD) >> int(m[2])) & 1
                level = model.level(fixed)
            elif self.out[name] == "Q":
                level = leaf(self.registers[name][0])
            else:
                out = self.out[name]
                args = {k: visit(v) for k, v in self.pins[name].items() if k != out}
                fn = expression(self.kind[name], out)
                level = model.level(proof.formula(model, fn, args))
            require(
                not space.both(
                    level.stable, space.gate("^", level.initial, level.final)
                ),
                "stability contradiction",
            )
            signals[wire] = level
            return level

        pre = space.sums(launch)
        post = space.sums(1 - launch)
        for j in [*range(width), *range(298, 314)]:
            initial, final, _ = visit(self.pins[self.state[j]]["D"])
            simple = copy or j >= 298
            expect = (launch, 1 - launch) if simple else (pre[j % 32], post[j % 32])
            require((initial, final) == expect, "different settled output " + str(j))
            change = space.gate("^", initial, final)
            require(
                space.count(change) == (TOTAL if simple else TOTAL >> (j % 32))
                and space.both(change, space.complement) == space.complement,
                "endpoint count",
            )
            if not simple:
                require(
                    space.both(space.complement, initial)
                    == (0 if launch else space.complement)
                    and space.both(space.complement, final)
                    == (space.complement if launch else 0),
                    "wrong complementary identity",
                )
        return signals

    def trace(self, space, row, index, sign, signals):
        path = row["source_path"]
        start = self.state[288] + "/Q"
        end = self.state[index] + "/D"
        require(
            len(path) >= 4
            and len(path) % 2 == 0
            and path[0]["pin"] == row["startpoint"] == start
            and path[-1]["pin"] == row["endpoint"] == end
            and DIRECTION[sign] == int(SENSE[path[0]["sv_transition"]]),
            "bad path",
        )
        direction = stable = 1
        hops = []
        changed = None
        for j in range(0, len(path), 2):
            send, receive = path[j : j + 2]
            node, pin = receive["pin"].split("/")
            edge = int(SENSE[send["sv_transition"]])
            require(
                send["pin"] == self.source(node, pin).replace(".", "/")
                and edge == int(SENSE[receive["sv_transition"]]),
                "disconnected arc",
            )
            old, new, _ = signals[self.pins[node][pin]]
            changed = space.gate("^", old, new)
            direction = space.both(direction, changed, old if edge else new)
            if j + 2 < len(path):
                out = path[j + 2]
                require(out["pin"] == node + "/" + self.out[node], "nonadjacent path")
                hops.append((node, pin, edge, int(SENSE[out["sv_transition"]])))
                for other, side in self.pins[node].items():
                    if other != pin and other != self.out[node]:
                        stable = space.both(stable, signals[side].stable)
        require(
            changed and space.both(direction, changed) == direction, "no transitions"
        )
        return (changed, direction, space.both(direction, stable)), hops
