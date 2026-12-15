"""Require one target to work for every uniform grid in a closed sample-rate band."""

import argparse
from fractions import Fraction as F
from itertools import pairwise, product

from manufacturing.records import digest, formatted, require

from . import screen
from .bounds import UNIT, Reader, ceildiv

MILLION = 1_000_000
D = UNIT * MILLION
REPORT = screen.ROOT / "band.json"
HASH = "5ca4353e54455fa641425436dd061e4768cab88679dd9953157e078731881af4"


def validate(ppm):
    require(
        type(ppm) is int and 0 <= ppm < MILLION,
        "ppm must be a nonnegative integer below a million",
    )


def window(reader, ppm):
    """Minimum and maximum actual sample rate multiplied by 1e6."""
    validate(ppm)
    return reader.rate * (MILLION - ppm), reader.rate * (MILLION + ppm)


def endpoints(p, r, ppm):
    """Tight infimum and supremum of the measurement interval in half-fs."""
    lo, hi = window(r, ppm)
    a = p - r.jitter
    b = p + r.jitter
    require(a > 0, "period must exceed jitter")
    count = r.first + r.second - 1
    left = a * lo // D
    right = ceildiv(b * lo, D)
    # At the next floor step the lower bound jumps upwards. Each
    # successive left-hand limit is larger than the previous one.
    bottom = F((left - count) * D, lo if left < count else hi)
    if (left + 1) * D <= hi * a and left > count:
        bottom = F((left - count) * a, left + 1)
    # The upper term can be largest either at the left endpoint or
    # just after its next ceil jump. Later peaks are smaller.
    top = F((right + count) * D, lo)
    if right * D < hi * b:
        top = max(top, F((right + 1 + count) * b, right))
    return bottom - r.u, top + r.u


def cost(p, r, ppm):
    lo, hi = endpoints(p, r, ppm)
    return max(p - lo, hi - p)


def feasible(p, r, radius, ppm):
    """Integer decision, including jumps coincident with either endpoint."""
    lo, hi = window(r, ppm)
    a, b = p - r.jitter, p + r.jitter
    count = r.first + r.second - 1
    left, right = a * lo // D, ceildiv(b * lo, D)
    low, high = p - radius + r.u, p + radius - r.u
    require(low > 0 and a > 0, "clock or rate out of range")
    if (left - count) * D < low * lo:
        return False
    if (left + 1) * D > hi * a:
        if (left - count) * D < low * hi:
            return False
    elif (left - count) * a < low * (left + 1):
        return False
    return (right + count) * D <= high * lo and (
        right * D >= hi * b or (right + 1 + count) * b <= high * right
    )


def exhaustive(p, r, ppm):
    """Independent small-domain sweep of every constant-index region."""
    lo, hi = map(F, window(r, ppm))
    breaks = {lo, hi}
    for edge in (p - r.jitter, p + r.jitter):
        for k in range(int(edge * lo // D) + 1, int(edge * hi // D) + 1):
            breaks.add(F(k * D, edge))
    bounds = []

    def sample(center, freq):
        # Search all last-low index differences compatible with the
        # command range in this cell, then evaluate at its endpoint.
        first = int((p - r.jitter) * center // D) - 3
        last = int((p + r.jitter) * center // D) + 3
        for k in range(first, last + 1):
            if (k - r.first) * D < (p + r.jitter) * center and (k + r.second) * D > (
                p - r.jitter
            ) * center:
                bounds.append(
                    ((k - r.first) * D / freq - r.u, (k + r.second) * D / freq + r.u)
                )

    seq = sorted(breaks)
    for t in seq:
        sample(t, t)
    for x, y in pairwise(seq):
        sample((x + y) / 2, x)
        sample((x + y) / 2, y)
    return min(a for a, _ in bounds), max(b for _, b in bounds)


def choose(targets, r, radius, ppm):
    validate(ppm)
    picked = {}
    for key, vals in targets.items():
        for p in vals:
            if feasible(p, r, radius, ppm):
                picked[key] = p
                break
    return picked


def report():
    joint = screen.limits()["both"]
    cases = {}
    checks = 0
    ppm = 50
    for tag, wid in product(("fixed15", "integer17"), screen.WIDTHS):
        _, rad, grid = screen.TESTS[tag]
        choices = {k: v.candidates(rad, grid) for k, v in joint.items()}
        first, second = screen.WIDTHS[wid]
        sample = Reader(1000, first, second)
        stop = ceildiv(sample.guaranteed_msa(rad) * MILLION, 1000 * (MILLION - ppm))
        counts = []
        picked = {}
        extra = {}
        for rate in range(1, stop + 1):
            r = Reader(rate * 1000, first, second)
            table = choose(choices, r, rad, ppm)
            counts.append(len(table))
            if len(table) == 6 and not picked:
                picked = {"gsa": rate, "period_twice_fs": table}
            if (
                rate in (16, 100, 109, 125, 160, 179, 200, 250, 320, 400)
                or rate == picked.get("gsa")
                or rate == stop
            ):
                for k, options in choices.items():
                    for t in options:
                        # Compare the extremum against an independent sweep
                        # until the first feasible choice, also for failures.
                        v = exhaustive(t, r, ppm)
                        require(
                            v == endpoints(t, r, ppm), "different sample-rate envelope"
                        )
                        checks += 1
                        if max(t - v[0], v[1] - t) <= rad:
                            require(table.get(k) == t, "alternative rate choice")
                            break
                    else:
                        require(k not in table, "false pass")
                extra[str(rate)] = table
        misses = [i for i, n in enumerate(counts, 1) if n != 6]
        require(counts[-1] == 6 and picked and misses, "rate envelope")
        cases[tag + "/" + wid] = {
            "first": picked,
            "all_integers_from_gsa": max(misses) + 1,
            "sufficient_integer_gsa": stop,
            "counts_from_one_gsa": counts,
            "examples": extra,
        }
    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "evidence": "sample_rate_sensitivity",
        "ppm": ppm,
        "jitter": sample.jitter,
        "u": sample.u,
        "source_sha256": screen.transfer.HASH,
        "checked_sweeps": checks,
        "cases": cases,
    }


def replay(write=False):
    record = report()
    body = formatted(record)
    if write:
        with REPORT.open("xb") as f:
            f.write(body)
    require(
        (write or digest(body) == HASH) and REPORT.read_bytes() == body,
        "rate band changed",
    )
    for tag, item in record["cases"].items():
        print(
            tag,
            item["first"]["gsa"],
            item["all_integers_from_gsa"],
            len(item["examples"].get("125", {})),
        )
    print(record["checked_sweeps"], "independent period sweeps", digest(body), "HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    replay(**vars(cli.parse_args()))
