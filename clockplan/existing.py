"""Check whether any optimal one-setting adder plan can be extended.

Partition the hardware grid into complete cells, including the periods
between input interval endpoints. No solver code is used in the enumeration.
"""

import itertools
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

from . import audit, examples
from .records import Grid, Protocol, parse, predict, require
from .sheets import packed


def alternatives():
    p = Protocol(Grid(), reversal=True)
    inputs = examples.encode(examples.adder())
    source = audit.inputs([predict(t, p) for t in parse(inputs)], p)
    jobs = audit.eligible(source, p.grid, p.delivery)
    # Break at every first included or first excluded picosecond.
    event = sorted(
        {tick for seq, _ in jobs.values() for a, b in seq for tick in (a, b + 1000)}
    )
    masks = Counter()
    regions = []
    for left, end in itertools.pairwise(event):
        mask = frozenset(
            (case, i)
            for case, (seq, _) in jobs.items()
            for i, (lo, hi) in enumerate(seq)
            if lo <= left <= hi
        )
        if mask:
            masks[mask] += (end - left) // 1000
            regions.append((mask, left, end - 1000))

    def credit(selected):
        return {
            key: w
            for key, (seq, w) in jobs.items()
            if all((key, i) in selected for i in range(len(seq)))
        }

    scores = {x: sum(credit(x).values()) for x in masks}
    best = max(scores.values())
    leading = {x for x in masks if scores[x] == best}
    tags = {tuple(sorted(credit(m))) for m in leading}
    require(best > 0 and len(tags) == 1, "multiple optimal rosters")
    (roster,) = tags
    locked = max_retained = free = 0
    extend = Counter()
    pairs = 0
    both = 0
    for x, y in itertools.combinations_with_replacement(masks, 2):
        if x == y and masks[x] < 2:
            continue
        got = credit(x | y)
        w = sum(got.values())
        pairs += 1
        if x in leading or y in leading:
            locked = max(locked, w)
            if x in leading:
                extend[x] = max(extend[x], w)
            if y in leading:
                extend[y] = max(extend[y], w)
        if set(roster) <= set(got):
            max_retained = max(max_retained, w)
        if w > free:
            both = 0
            free = w
        if w == free:
            both += 1
    require(locked < free and set(extend.values()) == {locked}, "unconfirmed loss")
    study = json.loads((Path(__file__).with_name("outcomes.json")).read_bytes())[
        "profiles"
    ][0]
    require(
        study["model"] == "b108"
        and study["budget"]["1"]["best"]["weight"] == best
        and study["budget"]["2"]["best"]["weight"] == free,
        "different primary solver",
    )
    return {
        "schema": "silicon-verdict-existing-settings-1",
        "measurements": 0,
        "approved": False,
        "decision": "HOLD",
        "physical": False,
        "evidence": "retrospective_conditional_setup",
        "profile": "b108",
        "step_fs": p.grid.step,
        "model_error_fs": p.model,
        "delivery_error_fs": p.delivery,
        "useful_periods": sum(masks.values()),
        "membership_patterns": len(masks),
        "membership_pairs": pairs,
        "optimal_pairs": both,
        "best_single_ranges_fs": [[a, b] for m, a, b in regions if m in leading],
        "best_single_settings": sum(masks[m] for m in leading),
        "single_cases": list(roster),
        "single_weight": best,
        "keep_setting_weight": locked,
        "keep_cases_weight": max_retained,
        "best_pair_weight": free,
        "total_weight": 1 << 65,
        "coverage_ratio": str(Fraction(free, locked)),
    }


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    target = Path(__file__).with_name("existing.json")
    data = alternatives()
    raw = packed(data)
    if cli.parse_args().record:
        with target.open("xb") as f:
            f.write(raw)
    require(target.read_bytes() == raw, "different extension result")
    print(raw.decode())
