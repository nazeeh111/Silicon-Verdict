"""Cross-check the internal probes against the branch trace and the known logic state."""

from decimal import ROUND_CEILING, ROUND_FLOOR, localcontext
from decimal import Decimal as D
from itertools import pairwise

from manufacturing.records import digest, require

from ... import simulator
from .. import independent, metric

ACTIVE = {"B1": 1, "Y": 0, "nor_B": 0, "nor_Y": 1}


def decimal_check(text, times, names, settings):
    case = settings["case"]
    v = independent.VOLT[case["corner"]]
    end = independent.STOP_FS[case["corner"]]
    last = {}
    history = {name: [] for name in ACTIVE}
    expected = {"A1": case["level"], "A2": 0, "B2": 1, "C1": 0, "nor_A": 0}
    if case["set"] == "clamp":
        expected["stored"] = (case["q"] >> 29) & 1
    else:
        require(expected["A1"] == (case["q"] >> 29) & 1, "unforced A1 mismatch")
    require(
        set(names) == set(expected) | set(ACTIVE) and len(names) == len(set(names)),
        "probe columns",
    )
    prev = None
    sides = [0, 0]
    for line, stamp in zip(text.splitlines(), times, strict=True):
        now, *points = map(D, line.split())
        t = now * 10**15
        require(now == D(stamp) and (prev is None or prev < t), "misaligned timestamps")
        arming = t <= 500000
        settling = t >= end - 500000
        sides[0] += arming
        sides[1] += settling
        for name, value in zip(names, points, strict=True):
            require(value.is_finite(), "nonfinite internal voltage")
            if name in expected:
                require(
                    abs(value - v * expected[name]) <= v / 5,
                    "unstable side input " + name,
                )
                continue
            if arming or settling:
                target = 1 - ACTIVE[name] if arming else ACTIVE[name]
                require(abs(value - v * target) <= v / 5, "unexpected plateau " + name)
            delta = value - v / 2
            if name in last:
                before = last[name]
                if not before:
                    require(
                        delta
                        and history[name]
                        and int(delta > 0) == history[name][-1][1],
                        "tangent or flat edge",
                    )
                elif (before < 0 <= delta) or (before > 0 >= delta):
                    crossing = (t * abs(before) + prev * abs(delta)) / (
                        abs(before) + abs(delta)
                    )
                    history[name].append(
                        [
                            round(crossing),
                            int(delta > before),
                            int(prev.to_integral_value(rounding=ROUND_FLOOR)),
                            int(t.to_integral_value(rounding=ROUND_CEILING)),
                        ]
                    )
            last[name] = delta
        prev = t
    require(min(sides) > 10, "short plateau")
    for name, events in history.items():
        require(
            len(events) % 2 == 1
            and all(
                row[1] == (ACTIVE[name] ^ (j % 2))
                and row[0] > 1000000
                and row[2] <= row[0] <= row[3]
                for j, row in enumerate(events)
            ),
            "wrong edge polarity or time " + name,
        )
    return history


def read(raw, probes, settings, summary):
    case = settings["case"]
    names = settings["taps"]
    times = [line.split(maxsplit=1)[0] for line in raw.splitlines()]
    require(len(times) == summary["rows"], "wrong D trace length")
    with localcontext() as ctx:
        ctx.prec = 46
        history = decimal_check(probes, times, names, settings)
    data = simulator.parse(probes, names)
    v = float(simulator.VIEWS[case["corner"]][0])
    # Compare threshold crossings from independent binary and decimal code paths.
    for node, events in history.items():
        points = metric.edges(data, names.index(node) + 1, v)
        require(
            [[round(t * 1000), sense] for t, sense in points]
            == [e[:2] for e in events],
            "different internal crossing " + node,
        )
    arrivals = {name: edges[-1][0] for name, edges in history.items()}
    arrivals["D"] = summary["endpoints"]["29"]["crossings_fs"][-1]
    order = ("B1", "Y", "nor_B", "nor_Y", "D")
    intervals = [arrivals[j] - arrivals[i] for i, j in pairwise(order)]
    return {
        "probe_sha256": digest(probes.encode()),
        "edges": history,
        "segment_fs": dict(
            zip(("B1_Y", "wire_Y", "nor", "wire_D"), intervals, strict=True)
        ),
    }
