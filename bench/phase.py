"""Offline, optional UI0-to-clock protocol. No period-mode import or instrument control."""

import argparse
import hashlib
import re
from collections import defaultdict
from pathlib import Path

from .model import (LANES, byte_array, digest, dumps, expected, label, loads, names, number,
                    positive, require, utc)

ENDPOINT = "ui0_select_to_capture"
# 127 -> 128 toggles every adder bit. Reverse the same state pairs.
REQUIRED = [[126, 1, 127, 1], [127, 1, 126, 1], [1, 126, 1, 127], [1, 127, 1, 126],
            [64, 63, 66, 62], [66, 62, 64, 63]]
TIERS = {"phase_fixture": "phase_fixture", "asic_phase_prediction": "asic_phase_observation"}


def check(f):
    names(f, "schema endpoint evidence run_id gds_sha256 procedure_sha256 lanes predicted_phase_ps "
             "condition_id voltage_mv temperature_c tolerance_mv tolerance_c u_mv u_c "
             "vectors early_ps late_ps grid_ps repeats seed scope")
    require(f["schema"] == "sv-phase-freeze-v1" and f["endpoint"] == ENDPOINT and
            f["evidence"] in TIERS, "wrong phase freeze")
    require(label(f["run_id"]) and label(f["condition_id"]) and
            all(re.fullmatch("[a-f0-9]{64}", f[k]) for k in ("gds_sha256", "procedure_sha256")),
            "missing phase implementation identity")
    keys = set(map(str, LANES))
    require(set(f["lanes"]) == set(f["predicted_phase_ps"]) == keys and
            all(type(x) is str and x.strip() for x in f["lanes"].values()) and
            all(number(x) for x in f["predicted_phase_ps"].values()), "phase lane predictions")
    v = f["vectors"]
    require(type(v) is list and all(x in v for x in REQUIRED) and
            all(byte_array(x, 4) and x[:2] != x[2:] for x in v) and
            len(set(map(tuple, v))) == len(v), "transition corpus")
    check_grid(f)


def check_grid(f):
    """Shared clock/select waveform requirements, independent of the data source."""
    v = f["vectors"]
    require(positive(f["voltage_mv"]) and number(f["temperature_c"]) and all(
        positive(f["u_" + unit]) and positive(f["tolerance_" + unit]) and
        f["u_" + unit] <= f["tolerance_" + unit] for unit in ("mv", "c")), "environment")
    g = f["grid_ps"]
    require(type(g) is list and len(g) >= 2 and g == sorted(set(g)) and
            all(type(x) is int for x in g + [f["early_ps"], f["late_ps"]]) and
            type(f["seed"]) is int and type(f["repeats"]) is int and f["repeats"] >= 2
            and len(v) * len(g) * f["repeats"] <= 500000, "phase grid")
    s = f["scope"]
    names(s, "id valid_from valid_until select clock min_mv max_mv low_max_mv high_min_mv "
             "max_sample_ps min_guard_ps min_high_ps deskew_u_ps jitter_ps spread_ps "
             "max_error_ps reference_ps reference_u_ps drift_ps")
    require(label(s["id"]) and utc(s["valid_from"]) < utc(s["valid_until"]) and
            all(positive(x) for k, x in s.items() if k.endswith("_ps") and k != "reference_ps")
            and number(s["reference_ps"]) and positive(s["low_max_mv"]) and
            number(s["min_mv"]) and positive(s["high_min_mv"]) and positive(s["max_mv"]) and
            s["min_mv"] < s["low_max_mv"] < s["high_min_mv"] < s["max_mv"], "scope limits")
    for ch in (s["select"], s["clock"]):
        names(ch, "plane threshold_mv delay_ps u_ps u_mv")
        require(label(ch["plane"]) and number(ch["delay_ps"]) and positive(ch["u_ps"]) and
                positive(ch["u_mv"]) and positive(ch["threshold_mv"]) and
                s["low_max_mv"] < ch["threshold_mv"] < s["high_min_mv"], "channel calibration")
    require(s["select"]["plane"] != s["clock"]["plane"], "distinct planes required")
    margin = s["max_error_ps"]
    require(2 * s["max_sample_ps"] < min(s["min_guard_ps"], s["min_high_ps"]) and
            f["early_ps"] + margin < min(0, g[0] - margin) and
            f["late_ps"] - margin > max(0, g[-1] + margin), "slow controls need headroom")


def schedule(f):
    """Tuple in JSON form, [kind, vector index, repeat, requested signed separation in ps]."""
    check(f)
    yield from grid_schedule(f)


def grid_schedule(f):
    """Caller verifies the endpoint-specific freeze before enumerating."""
    indices = range(len(f["vectors"]))
    yield ["cal_pre", -1, 0, f["scope"]["reference_ps"]]
    for i in indices:
        yield ["early", i, 0, f["early_ps"]]
        yield ["late", i, 0, f["late_ps"]]
    for r in range(f["repeats"]):
        grid = [["sample", i, r, d] for i in indices for d in f["grid_ps"]]
        yield from sorted(grid, key=lambda row: digest(dumps([f["seed"], row]).encode()))
    for i in reversed(indices):
        yield ["late", i, 1, f["late_ps"]]
        yield ["early", i, 1, f["early_ps"]]
    yield ["cal_post", -1, 0, f["scope"]["reference_ps"]]


def _rise(rows, s, channel, column):
    """Bracket crossings between definite sample states and refer to the named plane."""
    ch = s[channel]
    threshold, dv = ch["threshold_mv"], ch["u_mv"]
    high_floor = s["high_min_mv"] + dv
    low_ceiling = s["low_max_mv"] - dv
    require(rows[0][column] <= low_ceiling and
            (rows[-1][column] >= high_floor if channel == "select"
             else rows[-1][column] <= low_ceiling), channel + " idle levels")
    edges, last, high = [], 0, False
    for i, (t, *_) in enumerate(rows):
        mv = rows[i][column]
        require(s["min_mv"] + dv <= mv <= s["max_mv"] - dv, channel + " swing")
        if abs(mv - threshold) <= dv:
            continue
        if (mv > threshold) != high:
            edges.append((rows[last][0], t, i))
            high = not high
        elif i and last != i - 1:
            raise ValueError(channel + " ambiguous excursion")
        last = i
    require(len(edges) == (1 if channel == "select" else 2), channel + " edge count")
    guard = s["min_guard_ps"] + 2 * ch["u_ps"]
    require(edges[0][0] - rows[0][0] >= guard and rows[-1][0] - edges[-1][1] >= guard,
            channel + " short guard")
    if channel == "clock":
        require(edges[1][0] - edges[0][1] >= s["min_high_ps"] + 2 * ch["u_ps"]
                and max(x[2] for x in rows[edges[0][2]:edges[1][2]]) >= high_floor,
                "runt clock")
    a, b, _ = edges[0]
    return a - ch["delay_ps"] - ch["u_ps"], b - ch["delay_ps"] + ch["u_ps"]


def phase(rows, s):
    require(type(rows) is list and len(rows) >= 6 and
            all(type(x) is list and len(x) == 3 and all(number(y) for y in x) for x in rows)
            and all(0 < b[0] - a[0] <= s["max_sample_ps"] for a, b in zip(rows, rows[1:])),
            "simultaneous samples required")
    a, b = _rise(rows, s, "select", 1)
    c, d = _rise(rows, s, "clock", 2)
    u = s["deskew_u_ps"] + s["jitter_ps"]
    return c - b - u, d - a + u


def readback(dut, vector, kind):
    names(dut, "vector before after again diag")
    require(byte_array(dut["vector"], 4) and dut["vector"] == vector and
            byte_array(dut["diag"], 6) and dut["diag"] == vector + [0x53, 0x56] and
            all(byte_array(dut[k], 16) for k in ("before", "after", "again")),
            "phase payload or diagnostic mismatch")
    a, b, c, d = vector
    result = dut["after"]
    require(dut["before"] == expected(a, b, 6) and result == dut["again"] and
            result[15] == 7, "prime, count or stable read failed")
    target = expected(a, b, 7) if kind == "early" else expected(c, d, 7)
    mismatch = {i for i in range(15) if result[i] != target[i]}
    require(kind == "sample" or not mismatch, "early or late control failed")
    return mismatch


def contradictory(groups, lane):
    """Return true only when no single threshold explains the repeats.

    A failure at an unknown lead in [a,b] implies a <= threshold. A pass
    implies threshold <= b. Both are possible exactly at the boundary.
    Comparing only the set of failing levels loses within-level evidence.
    """
    greatest_failure, least_pass = float("-inf"), float("inf")
    for group in groups:
        for lo,hi,errors in group:
            if lane in errors:
                greatest_failure=max(greatest_failure,lo)
            else:
                least_pass=min(least_pass,hi)
    return greatest_failure > least_pass


def _bracket(groups, lane):
    if any(max(a[1] for a in first) >= min(b[0] for b in second)
           for first, second in zip(groups, groups[1:])):
        return ["unresolved", None, None]
    if contradictory(groups, lane):
        return ["nonmonotonic", None, None]
    fails = [[lo for lo, _, errors in group if lane in errors] for group in groups]
    if not any(fails):
        return ["left_censored", None, max(x[1] for x in groups[0])]
    if all(fails):
        return ["right_censored", max(fails[-1]), None]
    k = fails.index([])
    if any(fails[k:]):
        return ["nonmonotonic", None, None]
    return ["bracketed", max(fails[k - 1]), max(x[1] for x in groups[k])]


def validate(freeze, raw):
    data = freeze.read_bytes()
    f = loads(data)
    check(f)
    s = f["scope"]
    grids = defaultdict(list)
    references, centers = [], defaultdict(list)
    h = hashlib.sha256()
    last = utc(s["valid_from"])
    with raw.open("rb") as stream:
        def take():
            line = stream.readline()
            require(line.endswith(b"\n"), "incomplete phase archive")
            h.update(line)
            return loads(line)

        head = take()
        names(head, "schema endpoint evidence freeze_sha256 gds_sha256 lab_id lot_id device_id")
        require(head["schema"] == "sv-phase-raw-v1" and head["endpoint"] == ENDPOINT and
                head["evidence"] == TIERS[f["evidence"]] and head["freeze_sha256"] == digest(data)
                and head["gds_sha256"] == f["gds_sha256"] and
                all(label(head[k]) for k in ("lab_id", "lot_id", "device_id")), "phase binding")
        for count, event in enumerate(schedule(f), 1):
            row = take()
            kind, i, _, target = event
            calibration = i == -1
            names(row, "utc event samples" + ("" if calibration else " voltage_mv temperature_c dut"))
            require(dumps(row["event"]) == dumps(event), "phase event order")
            timestamp = utc(row["utc"])
            require(last <= timestamp < utc(s["valid_until"]), "calibration interval")
            last = timestamp
            lo, hi = phase(row["samples"], s)
            require(target - s["max_error_ps"] <= lo <= hi <= target + s["max_error_ps"],
                    "phase outside envelope")
            center = (lo + hi) / 2
            if calibration:
                u = s["reference_u_ps"]
                require(lo <= target + u and hi >= target - u, "known delay mismatch")
                references.append(center)
                continue
            centers[target].append(center)
            for key, suffix in (("voltage_mv", "mv"), ("temperature_c", "c")):
                require(number(row[key]) and abs(row[key] - f[key]) + f["u_" + suffix] <=
                        f["tolerance_" + suffix], "environment mismatch")
            wrong = readback(row["dut"], f["vectors"][i], kind)
            if kind == "sample":
                grids[i, target].append((lo, hi, wrong))
        h_before = h.hexdigest()
        require(take() == {"phase_sha256": h_before, "observations": count} and not stream.read(1),
                "invalid phase seal")
    require(abs(references[1] - references[0]) <= s["drift_ps"], "reference drift")
    require(all(max(v) - min(v) <= s["spread_ps"] for v in centers.values()), "phase jitter spread")
    results = []
    for i, (a, b, c, d) in enumerate(f["vectors"]):
        levels = [grids[i, target] for target in f["grid_ps"]]
        before, after = expected(a, b, 6), expected(c, d, 7)
        for lane in range(15):
            status, lo, hi = _bracket(levels, lane) if before[lane] != after[lane] else (
                "insensitive", None, None)
            results.append(dict(vector_index=i, lane=lane, status=status,
                                failed_phase_lower_ps=lo, passed_phase_upper_ps=hi,
                                mismatches=[sum(lane in x[2] for x in group) for group in levels]))
    return dict(head, schema="sv-phase-report-v1", raw_sha256=h.hexdigest(),
                grid_ps=f["grid_ps"], results=results)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    sub = args.add_subparsers(dest="command", required=True)
    sub.add_parser("plan").add_argument("freeze", type=Path)
    run = sub.add_parser("validate")
    run.add_argument("freeze", type=Path)
    run.add_argument("raw", type=Path)
    options = args.parse_args()
    if options.command == "plan":
        f = loads(options.freeze.read_bytes())
        for event in schedule(f):
            i = event[1]
            print(dumps(dict(event=event, vector=None if i == -1 else f["vectors"][i])))
    else:
        print(dumps(validate(options.freeze, options.raw)))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError) as exc:
        raise SystemExit(f"phase check stopped: {exc}") from exc
