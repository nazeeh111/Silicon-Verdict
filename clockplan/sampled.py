"""Compare clock delivery with the interval that an ideal sampler could recover."""

import argparse
from dataclasses import replace
from fractions import Fraction as Q
from hashlib import sha256
from itertools import combinations
from pathlib import Path

from . import audit, examples, sheets, solve
from .records import Grid, Protocol, parse, predict, require

HERE = Path(__file__).resolve().parent
PLAN = "00bd9db67376deb59238b79d187c7614b74d3b3deb71ec98aed5b37389a66e1e"
RATES = (16, 32, 64, 80, 100, 160, 320, 500, 1000)
TOTAL = 1 << 65


def population(trials, p):
    candidates = [predict(trial, p) for trial in trials]
    result = solve.universe(candidates, p.grid, p.delivery)
    reference = audit.eligible(audit.inputs(candidates, p), p.grid, p.delivery)
    require(result == reference, "interval audit disagreement")
    return result


def raw_members(baseline, p, requests):
    """Compare rational sample brackets with original, unsampled lane bounds."""
    pairs = sheets.brackets(p, requests)
    members = []
    for c in baseline:
        if c.problems:
            continue
        if all(
            any(
                Q(r["minimum_fs"]) >= b.low and Q(r["maximum_fs"]) < b.high + 1
                for r in pairs
            )
            for b in c.bounds
        ):
            members.append(c.trial.id)
    return members


def compact(jobs, cap, keep):
    answer, points = solve.solve(jobs, cap, keep)
    active = audit.support(jobs, points)
    require(
        sum(active.values()) == answer
        and not audit.possible(jobs, cap, answer + 1, keep)
        and not audit.possible(jobs, len(points) - 1, answer, keep),
        "wrong budget or objective",
    )
    require(len(points) <= cap and set(keep) <= set(points), "changed request budget")
    return {
        "settings_fs": points,
        "cases": len(active),
        "fraction": str(Q(answer, TOTAL)),
    }


def confirm(jobs, cap, answer):
    """Enumerate distinct useful endpoint combinations using a bit mask per case."""
    labels = sorted(jobs)
    keys = sorted({w for row, _ in jobs.values() for w in row})
    bits = {interval: 1 << j for j, interval in enumerate(keys)}
    masks = {sum(bits[a, b] for a, b in keys if a <= t <= b) for _, t in keys}
    want = [(sum(bits[w] for w in set(jobs[k][0])), jobs[k][1]) for k in labels]
    best = 0
    for taken in combinations(masks, min(cap, len(masks))):
        mask = 0
        for x in taken:
            mask |= x
        best = max(best, sum(n for need, n in want if need & mask == need))
    require(best == TOTAL * Q(answer["fraction"]), "independent mask enumeration")


def panel(trials, delivery):
    base = Protocol(Grid(), reversal=True, delivery=delivery)
    candidates = [predict(t, base) for t in trials]
    jobs = population(trials, base)
    modes = {
        "one": (1, ()),
        "two": (2, ()),
        "three": (3, ()),
        "preserve": (2, (47901000,)),
    }
    direct = {k: compact(jobs, *args) for k, args in modes.items()}
    # Use the actual robust settings returned by the CLI when testing transfer.
    for k, (cap, keep) in modes.items():
        protocol = replace(base, keep=keep)
        result = solve.optimize(candidates, protocol, cap)
        audit.check(candidates, protocol, cap, result)
        require(Q(direct[k]["fraction"]) == Q(result.value, TOTAL), "direct maximum")
        direct[k]["settings_fs"] = result.points
    rates = {}
    for rate in RATES:
        p = replace(base, rate=rate, guard=2000)
        enclosing = p.guard + p.delivery - (-2_000_000 // rate)
        worst = population(trials, replace(base, delivery=enclosing))
        sampled = population(trials, p)
        outcome = {}
        for name, (n, keep) in modes.items():
            selected = compact(sampled, n, keep)
            if not keep:
                confirm(sampled, n, selected)
            active = raw_members(candidates, p, selected["settings_fs"])
            require(
                sorted(active)
                == sorted(audit.support(sampled, selected["settings_fs"])),
                "raw replay",
            )
            fixed = direct[name]["settings_fs"]
            prev = raw_members(candidates, p, fixed)
            transfer = sum(c.trial.weight for c in candidates if c.trial.id in prev)
            adverse = compact(worst, n, keep)
            require(
                TOTAL * Q(selected["fraction"]) >= transfer
                and Q(adverse["fraction"])
                <= Q(selected["fraction"])
                <= Q(direct[name]["fraction"]),
                "incompatible enclosures",
            )
            outcome[name] = {
                "sampled": selected,
                "symmetric": adverse,
                "reuse_fraction": str(Q(transfer, TOTAL)),
                "retained": len(prev),
                "first_case": active[0] if active else None,
            }
        rates[str(rate)] = {
            "possible": len(sampled),
            "bound_fs": enclosing,
            "plans": outcome,
        }
        print(
            delivery,
            rate,
            *[
                f"{k}={r['sampled']['fraction']},{r['symmetric']['fraction']},{r['reuse_fraction']}"
                for k, r in outcome.items()
            ],
            flush=True,
        )
    return {"direct": direct, "rates": rates}


def study():
    require(
        sha256((HERE / "reader-plan.md").read_bytes()).hexdigest() == PLAN,
        "plan changed",
    )
    data = examples.encode(examples.adder())
    trials = parse(data)
    require(
        len(trials) == 268 and sum(t.weight for t in trials) == TOTAL, "denominator"
    )
    return {
        "schema": "silicon-verdict-b108-sample-envelope-1",
        "plan": PLAN,
        "evidence": "retrospective_ideal_sampling_model",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "measurements": 0,
        "source": sha256(data).hexdigest(),
        "threshold_error_fs": 25000,
        "reader_fs": 2000,
        "cases": len(trials),
        "total_weight": TOTAL,
        "step_fs": 1000,
        "by_delivery_fs": {str(j): panel(trials, j) for j in (0, 25000)},
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    opts = cli.parse_args()
    raw = sheets.packed(study())
    dest = HERE / "sampling.json"
    if opts.record:
        with dest.open("xb") as out:
            out.write(raw)
    require(dest.read_bytes() == raw, "different sampled settings")
    print("Verified all delivery and sampling comparisons", sha256(raw).hexdigest())
