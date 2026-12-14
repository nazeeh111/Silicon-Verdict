"""Rebuild the intervals without using the observed STA skew or correction."""

from functools import lru_cache
from statistics import mean, median

from benchmark.product.sources import need, sha
from characterization.paired.search import minus, plus

from . import device

PLAN = "ab5544788aa678c1df480f2cb4429ef3f76abaaf10e57cf8c4ba0f83dd0e257d"
METHODS = ("raw", "scaled", "separate", "rounded")


def validate(sdc):
    factors = [s.strip() for s in sdc.decode().splitlines() if "timing_derate" in s]
    need(
        sha((device.BASE / "derates.md").read_bytes()) == PLAN
        and sorted(factors)
        == ["set_timing_derate -early 0.9500", "set_timing_derate -late 1.0500"]
        and b"set_clock_uncertainty 0.2500" in sdc,
        "wrong timing constraints",
    )


@lru_cache(None)
def branch(t, reg):
    entries = []
    n, p = reg, "CLK"
    used = set()
    while True:
        need(n not in used, "cyclic clock")
        used.add(n)
        entries.append((n, p, t.interconnect(n, p, 0)))
        src = t.net.source(n, p)
        if src == "clk":
            break
        n, port = src.split(".")
        need(
            port == "X" and t.net.kind[n].startswith("sg13cmos5l_buf_"),
            "unexpected clock cell",
        )
        entries.append((n, port, t.arcs[n, "A", 0]))
        p = "A"
    result = tuple(reversed(entries))
    need(summed(result) == t.clock(reg, 0), "clock trace")
    return result


def summed(seq):
    return plus((0, 0), *(r[-1] for r in seq))


def split(a, b):
    n = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        n += 1
    need(set(a[n:]).isdisjoint(set(b[n:])), "rejoined clock")
    return n


def mult(bounds, q):
    return tuple(q * k for k in bounds)


def envelope(summary, source, target):
    data = plus(
        summary["clock_to_q_ps"], summary["combinational_ps"], summary["wire_ps"]
    )
    setup = summary["setup_ps"]
    common = split(source, target)
    uncertainty = (250000, 250000)

    def interval(a, b):
        return minus(
            plus(mult(plus(data, summed(a)), 1050), mult(setup, 1000), uncertainty),
            mult(summed(b), 950),
        )

    late, early = source[common:], target[common:]
    adjusted = interval(late, early)
    count = summary["logic_stages"]
    # clock-to-Q, one cell and one wire per hop, then the D wire
    allowance = 525 * (len(late) + 2 * count + 2) + 475 * len(early) + 500
    low, high = adjusted
    share = summed(source[:common])
    return {
        "common_entries": common,
        "launch_entries": len(late),
        "capture_entries": len(early),
        "sdf_clock_removal_fs": share[1] * 1050 - share[0] * 950,
        "rounding_allowance_fs": allowance,
        "estimates": {
            "raw": mult(summary["period_ps"], 1000),
            "scaled": interval(source, target),
            "separate": adjusted,
            "rounded": (low - allowance, high + allowance),
        },
    }


def observe(row, table):
    chain = row["condition"]
    estimate = envelope(
        row["sdf"],
        branch(table, chain["launch_q"][:-2]),
        branch(table, chain["capture_d"][:-2]),
    )
    estimate.update(
        {
            "period_fs": row["period_fs"],
            "sta_removal_fs": -row["terms_fs"]["remove_pessimism"],
            "q": chain["launch_q"],
            "d": chain["capture_d"],
        }
    )
    return estimate


def miss(q, range_fs):
    a, b = range_fs
    need(a <= b and type(a) is int and type(b) is int, "bad endpoints")
    return q - a if q < a else q - b if q > b else 0


def describe(rows):
    need(rows and len({r["d"] for r in rows}) == len(rows), "endpoint coverage")
    data = {}
    for m in METHODS:
        distances = [miss(r["period_fs"], r["estimates"][m]) for r in rows]
        magnitudes = [abs(x) for x in distances]
        above = sum(x > 0 for x in distances)
        below = sum(x < 0 for x in distances)
        widths = [r["estimates"][m][1] - r["estimates"][m][0] for r in rows]
        old = [abs(miss(r["period_fs"], r["estimates"]["raw"])) for r in rows]
        p = max(range(len(rows)), key=lambda i: magnitudes[i])
        data[m] = {
            "covered": len(rows) - above - below,
            "n": len(rows),
            "above": above,
            "below": below,
            "max_distance_fs": max(magnitudes),
            "mean_distance_fs": mean(magnitudes),
            "median_distance_fs": median(magnitudes),
            "fraction_covered": (len(rows) - above - below) / len(rows),
            "mean_width_fs": mean(widths),
            "max_width_fs": max(widths),
            "max_miss_at": rows[p]["d"] if magnitudes[p] else None,
            "raised_distance": [
                r["d"] for r, x, y in zip(rows, magnitudes, old, strict=True) if x > y
            ],
        }
    return data
