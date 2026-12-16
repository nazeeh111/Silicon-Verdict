"""Evaluate the two previously fixed choices, including every unavailable block."""

import argparse
import csv
import io
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import product

from manufacturing.records import digest, formatted, require

from . import forecast as f
from . import frame

ROOT = frame.ROOT
SPLIT_COMMIT = "49f23b8b8d4d17aa9a0601942fe481247b2821fa"
CHOICES_COMMIT = "a216e1eac5f388234f1fd0b8cb21dcdccc65a549"
SUMMARY = ROOT / "study.json"
DETAILS = ROOT / "blocks.csv"
EXPECTED = "d736cc93b5eab7beb95f6840fca7b0b02c88b1a8003c506f1f1e0d4aca10a83a"
PAIRS = tuple("".join(map(str, q)) for q in f.PAIRS)
MENU = tuple("0123") + PAIRS + ("0123",)
PRED = ("distinct", "empirical")
GRIDS = ("development", "within", "transfer", "duplicates", "accelerator")
SIGNS = ("same", "reversed", "tied", "unavailable")
HALF = F(5, 1000)


def label(indices):
    return "".join(map(str, indices))


def show(x):
    return None if x is None else str(x)


def avg(items):
    items = list(items)
    return sum(items, F(0)) / len(items) if items else None


@dataclass(frozen=True)
class Row:
    index: int
    tag: str
    status: str
    cells: int | None
    wns: F | None
    post: F | None
    tns: F | None
    arrival: F | None
    usable: F | None

    @property
    def closed(self):
        return (
            self.usable
            if self.usable is not None and self.post >= 0 and self.tns >= 0
            else None
        )


def decode(index, row):
    cells, ok, t = f.fields(row)
    item = Row(
        index,
        row["tag"],
        row["status"],
        cells,
        f.value(row["wns"]),
        f.value(row["spef_wns"]),
        f.value(row["spef_tns"]),
        f.value(row["critical_path_ns"]),
        t,
    )
    require(ok == (item.usable is not None), "invalid availability")
    return item


def evidence(raw):
    sealed = f.freeze(raw)
    groups = frame.verify(raw)
    reader = csv.DictReader(io.StringIO(raw.decode("ascii"), newline=""), strict=True)
    records = {j: row for j, row in enumerate(reader, 1)}
    results = {q: {} for q in (*GRIDS, "second")}
    repeats = []
    mixed = {}
    roster = sealed["training"]
    for key, g in groups.items():
        idx = g["positions"]
        family = g["role"]
        if family == "absent":
            require(not any(idx), "missing group")
            continue
        if family == "partial":
            require(
                list(map(len, idx)) == [1, 0, 0, 0], "unexpected partial observation"
            )
            continue
        spec = sealed["predictions"].get(key)
        choices = {t: label(roster[t]) for t in PRED}
        if spec:
            require(
                spec["role"] == family
                and all(label(spec[t]) == choices[t] for t in PRED)
                and spec["any"] == f.eligibility(g),
                "different choice",
            )
        else:
            require(family == "development", "unassigned test data")
        alternatives = []
        for j, positions in enumerate(idx):
            rows = [decode(k, records[k]) for k in positions]
            require(
                rows and all(r.tag == key + "_s" + str(j) for r in rows),
                "record assignment",
            )
            alternatives.append(rows)
        results[family][key] = tuple(v[0] for v in alternatives)
        if family == "duplicates":
            results["second"][key] = tuple(v[1] for v in alternatives)
            mixed[key] = tuple(product(*alternatives))
            for a, b in alternatives:
                repeats.append(
                    {
                        "tag": a.tag,
                        "positions": [a.index, b.index],
                        "changed": [
                            col
                            for col in frame.HEADER
                            if records[a.index][col] != records[b.index][col]
                        ],
                    }
                )
    require(
        len(mixed) == 18
        and all(len(x) == 16 for x in mixed.values())
        and len(repeats) == 72,
        "duplicate pairing",
    )
    return sealed, groups, records, results, repeats, mixed


def take(v, k):
    return min((v[int(code)] for code in k if v[int(code)] is not None), default=None)


def point(values, pair):
    available = take(values, "0123")
    got = take(values, pair)
    loss = f.ratio(values, tuple(map(int, pair)))
    require(0 <= loss <= 1 and (got is None) == (loss == 1), "endpoint mismatch")
    return loss, got, None if got is None else got / available - 1


def delta(x, policies):
    return point(x, policies[0])[0] - point(x, policies[1])[0]


def vertices(x, policies):
    if any(t is not None and t <= HALF for t in x):
        return None
    tests = [
        delta(
            [None if v is None else v + s for v, s in zip(x, signs, strict=True)],
            policies,
        )
        for signs in product((-HALF, HALF), repeat=4)
    ]
    return min(tests), max(tests)


def order(a, b, score):
    u, v = (a.cells, b.cells) if score == "cells" else (a.wns, b.wns)
    x, y = (a.usable, b.usable) if score == "cells" else (a.post, b.post)
    if None in (u, v, x, y, a.usable, b.usable):
        return "unavailable"
    direction = (u - v) * (x - y)
    return "reversed" if direction < 0 else "same" if direction > 0 else "tied"


def trend(blocks, identical):
    ranks = {k: Counter() for k in ("cells", "wns")}
    differences = {}
    for i, j in f.PAIRS:
        changes = Counter()
        for entries in blocks.values():
            left, right = entries[i], entries[j]
            for method, ledger in ranks.items():
                ledger[order(left, right, method)] += 1
            a, b = left.usable, right.usable
            changes["availability"] += (a is None) != (b is None)
            changes["faster_first"] += a is not None and b is not None and a < b
            changes["faster_second"] += a is not None and b is not None and a > b
            changes["different_cells"] += (
                None not in (left.cells, right.cells) and left.cells != right.cells
            )
            changes["both"] += None not in (a, b)
        differences[str(i) + str(j)] = {
            "identical_training_signature": [i, j] in identical,
            **changes,
        }
    require(
        all(sum(x.values()) == 6 * len(blocks) for x in ranks.values()),
        "unaccounted ranking pair",
    )
    return {
        "ranks": {k: {t: v[t] for t in SIGNS} for k, v in ranks.items()},
        "pairwise": differences,
    }


def compare(tables, groups, policies):
    require(tables, "no blocks")
    n = len(tables)
    losses = {k: [point(t, k) for t in tables.values()] for k in MENU}
    means = {k: avg(q[0] for q in vals) for k, vals in losses.items()}
    blocked = sum(t is None for _, t, _ in losses["0123"])
    stats = {}
    for k, v in losses.items():
        missing = sum(t is None for _, t, _ in v)
        stats[k] = {
            "records": n - missing,
            "missed_opportunities": missing - blocked,
            "bounded_loss": show(means[k]),
            "relative_excess_on_returned": show(
                avg(e for _, _, e in v if e is not None)
            ),
        }
    d, e = policies
    shifts = {k: delta(v, policies) for k, v in tables.items()}
    common = [
        (x[2], y[2])
        for x, y in zip(losses[d], losses[e], strict=True)
        if x[1] is not None and y[1] is not None
    ]
    omit = {
        str(c): show(
            avg(x for k, x in shifts.items() if groups[k]["coordinates"][0] != c)
        )
        for c in frame.PERIOD
        if any(groups[k]["coordinates"][0] == c for k in tables)
    }
    tests = [vertices(t, policies) for t in tables.values()]
    if any(t is None for t in tests):
        stress = None
    else:
        stress = [show(avg(t[j] for t in tests)) for j in (0, 1)]
    return {
        "trials": n,
        "no_strategy": blocked,
        "fixed": stats,
        "uniform_pair_mean": show(avg(means[k] for k in PAIRS)),
        "best_fixed_pairs_in_hindsight": [
            k for k in PAIRS if means[k] == min(means[q] for q in PAIRS)
        ],
        "wins": sum(v < 0 for v in shifts.values()),
        "losses": sum(v > 0 for v in shifts.values()),
        "ties": sum(v == 0 for v in shifts.values()),
        "mean_delta": show(avg(shifts.values())),
        "both_returned": {
            "n": len(common),
            "relative_excess": {
                k: show(avg(row[i] for row in common)) for i, k in enumerate(policies)
            },
        },
        "leave_clock_out_tenths_ns": omit,
        "vertex_mean_bounds": stress,
    }


def classify(data, groups):
    outcomes = Counter()
    for k, items in data.items():
        flag = f.eligibility(groups[k])
        found = any(r.usable is not None for r in items)
        outcomes[("T" if flag == found else "F") + ("P" if flag else "N")] += 1
    return {
        **{k: outcomes[k] for k in ("TP", "FP", "TN", "FN")},
        "errors": outcomes["FP"] + outcomes["FN"],
        "always_yes_errors": outcomes["TN"] + outcomes["FP"],
        "always_no_errors": outcomes["TP"] + outcomes["FN"],
    }


def inventory(rows):
    rows = list(rows)
    return {
        "n": len(rows),
        "status": dict(Counter(r.status for r in rows)),
        "usable": sum(r.usable is not None for r in rows),
        "closed": sum(r.closed is not None for r in rows),
        "missing": {
            q: sum(getattr(r, q) is None for r in rows)
            for q in ("cells", "wns", "arrival", "post", "tns")
        },
        "closure_disagreements": sum(
            r.usable is not None and r.closed is None for r in rows
        ),
        "unusable_complete": sum(r.status == "PASS" and r.usable is None for r in rows),
    }


def calculate(raw):
    sealed, groups, records, data, repeats, mixtures = evidence(raw)
    methods = [label(sealed["training"][t]) for t in PRED]
    counts = {}
    stream = io.StringIO()
    csvfile = csv.writer(stream, lineterminator="\n")
    csvfile.writerow(
        [
            "population",
            "block",
            "source_row_0",
            "source_row_1",
            "source_row_2",
            "source_row_3",
            "usable_ns_0",
            "usable_ns_1",
            "usable_ns_2",
            "usable_ns_3",
            "availability_forecast",
            "distinct_pair",
            "empirical_pair",
            "distinct_returned_ns",
            "empirical_returned_ns",
            "distinct_loss_exact",
            "empirical_loss_exact",
            "distinct_minus_empirical_exact",
        ]
    )
    for group, blocks in data.items():
        tested = {"usable": {}, "closed": {}}
        for k, cases in blocks.items():
            for mode, table in tested.items():
                table[k] = tuple(getattr(r, mode) for r in cases)
            vals = tested["usable"][k]
            points = [point(vals, q) for q in methods]
            csvfile.writerow(
                [
                    group,
                    k,
                    *[x.index for x in cases],
                    *["" if x is None else f"{float(x):.6f}" for x in vals],
                    int(f.eligibility(groups[k])),
                    *methods,
                    *["" if t is None else f"{float(t):.6f}" for _, t, _ in points],
                    *[show(loss) for loss, _, _ in points],
                    show(delta(vals, methods)),
                ]
            )
        counts[group] = {
            "observations": inventory(r for rows in blocks.values() for r in rows),
            "gap_rule": classify(blocks, groups),
            **trend(blocks, sealed["training"]["identical"]),
            **{
                mode: compare(tables, groups, methods)
                for mode, tables in tested.items()
            },
        }
    extensions = {}
    for mode in ("usable", "closed"):
        ranges = {}
        for k, assignments in mixtures.items():
            shifts = [
                delta([getattr(r, mode) for r in tup], methods) for tup in assignments
            ]
            ranges[k] = [min(shifts), max(shifts)]
        primary = F(counts["transfer"][mode]["mean_delta"]) * 102
        small = F(counts["accelerator"][mode]["mean_delta"]) * 5
        extensions[mode] = {
            "cpu_all_120_mean_bounds": [
                show((primary + sum(t[j] for t in ranges.values())) / 120)
                for j in (0, 1)
            ],
            "cpu_repeated_ranges": {k: list(map(show, v)) for k, v in ranges.items()},
            "accelerator_120_outer": [show((small + x) / 120) for x in (-115, 115)],
        }
    partial = [
        decode(pos, records[pos])
        for v in groups.values()
        if v["role"] == "partial"
        for seq in v["positions"]
        for pos in seq
    ]
    require(
        len(partial) == 1
        and len(records) == sum(q["observations"]["n"] for q in counts.values()) + 1,
        "not all observations represented",
    )
    body = stream.getvalue().encode("ascii")
    outcome = F(counts["transfer"]["usable"]["mean_delta"])
    return {
        "evidence": f.REPLICA,
        "physical": False,
        "decision": "HOLD",
        "approved": False,
        "split_commit": SPLIT_COMMIT,
        "selection_commit": CHOICES_COMMIT,
        "predictions": f.LOCK,
        "raw_sha256": frame.RAW,
        "blocks_sha256": digest(body),
        "methods": dict(zip(PRED, methods, strict=True)),
        "primary_success": outcome < 0,
        "record_count": len(records),
        "repeated_records": repeats,
        "repeated_different": sum(bool(r["changed"]) for r in repeats),
        "incomplete_accelerator": inventory(partial),
        "sets": counts,
        "extensions": extensions,
    }, body


def replay(write=False):
    require(
        digest((ROOT / "data/LICENSE").read_bytes()) == frame.NOTICE,
        "attribution changed",
    )
    result, details = calculate(frame.SOURCE.read_bytes())
    body = formatted(result)
    if write:
        require(not DETAILS.exists() and not SUMMARY.exists(), "study already issued")
        with DETAILS.open("xb") as h:
            h.write(details)
        with SUMMARY.open("xb") as h:
            h.write(body)
    require(
        (write or digest(body) == EXPECTED)
        and SUMMARY.read_bytes() == body
        and DETAILS.read_bytes() == details,
        "changed study",
    )
    print(digest(body), "HOLD. Retrospective software data only.")
    for k, v in result["sets"].items():
        z = v["usable"]
        print(
            k,
            z["trials"],
            z["wins"],
            z["ties"],
            z["losses"],
            "delta pp",
            float(F(z["mean_delta"]) * 100),
        )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    replay(**vars(cli.parse_args()))
