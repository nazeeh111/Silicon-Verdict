"""A second implementation using SMT-LIB, all ordered pairs of 16-bit words.

For each node, carry the exact settled values and independent flags for whether
zero and one are possible under three-valued propagation. No timing variables.
"""

import ast
import re
import subprocess
from collections import namedtuple

from .polarity import require

Pin = namedtuple("Pin", "before after low high")
ENGINES = (("z3", "-smt2", "-in"), ("yices-smt2", "--incremental"))
LEVELS = ("direction", "settled", "robust")


def both(expressions):
    xs = list(expressions)
    if not xs:
        return "true"
    if len(xs) == 1:
        return xs[0]
    return "(and " + " ".join(xs) + ")"


def negate(a):
    return "(not " + a + ")"


def equal(a, b):
    return f"(= {a} {b})"


def testbit(wire, i):
    return equal(f"((_ extract {i} {i}) {wire})", "#b1")


def literal(value):
    t = "true" if value else "false"
    return Pin(t, t, negate(t), t)


def source(wire):
    # w ranges over unsigned 32-bit integers. Bits 0–15 are a0,b0.
    if wire in ("ena", "rst_n"):
        return literal(1)
    if p := re.fullmatch(r"(ui|uio)_in\[([0-7])\]", wire):
        return literal(p[1] == "uio" and int(p[2]) in (7, 6, 4))
    if p := re.fullmatch(r"lane_(?:[0-9]|1[0-4])\.([ab])_q\[([0-7])\]", wire):
        i = int(p[2]) + (8 if p[1] == "b" else 0)
        x, y = testbit("w", i), testbit("w", i + 16)
        return Pin(x, y, negate(f"(and {x} {y})"), f"(or {x} {y})")
    if p := re.fullmatch(r"([ab])([01])\[([0-7])\]", wire):
        i = int(p[3]) + 8 * (p[1] == "b") + 16 * int(p[2])
        held = testbit("w", i)
        return Pin(held, held, negate(held), held)
    raise ValueError("unknown input " + wire)


class Lane:
    def __init__(self, lane, cone, *, coefficients=None):
        self.lane = lane
        self.body = []
        self.serial = 0
        leaves, order, ends = cone
        self.signals = {w: self.bind(source(w)) for w in sorted(leaves)}
        for name, inputs, expr in order:
            args = {k: self.signals[v] for k, v in inputs.items()}
            self.signals[name] = self.gate(expr, args)
        checks = []
        for index in [0, 1]:
            shift = index * 16
            a = f"((_ extract {shift + 7} {shift}) w)"
            b = f"((_ extract {shift + 15} {shift + 8}) w)"
            arithmetic = (
                f"(bvadd {a} {b})"
                if lane < 8
                else f"(bvadd (bvmul #x03 {a}) (bvmul #x05 {b}))"
            )
            if coefficients is not None:
                x, y = coefficients
                require(type(x) is type(y) is int and 0 < x < 256 and 0 < abs(y) < 256,
                        "invalid function")
                arithmetic = f"(bvadd (bvmul #x{x:02x} {a}) (bvmul #x{y%256:02x} {b}))"
            checks.extend(
                equal(self.signals[net][index], testbit(arithmetic, j))
                for j, net in enumerate(ends)
            )
        self.wrong = negate(both(checks))

    def bind(self, pin):
        # Explicit auxiliary Booleans preserve sharing in both solver front ends.
        names = []
        for expression in pin:
            self.serial += 1
            name = f"x{self.lane}_{self.serial}"
            self.body.extend(
                [f"(declare-fun {name} () Bool)", f"(assert (= {name} {expression}))"]
            )
            names.append(name)
        return Pin(*names)

    def gate(self, expr, inputs):
        if isinstance(expr, ast.Name):
            return inputs[expr.id]
        if isinstance(expr, ast.Constant) and expr.value in (0, 1):
            return literal(expr.value)
        if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Invert):
            a = self.gate(expr.operand, inputs)
            return self.bind(Pin(negate(a.before), negate(a.after), a.high, a.low))
        require(isinstance(expr, ast.BinOp), "unhandled cell syntax")
        a, b = self.gate(expr.left, inputs), self.gate(expr.right, inputs)
        op = {ast.BitAnd: "and", ast.BitOr: "or", ast.BitXor: "xor"}[type(expr.op)]
        if op == "and":
            low, high = f"(or {a.low} {b.low})", f"(and {a.high} {b.high})"
        elif op == "or":
            low, high = f"(and {a.low} {b.low})", f"(or {a.high} {b.high})"
        else:
            low = f"(or (and {a.low} {b.low}) (and {a.high} {b.high}))"
            high = f"(or (and {a.low} {b.high}) (and {a.high} {b.low}))"
        return self.bind(
            Pin(
                f"({op} {a.before} {b.before})",
                f"({op} {a.after} {b.after})",
                low,
                high,
            )
        )

    def queries(self, path):
        q = []
        for w, edge, _, _ in path["path"]:
            s = self.signals[w]
            q.extend(
                (s.before, negate(s.after)) if edge else (negate(s.before), s.after)
            )
        a = both(q)
        side = [self.signals[w] for w in sorted(set(path["side"].values()))]
        q.extend(equal(s.before, s.after) for s in side)
        b = both(q)
        q.extend(f"(xor {s.low} {s.high})" for s in side)
        return a, b, both(q)


HEADER = ["(set-logic QF_BV)", "(declare-fun w () (_ BitVec 32))"]


def block(condition):
    return ["(push 1)", f"(assert {condition})", "(check-sat)", "(pop 1)"]


def run(cmd, script):
    result = subprocess.run(
        cmd, input=script, capture_output=True, text=True, check=False
    )
    if result.returncode or result.stderr:
        raise ValueError(str(cmd) + " " + result.stderr[:800] + result.stdout[:250])
    return result.stdout.splitlines()


def consensus(script, n):
    reference = None
    for cmd in ENGINES:
        answers = run(cmd, script)
        if len(answers) != n or set(answers) - {"sat", "unsat"}:
            raise ValueError("bad result " + str(cmd) + " " + str(answers[:6]))
        if reference is not None:
            require(reference == answers, "solver disagreement")
        reference = answers
    return [v == "sat" for v in reference]


def witness(lane, condition):
    # Select the smallest unsigned word. Verify it again by fixing every input.
    lines = [
        *HEADER,
        *lane.body,
        f"(assert {condition})",
        "(minimize w)",
        "(check-sat)",
        "(get-value (w))",
        "(exit)",
    ]
    answer = run(ENGINES[0], "\n".join(lines) + "\n")
    match = re.fullmatch(r"\(\(w #x([0-9a-fA-F]{8})\)\)", answer[-1])
    require(answer[0] == "sat" and match, "missing model")
    val = int(match[1], 16)
    fixed = [
        *HEADER,
        *lane.body,
        f"(assert {condition})",
        f"(assert (= w #x{val:08x}))",
        "(check-sat)",
        "(exit)",
    ]
    require(consensus("\n".join(fixed) + "\n", 1) == [True], "unconfirmed model")
    return val & 65535, val >> 16
