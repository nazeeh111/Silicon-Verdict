"""Reconstruct the scheduled states without the RTL model or the recording reader."""

from bisect import bisect_left
from decimal import Decimal, localcontext
from itertools import pairwise

from characterization.carrier import startup
from manufacturing.records import digest, formatted, require


def expected(row):
    """Closed forms for the bus image after each of the six clocks."""
    a, b, m = (row[k] for k in ("a", "b", "monitor"))
    require(m == (b if row["trial"] == "sham" else 1), "monitor policy")
    x = 21 * a + 25 * b
    y = 546 * a + 625 * b
    left = (b * 2 + int(b < 128)) % 256
    right = (m // 2) + 128 * int(m % 2 == 0)
    written = [b, b, b, m] + [b] * 11
    images = {
        "reset": [0] * 15 + [0],
        "load": [b] * 15 + [8],
        "write": written + [8],
        "arm": written + [0],
        "launch": [a, a ^ b, left, right, 255 - b, 255 - a]
        + [x % 256] * 8
        + [a ^ b, 1],
        "final": [
            a,
            b,
            (left * 2 + int(left < 128)) % 256,
            (right // 2) + 128 * int(right % 2 == 0),
            b,
            255 - a,
        ]
        + [y % 256] * 8
        + [b, 3],
    }
    return {
        name: [
            int(c)
            for c in format(int.from_bytes(bytes(image), "little"), "0124b")[::-1]
        ]
        for name, image in images.items()
    }


def times(row):
    t = 18500 + row["period_ps"]
    return (2850, 8300, 12500, 18000, t - 100, t + 2500, t + 2750, t + 3000)


def clocks(edges, row):
    """One rise and fall per pin per interval, with a separate source check."""
    t = row["period_ps"] * 1000
    start = [1500000, 5500000, 9250000, 13500000, 18500000, 18500000 + t]
    high = min(1000000, t // 2)
    require(set(edges) == {"clk", *(str(i) + "_CLK" for i in range(124))}, "clock pins")
    require(
        edges["clk"]["up_fs"] == start
        and edges["clk"]["down_fs"]
        == [2500000, 6500000, 10250000, 14500000, 18500000 + high, 18500000 + t + high],
        "source phases",
    )
    invalid = []
    for label, values in edges.items():
        up, down = values["up_fs"], values["down_fs"]
        require(all(type(v) is int for v in up + down), "clock precision")
        good = len(up) == len(down) == 6 and all(
            a - 1000 <= p < q < b
            for (a, b), p, q in zip(
                pairwise(start + [row["end_ps"] * 1000]), up, down, strict=True
            )
        )
        require(values["valid"] is good, "clock veto")
        if not good:
            invalid.append(label)
    return sorted(invalid)


def infer(values):
    """Interval check on rounded printouts. Report uncertainty at a rail boundary."""
    require(len(values) == 3 and all(type(x) is int for x in values), "rounded sample")
    if any(v in (-100000, 200000, 800000, 1100000) for v in values):
        return "boundary"
    if min(values) > -100000 and max(values) < 200000:
        return 0
    if min(values) > 800000 and max(values) < 1100000:
        return 1
    return None


def compact(row, rec):
    require(
        formatted(rec["source"]) == formatted(row)
        and type(rec["rows"]) is int
        and rec["rows"] > 0
        and type(rec["rail_aJ"]) is int,
        "trace provenance",
    )
    startup.checked(rec["diagnostics"])
    want = expected(row)
    require(rec["clocks_sha256"] == digest(formatted(rec["edges"])), "clock binding")
    veto = {"clock": clocks(rec["edges"], row)}
    ambiguous = 0
    snapshots = []
    for t, shot in zip(times(row), rec["samples"], strict=True):
        left, right = shot["neighbors_fs"]
        require(
            type(left) is type(right) is int
            and t == shot["t_ps"]
            and left <= t * 1000 <= right <= left + 10000,
            "sample time",
        )
        states = shot["states"]
        require(len(states) == 124, "state length")
        for val, sample in zip(states, shot["samples_ppm"], strict=True):
            require(val is None or type(val) is int and val in (0, 1), "stored bit")
            ref = infer(sample)
            if ref == "boundary":
                ambiguous += 1
            else:
                require(ref == val, "voltage threshold")
        snapshots.append(states)
    for k, seen in zip(
        ("reset", "load", "write", "arm", "launch"), snapshots[:5], strict=True
    ):
        veto[k] = [i for i, bit in enumerate(seen) if bit != want[k][i]]
    settled = [
        u if u == v == w else None for u, v, w in zip(*snapshots[5:], strict=True)
    ]
    veto["controls"] = [
        i
        for i, z in enumerate(settled)
        if (i < 48 or i >= 112) and z != want["final"][i]
    ]
    result = {
        "veto": veto,
        "settled": settled,
        "expected": want["final"],
        "valid": not any(veto.values()),
    }
    require(
        formatted(result) == formatted({k: rec[k] for k in result}),
        "stored decision or veto",
    )
    return ambiguous


def consensus(row, records):
    """Reconstruct both endpoints directly from the last six snapshots."""
    left, right = records["base"], records["fine"]
    valid = left["valid"] and right["valid"]
    want = expected(row)["final"]
    raw = [s["states"] for record in (left, right) for s in record["samples"][-3:]]
    values = [a[0] if len(set(a)) == 1 else None for a in zip(*raw, strict=True)]
    trials = []
    correct = (546 * row["a"] + 625 * row["b"]) % 256
    for j in range(6, 14):
        bit = 8 * j + row["bit"]
        byte = values[j * 8 : j * 8 + 8]
        actual = None if None in byte else int("".join(map(str, byte[::-1])), 2)
        trials.append(
            {
                "lane": j,
                "observed": actual,
                "expected": correct,
                "selected_bit": values[bit],
                "bit_pass": values[bit] == want[bit]
                if valid and values[bit] is not None
                else None,
                "byte_pass": actual == correct
                if valid and actual is not None
                else None,
            }
        )
    return {
        "valid": valid,
        "veto": [left["veto"], right["veto"]],
        "resolution_disagreements": [
            i
            for i, (x, y) in enumerate(
                zip(left["settled"], right["settled"], strict=True)
            )
            if x != y
        ],
        "unresolved": [i for i, b in enumerate(values) if b is None],
        "lanes": trials,
        "rail_aJ": [left["rail_aJ"], right["rail_aJ"]],
    }


def raw_audit(data, columns, row, record):
    """Independent decimal sampling and integral on the serialized signal grid."""
    labels = {k: i for i, k in enumerate(columns, 1)}
    with localcontext() as ctx:
        ctx.prec = 45
        ts = [Decimal(str(z[0])) * 10**12 for z in data]

        def sample(name, i):
            return Decimal(str(data[i][labels[name]]))

        def value(name, t):
            j = bisect_left(ts, t)
            if t == ts[j]:
                return sample(name, j)
            u, v = ts[j - 1], ts[j]
            return ((v - t) * sample(name, j - 1) + (t - u) * sample(name, j)) / (v - u)

        first = 18250
        last = 21500 + row["period_ps"]
        grid = [(first, value("current", first))]
        grid.extend(
            (t, sample("current", i)) for i, t in enumerate(ts) if first < t < last
        )
        grid.append((last, value("current", last)))
        integral = sum((v - u) * (a + b) for (u, a), (v, b) in pairwise(grid)) * -600000
        require(
            abs(integral - record["rail_aJ"]) <= Decimal("0.5001"),
            "signed supply integral",
        )

        def decode(v):
            if Decimal("-0.12") <= v <= Decimal("0.24"):
                return 0
            if Decimal("0.96") <= v <= Decimal("1.32"):
                return 1
            return None

        for t, shot in zip(times(row), record["samples"], strict=True):
            k = bisect_left(ts, t)
            a = k if ts[k] == t else k - 1
            for i, z in enumerate(shot["states"]):
                name = str(i) + "_Q"
                neighbors = [
                    decode(sample(name, a)),
                    decode(value(name, t)),
                    decode(sample(name, k)),
                ]
                observed = neighbors[0] if len(set(neighbors)) == 1 else None
                require(z == observed, "decimal voltage bins")
