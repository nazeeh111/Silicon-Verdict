"""Reduce sampled conductor voltages with independent edge and state calculations."""

from bisect import bisect_left
from math import isclose

from manufacturing.records import require


def expected(word0, word1, final):
    """A subtractor, two XOR references and the actual edge-code packing."""
    ans = {}
    for suffix, (x, y) in enumerate([word0, word1]):
        for j in range(8):
            ans[f"a{suffix}[{j}]"] = (x >> j) & 1
            ans[f"b{suffix}[{j}]"] = (y >> j) & 1
    a, b = word1 if final else word0
    for lane in [1, 2, 3, 4, 5, 6, 7, 14]:
        answer = a ^ b if lane in (1, 14) else (a - b) % 256
        for kind, word in (("a_q", a), ("b_q", b), ("sampled", answer)):
            for j in range(8):
                ans[f"lane_{lane}.{kind}[{j}]"] = (word >> j) & 1
    for i in range(7):
        ans[f"monitor.hi[{i}]"] = 0
        ans[f"monitor.lo[{i}]"] = int(i < 6 or final)
    ans["edges[3]"] = int(final)
    ans["edges[7]"] = 0
    return ans


def samples(raw, columns, step, stop):
    require(len(set(columns)) == len(columns), "duplicate probe")
    times = []
    traces = {k: [] for k in columns}
    for line in raw.splitlines():
        clock, *values = line.split()
        t = float(clock) * 1e12
        require(
            (not times and t == 0) or times and 0 < t - times[-1] <= step + 0.001,
            "lost sample",
        )
        times.append(t)
        # Only the recorded transaction and its setup can enter this recalc.
        if t >= 64990:
            for name, val in zip(columns, values, strict=True):
                traces[name].append(float(val))
    require(times and abs(times[-1] - stop) < 0.001, "truncated waveform")
    x = bisect_left(times, 64990)
    return len(times), times[x:], traces


def nearest(times, t):
    j = bisect_left(times, t)
    require(0 < j < len(times), "missing data at requested sample")
    return j - int(times[j] + times[j - 1] >= 2 * t)


def crossings(times, signal, middle, start):
    """Signed times by linear interpolation between successive samples."""
    out = []
    for i in range(start + 1, len(signal)):
        a, b = signal[i - 1], signal[i]
        if a != middle and min(a, b) <= middle <= max(a, b):
            # Count arrivals at the threshold once, including exact sample hits.
            x0, x1 = times[i - 1], times[i]
            out.append((b > a, (x1 * (middle - a) + x0 * (b - middle)) / (b - a)))
    return out


def reduce(raw, meta, case, *, truth=expected):
    count, times, y = samples(raw, meta["columns"], meta["step_ps"], meta["stop_ps"])
    v = {"tt": 1.2, "ss": 1.08, "ff": 1.32}[meta["corner"]]

    def logic(w, j):
        return 0 if y[w][j] <= 0.2 * v else 1 if y[w][j] >= 0.8 * v else None

    before = nearest(times, 72500)
    start = nearest(times, 65000)
    p = float(meta["period_ps"])
    old, new = case["stimulus"][:2], case["stimulus"][2:]
    devices = meta["registers"]
    output = case.get("output", 7)
    targets = [f"lane_{n}.sampled[{output}]" for n in case["lanes"]]
    require(meta["targets"] == targets, "changed channels")
    failures = []
    measured = {}
    for j, fin in [(before, False), (-1, True)]:
        values = truth(old, new, fin)
        for wire in devices:
            if fin and wire in targets:
                continue
            if logic(wire + "/Q", j) != values[wire]:
                failures.append((wire, "final" if fin else "preload"))
    for pin in ("clk", *(w + "/CLK" for w in devices)):
        edges = crossings(times, y[pin], v / 2, start)
        measured[pin] = [t for sign, t in edges if sign]
        valid = [sign for sign, t in edges] == [True, False, True, False] and logic(
            pin, start
        ) == logic(pin, -1) == 0
        if pin == "clk" and valid:
            valid = all(
                abs(x - t) < 0.01
                for x, t in zip(measured[pin], (73000, 73000 + p), strict=True)
            )
        if not valid:
            failures.append((pin, "clock"))
    bits = []
    differences = []
    details = []
    for w in targets:
        pin = w + "/D"
        edges = crossings(times, y[pin], v / 2, start)
        good = (
            [int(e) for e, t in edges] == [case["new"]]
            and logic(pin, before) == case["old"]
            and logic(pin, -1) == case["new"]
        )
        if not good:
            failures.append((w, "D"))
        q = logic(w + "/Q", -1)
        bits.append(q)
        if q is None:
            failures.append((w, "ambiguous"))
        clocks = measured[w + "/CLK"]
        d = edges[0][1] if good else None
        delta = d - clocks[-1] if good and len(clocks) == 2 else None
        differences.append(delta)
        details.append((clocks, d))
    return count, failures, bits, differences, details


def verify(raw, summary, case, *, truth=expected, size=122):
    report = summary["observations"]
    count, reasons, bits, delta, details = reduce(
        raw, summary["model"], case, truth=truth
    )
    require(
        count == summary["record"]["rows"]
        and report["clocks"] == size
        and report["bits"] == bits
        and sorted(map(tuple, report["wrong"])) == sorted(reasons)
        and report["state"] == ("unqualified" if reasons else "qualified"),
        "independent score mismatch",
    )

    def agree(a, b):
        if a is None or b is None:
            return a is b
        return isclose(a, b, rel_tol=0, abs_tol=1e-5)

    for (clocks, d), dt, expected in zip(
        details, delta, report["signals"], strict=True
    ):
        require(
            agree(d, expected["D_ps"])
            and agree(dt, expected["D_minus_capture_ps"])
            and all(
                agree(a, b) for a, b in zip(clocks, expected["clock_ps"], strict=True)
            ),
            "arrival time changed",
        )
