"""Compare complete-case planning with credit for partial work on public models."""

import argparse
import itertools
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

from . import audit, examples, solve
from .records import Grid, Protocol, parse, predict, require
from .sheets import packed

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "outcomes.json"


def greedy(jobs, n):
    """One pass at a time. Break ties by the weight of newly covered windows."""
    options = {v for checks, _ in jobs.values() for _, v in checks}
    points = []
    remaining = jobs
    while len(points) < n and remaining:

        def benefit(x, todo=remaining):
            earns = hits = 0
            for seq, weight in todo.values():
                count = sum(lo <= x <= hi for lo, hi in seq)
                hits += weight * count
                if count == len(seq):
                    earns += weight
            return earns, hits, -x

        best = max(options, key=benefit)
        options.remove(best)
        points.append(best)
        next_round = {}
        for tag, (seq, weight) in remaining.items():
            left = tuple((a, b) for a, b in seq if not a <= best <= b)
            if left:
                next_round[tag] = left, weight
        remaining = next_round
    return tuple(sorted(points))


def fractional(jobs, cap):
    """Optimize the more permissive objective exactly at the same budget."""
    flat = {
        (k, i): ((b,), w) for k, (seq, w) in jobs.items() for i, b in enumerate(seq)
    }
    value, times = solve.solve(flat, cap)
    require(solve.score(flat, times) == value, "partial score")
    return times


def record(jobs, points, total):
    selected = audit.support(jobs, points)
    weight = sum(selected.values())
    require(weight == solve.score(jobs, points), "case alignment")
    return {
        "covered": len(selected),
        "weight": weight,
        "fraction": str(Fraction(weight, total)),
        "requests_fs": list(points),
    }


def study(name, source, protocol, caps):
    cases = [predict(t, protocol) for t in parse(source)]
    total = sum(c.trial.weight for c in cases)
    catalogue = audit.inputs(cases, protocol)
    jobs = audit.eligible(catalogue, protocol.grid, protocol.delivery)
    require(
        jobs == solve.universe(cases, protocol.grid, protocol.delivery),
        "interval disagreement",
    )
    distinct = Counter(x for x, _ in jobs.values())
    outcomes = {}
    for cap in caps:
        ans = solve.optimize(cases, protocol, cap)
        active = audit.check(cases, protocol, cap, ans)
        best = record(jobs, ans.points, total)
        partial = record(jobs, fractional(jobs, cap), total)
        sequential = record(jobs, greedy(jobs, cap), total)
        require(
            sum(active.values()) == best["weight"]
            and best["weight"] >= max(partial["weight"], sequential["weight"]),
            "baseline dominates",
        )
        outcomes[str(cap)] = {
            "best": best,
            "individual_windows": partial,
            "greedy": sequential,
            "max_delivery_fs": ans.tolerance,
            "one_more_fs_weight": ans.next_value,
        }
    full = solve.cover(jobs)
    rows = [(d[0], d[1], d[2][0], d[2][1]) for d in full]
    return {
        "model": name,
        "setup_only": protocol.setup_only,
        "reversal": protocol.reversal,
        "cases": len(cases),
        "universe_weight": total,
        "usable_cases": len(jobs),
        "distinct_windows": len(distinct),
        "eligible_weight": sum(w for _, w in jobs.values()),
        "minimum_settings": len(full),
        "disjoint_intervals": rows,
        "budget": outcomes,
    }


def frontier():
    result = []
    base = Protocol(Grid())
    for depth in (108, 112):
        result.append(
            study(
                "b" + str(depth),
                examples.encode(examples.adder(depth)),
                replace(base, reversal=True),
                range(1, 5),
            )
        )
    for variant in ("binary", "signed"):
        result.append(
            study(
                variant,
                examples.encode(examples.feedback(variant)),
                replace(base, setup_only=True),
                range(1, 6),
            )
        )
    output = {
        "schema": "silicon-verdict-complete-cases-1",
        "decision": "HOLD",
        "measurements": 0,
        "physical": False,
        "approved": False,
        "evidence": "retrospective_conditional_setup",
        "step_fs": 1000,
        "delivery_fs": 25000,
        "model_fs": 25000,
        "profiles": result,
    }
    return output


def verify_menus(data):
    """Third route for small menus. Enumerate all compressed right endpoints."""
    for ps in data["profiles"]:
        raw = examples.encode(
            examples.adder(int(ps["model"][1:]))
            if ps["reversal"]
            else examples.feedback(ps["model"])
        )
        p = Protocol(Grid(), reversal=ps["reversal"], setup_only=ps["setup_only"])
        catalog = audit.inputs([predict(t, p) for t in parse(raw)], p)
        jobs = audit.eligible(catalog, p.grid, p.delivery)
        grouped = Counter()
        for path, w in jobs.values():
            grouped[path] += w
        points = sorted({b for path in grouped for _, b in path})
        # Each bit is a distinct required window. A pattern must hit all its bits.
        keys = sorted({row for seq in grouped for row in seq})
        bits = {row: 1 << i for i, row in enumerate(keys)}
        requirements = Counter()
        for seq, w in grouped.items():
            requirements[sum(bits[b] for b in set(seq))] += w
        masks = {sum(bits[a, b] for a, b in keys if a <= t <= b) for t in points}
        for cap, row in ps["budget"].items():
            k = int(cap)
            best = 0
            for parts in itertools.combinations(masks, min(k, len(masks))):
                mask = 0
                for part in parts:
                    mask |= part
                value = sum(
                    w for need, w in requirements.items() if need & mask == need
                )
                best = max(best, value)
            require(best == row["best"]["weight"], "compressed enumeration")
        print(
            "Enumerated", ps["model"], len(masks), "distinct endpoint masks", flush=True
        )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    opts = cli.parse_args()
    results = frontier()
    verify_menus(results)
    for r in results["profiles"]:
        print(
            r["model"],
            r["cases"],
            r["usable_cases"],
            r["distinct_windows"],
            r["minimum_settings"],
        )
        for cap, c in r["budget"].items():
            print(
                cap,
                *(
                    f"{c[k]['covered']}={c[k]['fraction']}"
                    for k in ("best", "greedy", "individual_windows")
                ),
                c["max_delivery_fs"],
                flush=True,
            )
    raw = packed(results)
    if opts.record:
        with FILE.open("xb") as handle:
            handle.write(raw)
    require(FILE.read_bytes() == raw, "different summary")


if __name__ == "__main__":
    main()
