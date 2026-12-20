"""Exhaustive bit-parallel verification of the arithmetic command boundary.

One Python integer represents one output bit for 65,536 input pairs.
Bit number A + 256*Q encodes the result for that input. All methods share
the same operand. Independent states are justified by a support check, not
an assumption of equality. The Yosys miter uses 64 distinct initial bits.
"""

from hashlib import sha256

from . import control
from .check import MODES, ROLES, formatted, need, sha
from .network import ONE, ZERO, Network

COUNT = 65536
UNIT = COUNT // 8
FULL = (1 << COUNT) - 1
COMMANDS = (0, *range(16, 49))


def plane(k):
    if k < 3:
        return int.from_bytes(bytes([(170, 204, 240)[k]]) * UNIT, "little")
    n = 1 << (k - 3)
    return int.from_bytes((bytes(n) + b"\xff" * n) * (UNIT // (2 * n)), "little")


A = tuple(plane(i) for i in range(8))
Q = tuple(plane(i) for i in range(8, 16))


def arithmetic():
    # A scalar reference, independent of the circuit implementation.
    bits = [bytearray(UNIT) for _ in range(8)]
    for i in range(COUNT):
        x = 21 * (i % 256) + 25 * (i // 256)
        for j in range(8):
            bits[j][i // 8] |= ((x >> j) & 1) << (i % 8)
    return tuple(int.from_bytes(b, "little") for b in bits)


def expected(mode, addr, op, result):
    role = ROLES[addr - 6] ^ MODES.index(mode)
    if op == 0:
        return (0,) * 8
    if op in (31, 16 + addr):
        return A
    if 32 <= op < 48 and (op >> role) & 1:
        return result
    return Q


def mux(sel, yes, no):
    return no ^ ((yes ^ no) & sel)


def expr(t, read):
    if isinstance(t, str):
        return read(t)
    x = expr(t[1], read)
    if t[0] == "!":
        return FULL ^ x
    y = expr(t[2], read)
    if t[0] == "&":
        return x & y
    if t[0] == "|":
        return x | y
    need(t[0] == "?", "unexpected operator")
    return mux(x, y, expr(t[3], read))


def at(word, i):
    return sum(((plane >> i) & 1) << j for j, plane in enumerate(word))


def encode(planes):
    return b"".join(v.to_bytes(UNIT, "little") for v in planes)


class Trial:
    def __init__(self, mode, raw):
        columns, mapping, reduced, _, _ = control.inspect(mode, raw)
        self.mode = mode
        self.source = raw["post.v"]
        self.inputs = control.validate_labels(columns)
        self.mapping = mapping
        self.reduced = reduced
        self.net = net = Network(mode, self.source)
        self.report = net.report(mapping)
        need(set(self.inputs) == set(self.report["clock_inputs"]), "control support")
        self.regs = [r["q"] for r in mapping]
        self.anchors = {r["q"]: Q[r["bit"]] for r in mapping}
        # No propagation between bytes, no dependence on monitors, raw pins
        # or token. A single symbolic table therefore suffices for each byte.
        for lane in self.report["lanes"]:
            for name in ("data", "reset", "enable"):
                entry = lane[name]
                need(not entry["other_burst"], "other state enters a byte")
                need(
                    all(self.inputs.get(n) != "token" for n in entry["inputs"]),
                    "token dependence",
                )

    def evaluate(self, op, invert=None):
        return self.updates(op, self.anchors, invert)

    def updates(self, op, registers, invert=None):
        need(
            op in COMMANDS and (invert is None or invert in self.net.gates),
            "command or intervention",
        )
        cache = registers.copy()
        cache.update({k: 0 for k in ZERO})
        cache.update({k: FULL for k in ONE})
        labels = {"armed": FULL, "zero": 0}
        labels.update({"a" + str(j): value for j, value in enumerate(A)})
        labels.update({"cmd" + str(j): FULL * ((op >> j) & 1) for j in range(6)})
        cache.update({k: labels[v] for k, v in self.inputs.items() if v in labels})

        def read(k):
            if k not in cache:
                if k in self.net.alias:
                    cache[k] = read(self.net.alias[k])
                else:
                    need(k in self.net.gates, "unexpected leaf")
                    cache[k] = expr(self.net.gates[k].tree, read) ^ (
                        FULL if k == invert else 0
                    )
            return cache[k]

        values = []
        for k in registers:
            r = self.net.regs[k]
            update = mux(read(r.reset), read(r.value), read(r.data))
            values.append(mux(read(r.enable), update, read(k)))
        return tuple(values)

    def verify(self):
        oracle = arithmetic()
        digest = sha256()
        checked = 0
        for command in COMMANDS:
            values = self.evaluate(command)
            for lane in range(8):
                actual = values[8 * lane : 8 * lane + 8]
                wanted = expected(self.mode, lane + 6, command, oracle)
                if actual != wanted:
                    diff = next(
                        a ^ b for a, b in zip(actual, wanted, strict=True) if a != b
                    )
                    i = (diff & -diff).bit_length() - 1
                    raise ValueError(
                        f"{self.mode} command {command} address {lane + 6} A={i % 256} Q={i // 256} got {at(actual, i)} wanted {at(wanted, i)}"
                    )
                digest.update(encode(actual))
                checked += COUNT
        need(checked == 17825792, "incomplete transition coverage")
        return {
            "mode": self.mode,
            "source": sha(self.source),
            "assignment": sha(formatted(self.mapping)),
            "inputs": sha(formatted(self.inputs)),
            "network": sha(formatted(self.report)),
            "commands": list(COMMANDS),
            "byte_updates": checked,
            "planes": digest.hexdigest(),
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        }
