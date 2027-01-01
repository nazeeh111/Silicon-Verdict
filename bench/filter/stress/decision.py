"""Decide, ask for one more placement, or prove that none can settle the choice.

A placement reports the maximum of affine path delays for a fixed design and
seed. Every missing placement can still be an arbitrary positive function.
"""

import sys
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import robust as r

need = r.need


@dataclass(frozen=True)
class Policy:
    lo: Q = Q(4, 5)
    hi: Q = Q(6, 5)
    local: Q = r.ONE
    excess: Q = Q(0)

    def __post_init__(self):
        need(
            all(
                type(v) in (int, Q) for v in (self.lo, self.hi, self.local, self.excess)
            ),
            "exact fractions required",
        )
        need(
            0 < self.lo <= self.hi and 0 <= self.local <= 1 and self.excess >= 0,
            "settings",
        )

    @property
    def band(self):
        return Q(self.lo), Q(self.hi)

    def fields(self):
        return {k: str(v) for k, v in vars(self).items()}


def blocks(jobs, policy):
    """A complete competitor can permanently rule out even a partial row."""
    seen = {m: r.envelope(row) for m, row in jobs.items()}
    complete = [m for m, row in jobs.items() if all(row.values())]
    out = {m: {} for m in jobs}
    for m, lines in seen.items():
        if not lines:
            continue
        for rival in complete:
            if m == rival:
                continue
            factor, x = r.extreme(lines, seen[rival], policy.band, policy.local)
            if factor > 1 + policy.excess:
                value, seed, line = max(
                    (
                        (r.value(line, x * (1 + policy.local)), s, line)
                        for s, v in jobs[m].items()
                        for line in v
                    ),
                    key=lambda a: a[0],
                )
                out[m][rival] = {
                    "job": seed,
                    "rival": rival,
                    "scale": str(x),
                    "factor": str(factor),
                    "line": list(line),
                    "time_ps": str(value),
                }
    return out


def anchors(jobs, blocked, budget=100000):
    """Minimum evidence of universal failure, including record sharing.

    Every row needs one witness job. Completing rival m as an anchor
    costs len(m)-1 more. Each row needs a different completed row that
    blocks it. The resulting weighted cover is solved by exact recursion.
    """
    names = list(jobs)
    masks = {
        m: sum(1 << i for i, n in enumerate(names) if m in blocked[n]) for m in names
    }
    need(all(blocked.values()), "a design is still possible")
    states = 0

    @cache
    def search(missing):
        nonlocal states
        if not missing:
            return 0, ()
        states += 1
        need(states <= budget, "cover state limit reached")
        target = min(
            (n for i, n in enumerate(names) if missing >> i & 1),
            key=lambda n: len(blocked[n]),
        )
        options = []
        for m in blocked[target]:
            cost, terms = search(missing & ~masks[m])
            options.append((cost + len(jobs[m]) - 1, (m, *terms)))
        return min(options, key=lambda v: v[0])

    cost, keep = search((1 << len(names)) - 1)
    return len(names) + cost, keep


def failure(jobs, blocked):
    count, keep = anchors(jobs, blocked)
    examples = {
        m: next(blocked[m][rival] for rival in keep if rival in blocked[m])
        for m in jobs
    }
    add = {
        m: list(row) if m in keep else [examples[m]["job"]] for m, row in jobs.items()
    }
    need(sum(map(len, add.values())) == count, "wrong cost")
    return {"jobs": count, "add": add, "blockers": examples}


DEFAULT = Policy()


def stage(jobs, policy=DEFAULT, *, proof=True):
    """Read only known cells. No ordering information comes from hidden values."""
    r.validate(jobs, policy.band, policy.local)
    observed = sum(bool(v) for row in jobs.values() for v in row.values())
    decision = r.choose(jobs, policy.band, policy.local)
    rejects = blocks(jobs, policy)
    active = [m for m in jobs if not rejects[m]]
    valid = decision["choice"] is not None and Q(decision["excess"]) <= policy.excess
    reply = {
        "policy": policy.fields(),
        "observed": observed,
        "eligible": active,
        "status": None,
        "choice": None,
        "next": None,
        "proof": None,
        "bounds": decision,
    }
    if valid:
        choice = decision["choice"]
        reply.update(status="certified", choice=choice)
        if proof:
            reply["proof"] = r.minimum(
                jobs, choice, policy.band, policy.local, policy.excess
            )
        return reply
    if not active:
        reply["status"] = "impossible"
        if proof:
            reply["proof"] = failure(jobs, rejects)
        return reply
    unseen = [m for m, row in jobs.items() if not any(row.values())]
    candidates = [
        row
        for row in decision["rows"]
        if row["design"] in active and row["state"] == "bounded"
    ]
    if unseen:
        ask = unseen[0]
        why = "first observation"
    elif candidates:
        pivot = min(candidates, key=lambda row: Q(row["versus"]))
        ask = pivot["rival"]
        why = "limiting rival of " + pivot["design"]
    else:
        ask = min(active, key=lambda m: r.score(r.envelope(jobs[m]), Q(1)))
        why = "smallest nominal maximum still eligible"
    need(not all(jobs[ask].values()), "no useful next report")
    reply.update(
        status="continue",
        next=[ask, next(s for s, v in jobs[ask].items() if not v)],
        reason=why,
    )
    return reply
