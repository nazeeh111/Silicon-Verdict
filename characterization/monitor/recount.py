"""Recount this published experiment from the sample triples and the input freeze.

The checker accepts only this observation set. It has no dependency on the
acquisition, calibration or decision modules and no simulator or device I/O.
"""

import argparse
import csv
import json
from collections import Counter
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

HOME = Path(__file__).resolve().parent
BASE = HOME / "records"
TRIALS = ("low", "middle", "high")
POLICIES = ("conservative", "nominal", "fitted")
NAMES = ("direct", "signed", "binary", "skew")
LANES = {"four": (0, 1, 1, 0, 2, 3, 3, 2), "exchange4": (1, 0, 0, 1, 3, 2, 2, 3)}
PROBES = ("w00061-3", "w00122-4", "w00534-3", "w03035-3", "w50816-7")
SCHEDULE = "560f6dd8720d943dc91e78190dde78ef074707e02ef7f37317df6a148a8e666d"
RESULTS = "4a650c2fdccfe5cc2c4eb7bcda527272692b8c290b1f16b0e95f3d468c2f6c05"
OUT = BASE / "recount.json"


def check(v, reason):
    if not v:
        raise ValueError(reason)


def load(file, expected=None):
    payload = file.read_bytes()
    if expected is not None:
        check(sha256(payload).hexdigest() == expected, "receipt " + str(file))
    return json.loads(payload)


def rail(triple):
    check(
        len(triple) == 3
        and not set(triple).intersection((-100000, 200000, 800000, 1100000)),
        "requires raw threshold check",
    )
    if min(triple) > -100000 and max(triple) < 200000:
        return 0
    if min(triple) > 800000 and max(triple) < 1100000:
        return 1
    return None


def settled(pair):
    six = []
    for r in pair:
        check(
            r["valid"] is True
            and not any(r["veto"].values())
            and len(r["samples"]) == 8,
            "control or incomplete sample",
        )
        for sample in r["samples"][-3:]:
            voltage = [rail(t) for t in sample["samples_ppm"]]
            check(
                len(voltage) == 124 and voltage == sample["states"],
                "state disagreement",
            )
            six.append(voltage)
    check(len(six) == 6, "resolution coverage")
    return [p[0] if p.count(p[0]) == len(p) else None for p in zip(*six, strict=True)]


def readings(schedule, index):
    seen = set()
    labels = {}
    totals = Counter()
    withheld = []
    bank = {}
    for m, i, part in product(LANES, range(5), ("check", "rank")):
        tag = PROBES[i]
        short = "abcde"[i]
        ref = index[f"{m}/{short}/{part}"]
        folder = BASE / m / short / part
        proof = load(folder / "transient-preload.json", ref["receipt"])
        refs = proof["manifest"]["files"]
        source = load(
            folder / "monitor-readings.json",
            refs["audit/transient/reports/monitor-readings.json"],
        )
        check(
            source["physical"] is source["approved"] is False
            and source["schedule"] == SCHEDULE,
            "study changed",
        )
        word, bit = map(int, tag[1:].split("-"))
        q, a = divmod(word, 256)
        ideal = (546 * a + 625 * q) % 256
        for condition in (
            ("low", "guard", "sham") if part == "check" else ("middle", "high")
        ):
            records = []
            for quality in ("base", "fine"):
                name = f"mon-{m}-{tag}-{condition}-{quality}"
                obs = source["records"][name]
                job = schedule["jobs"][name]
                check(
                    name not in seen
                    and obs["source"] == job
                    and job["bit"] == bit
                    and job["a"] == a
                    and job["b"] == q
                    and job["monitor"] == (q if condition == "sham" else 1)
                    and obs["waveform_sha256"]
                    == refs["audit/transient/reports/" + name + ".json"],
                    "acquisition identity",
                )
                totals["samples"] += obs["rows"]
                seen.add(name)
                records.append(obs)
            values = settled(records)
            bank[m, tag, condition] = [obs["rail_aJ"] for obs in records]
            for j, b in enumerate(values):
                if b is None:
                    withheld.append([m, tag, condition, j])
            for lane in range(6, 14):
                bits = values[lane * 8 : (lane + 1) * 8]
                actual = None if None in bits else int("".join(map(str, bits[::-1])), 2)
                bit_ok = (
                    None if bits[bit] is None else bits[bit] == ((ideal >> bit) & 1)
                )
                byte_ok = None if actual is None else ideal == actual
                if condition == "guard":
                    check(byte_ok is True, "guard")
                labels[m, tag, condition, lane] = (ideal, actual, bit_ok, byte_ok)
    check(seen == schedule["jobs"].keys() and len(labels) == 400, "coverage")
    diffs = [
        v - w
        for m, tag in product(LANES, PROBES)
        for v, w in zip(bank[m, tag, "low"], bank[m, tag, "sham"], strict=True)
    ]
    check(
        all(
            labels[m, t, "low", i] == labels[m, t, "sham", i]
            for m, t, i in product(LANES, PROBES, range(6, 14))
        ),
        "sham arithmetic change",
    )
    return labels, {
        "rows": totals["samples"],
        "unresolved": sorted(withheld),
        "rail_differences": len(diffs),
        "private_minus_sham_aJ": [min(diffs), max(diffs)],
        "equal_arithmetic_low_sham": 80,
    }


def project(schedule, observed):
    rows = {}
    with (BASE / "lanes.csv").open(newline="") as f:
        for rec in csv.DictReader(f):
            m, t, p, j = rec["mode"], rec["probe"], rec["trial"], int(rec["lane"])
            key = m, t, p, j
            check(
                key not in rows and rec["method"] == NAMES[LANES[m][j - 6]],
                "table lane",
            )
            job = schedule["jobs"][f"mon-{m}-{t}-{p}-base"]
            check(
                all(
                    str(job[src]) == rec[dest]
                    for src, dest in (
                        ("a", "a"),
                        ("b", "q0"),
                        ("bit", "target"),
                        ("period_ps", "period_ps"),
                        ("monitor", "monitor"),
                        ("probe", "probe"),
                        ("trial", "trial"),
                    )
                )
                and rec["secondary_population"] == str(t != PROBES[0] and p in TRIALS),
                "wrong intervention",
            )
            expected = observed[key]
            for k, value in zip(
                ("expected", "observed", "bit_pass", "byte_pass"), expected, strict=True
            ):
                check(rec[k] == ("" if value is None else str(value)), "CSV divergence")
            check(
                rec["evidence"] == "simulation"
                and rec["control_ok"] == rec["guard_ok"] == "True",
                "CSV control",
            )
            info = schedule["forecasts"]["assignments"][m]["probes"][t]
            for k in POLICIES:
                threshold = info["thresholds_fs"][k][j - 6]
                check(
                    rec[k] == str(threshold <= int(rec["period_ps"]) * 1000),
                    "forecast mismatch",
                )
            rows[key] = rec
    check(rows.keys() == observed.keys(), "different support")
    return rows


def first_failure(values):
    if False in values:
        return False
    return None if None in values else True


def suite(m, labels, endpoint, stated):
    cases = []
    for point in TRIALS:
        got = {}
        for name in NAMES:
            values = [
                r[endpoint]
                for (mode, t, p, j), r in labels.items()
                if mode == m and p == point and NAMES[LANES[m][j - 6]] == name
            ]
            check(len(values) == 10, "two copies on every probe")
            got[name] = first_failure(values)
        check(None not in got.values(), "unresolved method")
        stored = stated["cuts"][point]
        check(got == stored["observed"], "suite not recovered")
        cases.append(got)
    check(
        all(not a[n] or b[n] for a, b in combinations(cases, 2) for n in NAMES),
        "nonmonotone outcome",
    )
    return {n: sum(not item[n] for item in cases) for n in NAMES}


def extrema(values):
    return [min(values), max(values)]


def held(labels, rows, forecasts, endpoint, summary):
    group = [key for key in rows if key[1] != PROBES[0] and key[2] in TRIALS]
    check(len(group) == 192, "new word coverage")
    missing = [key for key in group if labels[key][endpoint] is None]
    check(len(missing) <= 1, "unknown case set changed")
    errors = {k: [] for k in POLICIES}
    losses = {k: [] for k in (*NAMES, *POLICIES)}
    delta = []
    for bits in product((True, False), repeat=len(missing)):
        truth = {k: labels[k][endpoint] for k in group}
        truth.update(dict(zip(missing, bits, strict=True)))
        for policy in POLICIES:
            errors[policy].append(
                sum((rows[k][policy] == "True") != y for k, y in truth.items())
            )
        delta.append(errors["fitted"][-1] - errors["nominal"][-1])
        cost = Counter()
        for m in LANES:
            tally = {}
            for n in NAMES:
                failed = {
                    (t, p)
                    for (layout, t, p, j), y in truth.items()
                    if layout == m and n == NAMES[LANES[m][j - 6]] and not y
                }
                tally[n] = len(failed)
            best = min(tally.values())
            for name in losses:
                method = (
                    name if name in NAMES else forecasts[m]["choices"][name]["pick"]
                )
                cost[name] += tally[method] - best
        for name, values in losses.items():
            values.append(cost[name])
    check(
        {k: extrema(v) for k, v in errors.items()} == summary["held_out_errors"]
        and {k: extrema(v) for k, v in losses.items()}
        == {
            **summary["fixed_choice_excess_failures"],
            **summary["single_method_excess_failures"],
        }
        and extrema(delta) == summary["correction_minus_comparator"]["nominal"],
        "paired forecasts or choice",
    )
    return {
        "possible_labels": 2 ** len(missing),
        "lane_errors": {k: extrema(v) for k, v in errors.items()},
        "excess_cells": {k: extrema(v) for k, v in losses.items()},
        "paired_change": extrema(delta),
    }


def constrained(rows, observed):
    """Sensitivity only. A known bit error rules out the correct byte."""
    errors = Counter()
    implied = []
    n = 0
    for k, (expected, observed_byte, bit, byte) in observed.items():
        if k[1] == PROBES[0] or k[2] not in TRIALS:
            continue
        if byte is None:
            if bit is not False:
                raise ValueError("a correct target cannot resolve an unknown byte")
            implied.append(list(k))
            byte = False
        else:
            check(byte == (expected == observed_byte), "known byte drift")
        check(not byte or bit is True, "byte implies correct target")
        for policy in POLICIES:
            errors[policy] += (rows[k][policy] == "True") != byte
        n += 1
    return {
        "cell_count": n,
        "lane_errors": dict(errors),
        "forced_failures": sorted(implied),
    }


def audit():
    schedule = load(HOME / "schedule.json", SCHEDULE)
    stored = load(BASE / "findings.json")
    check(
        stored["physical"]
        is stored["approved"]
        is stored["training_admission"]
        is False,
        "scope",
    )
    forecasts = schedule["forecasts"]["assignments"]
    observed, source = readings(schedule, load(BASE / "index.json", RESULTS))
    rows = project(schedule, observed)
    record = {
        "schema": "sv-monitor-recount-1",
        "schedule": SCHEDULE,
        "index": RESULTS,
        "physical": False,
        "approved": False,
        **source,
    }
    for key, endpoint in (("bit", 2), ("byte", 3)):
        summary = stored[key]["summary"]
        grid = {
            m: suite(m, observed, endpoint, stored[key]["assignments"][m]["primary"])
            for m in LANES
        }
        wrong = 0
        for m in LANES:
            order = forecasts[m]["predicted_order"]
            for num in (1, 2, 3):
                actual = {n for n in NAMES if grid[m][n] < num}
                wrong += actual != set(order[:num])
        reversals = [
            list(pair)
            for pair in combinations(NAMES, 2)
            if (grid["four"][pair[0]] - grid["four"][pair[1]])
            * (grid["exchange4"][pair[0]] - grid["exchange4"][pair[1]])
            < 0
        ]
        check(
            wrong == summary["refuted"]
            and summary["exact"] == 6 - wrong
            and summary["grid"]["strict_reversals"] == [len(reversals)],
            "grid decisions",
        )
        tally = Counter(str(r[endpoint]) for k, r in observed.items() if k[2] in TRIALS)
        record[key] = {
            "grid": grid,
            "strict_reversals": reversals,
            "refuted": wrong,
            "lanes": dict(tally),
            **held(observed, rows, forecasts, endpoint, summary),
        }
    record["post_hoc_bit_implication"] = constrained(rows, observed)
    record["target_pass_but_byte_fails"] = sum(
        r[2] is True and r[3] is False for k, r in observed.items() if k[2] in TRIALS
    )
    return (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    result = audit()
    if args.record:
        with OUT.open("xb") as dest:
            dest.write(result)
    check(OUT.read_bytes() == result, "changed recount")
    print("Recounted", sha256(result).hexdigest())
