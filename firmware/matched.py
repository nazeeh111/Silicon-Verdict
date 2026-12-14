"""Stopped-clock protocol for the two issued compiler assignments.

No bus is opened here. A separately qualified adapter supplies exclusive clock
ownership, readback, the complete pair trace and positive isolation readback.
"""

COEFFICIENTS = ((39, 45), (37, 45), (53, 59))


def expected(a, b, edges, override=None):
    if (
        type(edges) is not int
        or not 0 <= edges <= 3
        or any(type(k) is not int or not 0 <= k <= 255 for k in (a, b))
    ):
        raise ValueError("invalid operands or edge count")
    q = [b] * 15
    if override is not None:
        address, value = override
        if (
            type(address) is not int
            or not 0 <= address <= 14
            or type(value) is not int
            or not 0 <= value <= 255
        ):
            raise ValueError("bad override")
        q[address] = value
    for _ in range(edges):
        q[0] = a
        q[1] ^= a
        q[14] ^= a
        for n in range(2, 14):
            x, y = COEFFICIENTS[(n - 2) // 4]
            q[n] = (a * x + q[n] * y) % 256
    return q + [159 + (1 << edges)]


def paired(adapter, a, b, period_ps, append):
    """Append each observation before testing it, even on a failed preflight."""
    wants = [expected(a, b, i) for i in range(4)]
    if type(period_ps) is not int or period_ps <= 0 or not callable(append):
        raise ValueError("pair interval and log sink")

    def observe(key):
        values = [adapter.read(k) for k in range(16)]
        append(key, list(values))
        if any(type(x) is not int or not 0 <= x <= 255 for x in values):
            raise ValueError("invalid bus byte")
        return values

    def prime():
        adapter.slow(False, 0, 0)
        adapter.slow(True, 31, b)
        adapter.slow(True, 48, a)

    try:
        if adapter.begin() != "ready_low":
            raise RuntimeError("clock must start low")
        prime()
        for n in range(4):
            if n:
                adapter.slow(True, 47, a)
            if observe("slow" + str(n)) != wants[n]:
                raise RuntimeError("preflight " + str(n))
        prime()
        if observe("before") != wants[0]:
            raise RuntimeError("preload")
        trace = adapter.pair(47, a, period_ps)
        append("trace", trace)
        left = observe("after")
        right = observe("again")
        return {
            "expected": wants[2],
            "same": left == right,
            "controls": left == right
            and all(left[k] == wants[2][k] for k in (0, 1, 14, 15)),
            "mismatch": [
                k
                for k in range(16)
                if left[k] != wants[2][k] or right[k] != wants[2][k]
            ],
            "trace_checked": False,
        }
    finally:
        if adapter.isolate() != "isolated":
            raise RuntimeError("isolation unconfirmed")
