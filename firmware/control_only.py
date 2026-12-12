"""One-tile pilot. Only control bytes are addressed after capture.

The adapter has the same contract as firmware.accumulator.run. These routines
have no drivers, network code or automatic selection of an instrument.
"""

CONTROL_ADDRESSES = (0, 1, 14, 15)


def run(adapter, vector, lead_ps):
    if (type(vector) not in (tuple, list) or len(vector) != 4 or
            any(type(n) is not int or not 0 <= n <= 255 for n in vector)
            or type(lead_ps) is not int):
        raise ValueError("four bytes and an integer lead required")
    a, b, c, d = vector
    if a ^ c != 1 or b != d:
        raise ValueError("only A bit zero may change")
    try:
        if adapter.begin() != "ready_low":
            raise RuntimeError("exclusive control with stopped clock required")
        adapter.slow(False, 0, 0)
        adapter.slow(True, 31, b)
        adapter.slow(True, 48, a)
        before = [adapter.read(k) for k in range(16)]
        if any(type(x) is not int for x in before) or before != [b] * 15 + [160]:
            raise RuntimeError("preload or pulse monitor failed")
        samples = adapter.capture(47, a, c, lead_ps)
        # Do not select the arithmetic addresses even momentarily to read data.
        after = [adapter.read(k) for k in CONTROL_ADDRESSES]
        again = [adapter.read(k) for k in CONTROL_ADDRESSES]
        if (any(type(x) is not int for x in after + again) or after != again
                or after[3] != 161 or after[0] not in (a,c)
                or any(x not in (a ^ b, c ^ d) for x in after[1:3])):
            raise RuntimeError("invalid pilot control, count, or duplicate")
        return dict(vector=list(vector), before=before, after=after, again=again), samples
    finally:
        if adapter.isolate() != "isolated":
            raise RuntimeError("isolation not confirmed")
