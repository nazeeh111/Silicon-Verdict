"""Reproduce the conventional search. The parity identity is a separate proposal."""

import itertools
import sys
from functools import lru_cache

from . import fixed as f
from .fixed import check, sha

# Share the original, audited register fixture and word cost function.
sys.path.insert(0, str(f.HERE.parent / "mirror"))
import programs as p


def arithmetic(x, y, method):
    if method == "direct":
        return f.direct(x, y), 1, None
    if method == "joint":
        space = itertools.product(range(2), range(2), range(5), range(1, 128))
        cost, ops = min(p.Basis().compile(x, y, params) for params in space)
        obj = object.__new__(p.ORIGINAL)
        obj.ops = ops
        return obj.render(), cost[0], list(cost)
    check(method in ("signed", "parity"), "method")
    # Signed digits in groups. Emit all shifts at the original word width.
    terms = {1: [], -1: []}
    text = f.HEAD
    adds = 0

    def emit(op, left, right):
        nonlocal text, adds
        adds += 1
        name = f"n{adds}"
        text += f"  wire [7:0] {name} = {left} {op} {right};\n"
        return name

    def balance(values):
        while len(values) > 1:
            values = [
                emit("+", values[i], values[i + 1])
                if i + 1 < len(values)
                else values[i]
                for i in range(0, len(values), 2)
            ]
        return values[0]

    if method == "parity":
        terms[1].append("{(a[0] ^ b[0]), 7'b0}")
        x, y = x - 128, y - 128
    for name, c in zip(("a", "b"), (x, y), strict=True):
        for sign, k in p.circuits.digits(abs(c), True):
            terms[sign if c > 0 else -sign].append(f"({name} << 8'd{k})" if k else name)
    result = balance(terms[1])
    if terms[-1]:
        result = emit("-", result, balance(terms[-1]))
    text += f"  assign y = {result};\nendmodule\n"
    return text, adds, None


@lru_cache(None)
def baseline(x, y, method):
    rtl, adds, score = arithmetic(x, y, method)
    return {
        "rtl": rtl,
        "source_sha256": sha(rtl.encode()),
        "word_addsub": adds,
        "search_score": score,
    }
