"""Re-read full raw voltage series without resampling. Diagnostics never promote a trial."""

from bisect import bisect_left, bisect_right
from itertools import pairwise

from manufacturing.records import digest, formatted, require

from . import independent


def bracket(t, y, when):
    """Left, interpolated, right. An exact saved time has zero bracket length."""
    a = bisect_right(t, when) - 1
    b = bisect_left(t, when)
    require(0 <= a <= b < len(t), "unavailable checkpoint")
    fraction = 0 if a == b else (when - t[a]) / (t[b] - t[a])
    return y[a], y[a] + (y[b] - y[a]) * fraction, y[b]


def rails(seq, bit, v):
    """Smallest signed voltage margin to 20% or 80% as a fraction of the rail."""
    require(bit in (0, 1) and v > 0, "ambiguous rail")
    return (min(seq) - 0.8 * v) / v if bit else (0.2 * v - max(seq)) / v


def pulses(times, voltages, v, limits):
    all_edges = independent.crossings(times, voltages, v / 2, 0)
    post = [(e, t) for e, t in all_edges if t >= 65000]
    bracket_low = max(bracket(times, voltages, 65000)) <= 0.2 * v
    # Include the preparation pulses, especially the last, shortened high.
    widths = [
        (0 if a else 1, end - start) for (a, start), (_, end) in pairwise(all_edges)
    ]
    margins = [value - limits[level] for level, value in widths]
    bad = sum(x < 0 for x in margins)
    complete = [sign for sign, t in all_edges] == [True, False] * 9
    data = {
        "count": len(all_edges),
        "post_command": [int(e) for e, t in post],
        "low_at_command": bracket_low,
        "spacing_checks": len(margins),
        "width_errors": bad,
        "min_margin_ps": min(margins) if margins else None,
        "prime_high_ps": widths[12][1] if complete else None,
        "valid": complete
        and [e for e, t in post] == [True, False] * 2
        and bracket_low
        and bad == 0,
    }
    rises = [t for e, t in post if e]
    return data, rises[-1] if len(rises) == 2 else None


def transitions(t, y, v, old, new, bit, capture):
    changes = [(e, x) for e, x in independent.crossings(t, y, v / 2, 0) if x >= 65000]
    clean = (bit == old and not changes) or (
        bit == new
        and len(changes) == 1
        and changes[0][0] == bool(new)
        and capture is not None
        and changes[0][1] >= capture
    )
    return {
        "clean": clean,
        "signs": [int(e) for e, x in changes],
        "closest_to_capture_ps": min((x - capture for e, x in changes), key=abs)
        if changes and capture is not None
        else None,
    }


def inspect(data, summary, case, widths, *, truth=independent.expected):
    meta = summary["model"]
    observation = summary["observations"]
    t = [row[0] * 1e12 for row in data]
    v = {"tt": 1.2, "ff": 1.32, "ss": 1.08}[meta["corner"]]
    regs = meta["registers"]
    targets = meta["targets"]
    idx = {k: i + 1 for i, k in enumerate(meta["columns"])}
    require(
        len(idx) == 1 + len(regs) * 2 + len(targets) and set(regs) <= widths.keys(),
        "probe list",
    )

    def trace(k):
        col = idx[k]
        return [r[col] for r in data]

    issues = []
    old = truth(case["stimulus"][:2], case["stimulus"][2:], False)
    new = truth(case["stimulus"][:2], case["stimulus"][2:], True)
    tail = t[-1] - 1000
    first = bisect_left(t, tail)
    checked = []

    def check(key, initial, last):
        y = trace(key)
        before = rails(bracket(t, y, 72500), initial, v)
        end = (
            rails([bracket(t, y, tail)[1], *y[first:]], last, v)
            if last is not None
            else None
        )
        if before < 0 or end is None or end < 0:
            issues.append([key, "level"])
        checked.append((key, before, end))
        return y

    clocks = {}
    signal = []
    if observation["state"] != "qualified":
        issues.append(["primary", "unqualified"])
    for w in regs:
        clocks[w], capture = pulses(t, trace(w + "/CLK"), v, widths[w])
        if not clocks[w]["valid"]:
            issues.append([w, "pulse"])
        if w in targets:
            i = targets.index(w)
            bit = observation["bits"][i]
            check(w + "/D", case["old"], case["new"])
            y = check(w + "/Q", case["old"], bit)
            result = transitions(t, y, v, case["old"], case["new"], bit, capture)
            if not result["clean"]:
                issues.append([w, "change"])
            signal.append({"wire": w, "bit": bit, **result})
        else:
            check(w + "/Q", old[w], new[w])
    external, _ = pulses(t, trace("clk"), v, (0, 0))
    dense = [row for row in clocks.values() if row["min_margin_ps"] is not None]
    primes = [row["prime_high_ps"] for row in dense if row["prime_high_ps"] is not None]
    end = [e for w, b, e in checked if e is not None]
    return {
        "passes": not issues,
        "issues": issues,
        "targets": sorted(signal, key=lambda q: targets.index(q["wire"])),
        "input": external,
        "clocks": len(clocks),
        "clock_digest": digest(formatted(clocks)),
        "pulse_intervals": sum(r["spacing_checks"] for r in clocks.values()),
        "width_violations": sum(r["width_errors"] for r in clocks.values()),
        "bad_clocks": sum(not r["valid"] for r in clocks.values()),
        "smallest_width_margin_ps": min(
            (r["min_margin_ps"] for r in dense), default=None
        ),
        "shortest_prime_ps": min(primes, default=None),
        "tail_points": len(t) - first,
        "level_wires": len(checked),
        "preload_rail_margin": min(b for w, b, e in checked),
        "tail_rail_margin": min(end, default=None),
        "levels_digest": digest(formatted(checked)),
    }
