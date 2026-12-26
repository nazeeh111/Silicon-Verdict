"""Compare the two control copies by substitution on the decoded Boolean DAG.

Equality of the resulting expression IDs is sufficient. Distinct IDs are
inconclusive and fail the check. No solver result or placement label is read.
"""

from functools import cache

from ......check import need
from ......network import INPUTS, ONE, ZERO
from . import images as im


def relation(name, tr, taps, pairs):
    n = tr.net
    guard, temporary = im.separated(name, tr)
    reg = set(n.regs)
    volatile = set(temporary)
    pinned = im.controls(tr)
    need(
        len(pairs) == len(set(pairs)) and pairs and (0, 0) not in pairs,
        "switched cases",
    )

    def cube(bit, value):
        # These three subcubes cover every control state except 110.
        constants = {
            **pinned,
            bit: value,
            **dict.fromkeys(ONE, 1),
            **dict.fromkeys(ZERO, 0),
        }
        pool = {}

        def intern(key):
            return pool.setdefault(key, len(pool) + 2)

        def mux(s, t, f):
            if s == 1 or t == f:
                return t
            if s == -1:
                return f
            if (t, f) == (1, -1):
                return s
            if (t, f) == (-1, 1):
                return -s
            return intern((s, t, f))

        def copy(fault, renew):
            @cache
            def read(k):
                if k in constants:
                    return 1 if constants[k] else -1
                if k in reg or k in INPUTS:
                    return intern((k, renew and k in volatile))
                if k in n.alias:
                    return read(n.alias[k])
                v = apply(n.gates[k].tree)
                return -v if k in fault else v

            def apply(e):
                if isinstance(e, str):
                    return read(e)
                x = apply(e[1])
                if e[0] == "!":
                    return -x
                y = apply(e[2])
                if e[0] == "&":
                    return mux(x, y, -1)
                if e[0] == "|":
                    return mux(x, 1, y)
                need(e[0] == "?", "operator")
                return mux(x, y, apply(e[3]))

            out = {("pin", k): read(k) for k in im.PINS}
            for k, r in n.regs.items():
                if k in tr.regs:
                    continue
                fresh = mux(read(r.reset), read(r.value), read(r.data))
                out[("ff", k)] = mux(read(r.enable), fresh, read(k))
            return out

        normal = copy(set(), False)
        need(
            len(normal) == 472 and all(n.regs[q].clock == "CLK" for q in temporary),
            "control extents",
        )
        for pair in [*pairs, (0, 0)]:
            sites = {taps[j - 1] for j in pair if j}
            actual = copy(sites, True)
            unexpected = [
                (kind, k)
                for (kind, k), v in normal.items()
                if v != actual[kind, k]
                and not (kind == "ff" and sites and k in volatile)
            ]
            need(
                not unexpected,
                f"{name} {bit} {pair} {len(unexpected)} residual functions {unexpected[:5]}",
            )
        return [bit, value, len(pool)]

    return [cube(b, v) for b, v in zip(guard, (0, 0, 1), strict=True)]
