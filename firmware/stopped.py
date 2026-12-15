"""Run one stopped-clock trial on a caller-provided adapter, with a separate slow check."""

from . import mixed


def execute(adapter, mode, payload, period_ps, append):
    edges, active, lo, hi, ml, mh, q, a, addr = mixed.decode(payload)
    mixed.check(
        edges == 2 and type(period_ps) is int and period_ps > 0 and callable(append),
        "two edges, period and callback required",
    )
    four = mixed.packet(payload[1], 3, active, lo + 256 * hi, ml + 256 * mh, q, a, addr)
    states = mixed.states(mode, four)
    cmd = 32 + active

    def scan(label):
        values = [adapter.read(k) for k in range(16)]
        append(label, values.copy())
        mixed.check(
            all(type(v) is int and 0 <= v < 256 for v in values),
            "nonbyte in stopped read",
        )
        return bytes(values)

    def verify(label, k):
        first = scan(label)
        second = scan(label + "_repeat")
        mixed.check(first == second == states[k], "fault in " + label)

    def preload(key):
        adapter.slow(False, 0, 0)
        for op, value in ((64, lo), (65, hi), (80, q), (28, ml), (29, mh), (30, 0)):
            adapter.slow(True, op, value)
        if addr != 255:
            adapter.slow(True, 16 + addr, 90)
        adapter.slow(True, 48, a)
        verify(key, 0)

    try:
        mixed.check(
            adapter.begin() == "ready_low", "adapter did not confirm stopped low clock"
        )
        for count in (1, 2, 3):
            name = "slow" + str(count)
            preload(name + "_start")
            for _ in range(count):
                adapter.slow(True, cmd, a)
            verify(name, count)
        preload("start")
        raw = adapter.pair(cmd, a, period_ps)
        append("trace", raw)
        first = scan("capture")
        second = scan("capture_repeat")
        mixed.check(
            first == second and first[12:] == states[2][12:], "capture control error"
        )
        for lane, method in enumerate(mixed.ASSIGNMENTS[mode]):
            if not active & (1 << method):
                ids = [2 * lane, 2 * lane + 1] if lane < 4 else [lane + 4]
                mixed.check(
                    all(first[k] == states[0][k] for k in ids), "inactive lane changed"
                )
        return {
            "expected": list(states[2]),
            "readback": list(first),
            "trace_checked": False,
            "errors": [i for i in range(12) if first[i] != states[2][i]],
        }
    finally:
        mixed.check(adapter.isolate() == "isolated", "isolation unconfirmed")
