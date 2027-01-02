"""How long can a single observed event protect a fixed choice?

Every trial has the same weight. A label condition is a lower bound on the
number of hits. No other frequencies are assumed. A complete scenario fixes
a corner, a gap, an integration method and one energy boundary.
"""

import argparse
from fractions import Fraction as F
from itertools import product

from ..inputs import check
from ..results import BUDGET, dump, write_new
from . import scoring


def rows(
    records,
    gaps=(720, 180, 90),
    boundaries=("core", "system"),
    corners=("tt", "ff", "ss"),
):
    for scope, gap in product(boundaries, gaps):
        menu = scoring.costs(
            records, gap, ("majority", "sum", "product"), scope, corners
        )
        for scenario, prices in menu.items():
            for other in ("sum", "product"):
                delta = {k: p - prices[other][k] for k, p in prices["majority"].items()}
                yield f"{scope}/{gap}/{scenario}/{other}", delta


def hit(pattern, tag):
    return all(u == "*" or u == v for u, v in zip(pattern, tag, strict=True))


class Guard:
    """Input values are candidate minus competitor, in one exact unit."""

    def __init__(self, comparisons, budget):
        check(
            isinstance(budget, (int, F))
            and not isinstance(budget, bool)
            and budget >= 0,
            "Regret budget",
        )
        self.cap = F(budget)
        self.table = {}
        self.peaks = {}
        self.keys = None
        for name, values in comparisons:
            check(values and name not in self.table, "Empty or duplicate row")
            check(
                all(
                    isinstance(x, (int, F)) and not isinstance(x, bool)
                    for x in values.values()
                ),
                "Exact costs",
            )
            if self.keys is None:
                self.keys = sorted(values)
            check(sorted(values) == self.keys, "Different labels")
            self.table[name] = values
            self.peaks[name] = max((v, k) for k, v in values.items())
        check(self.keys, "Empty comparison")
        self.unconditional = max(v for v, k in self.peaks.values())
        self.binding = {s: (v, k) for s, (v, k) in self.peaks.items() if v > self.cap}

    def guard(self, pattern):
        keys = [k for k in self.keys if hit(pattern, k)]
        check(keys, "Empty hit set")
        if not self.binding:
            return {"status": "always"}
        bounds = []
        for name, (worst, _) in self.binding.items():
            within = max(self.table[name][k] for k in keys)
            if within > self.cap:
                return {"status": "impossible"}
            bounds.append((F(worst - self.cap, worst - within), name))
        rate, name = max(bounds)
        return {
            "status": "count",
            "rate": str(rate),
            "one_hit": int(1 / rate),
            "limiting": name,
        }

    def require_hits(self, pattern, N):
        check(type(N) is int and N > 0, "Positive cohort size")
        info = self.guard(pattern)
        if info["status"] == "always":
            return 0
        if info["status"] == "impossible":
            return None
        return -((-N * F(info["rate"])) // 1)

    def extremum(self, pattern, N, m=1):
        check(
            type(N) is int and type(m) is int and N >= 1 and 0 <= m <= N, "Hit counts"
        )
        subset = [k for k in self.keys if hit(pattern, k)]
        check(subset, "Empty hit set")
        ans = []
        for name, table in self.table.items():
            worst, rest = self.peaks[name]
            d, witness = max((table[k], k) for k in subset)
            ans.append((F(m * d + (N - m) * worst, N), name, witness, rest))
        worst, name, key, rest = max(ans)
        return {
            "delta_fJ": str(worst),
            "regret_fJ": str(max(F(0), worst)),
            "allowed": worst <= self.cap,
            "case": name,
            "hit": key,
            "others": rest,
            "trials": N,
            "hits_at_least": m,
        }


def certificate(guard):
    labels = ["".join(t) for t in product("*01", repeat=4)]
    data = {label: guard.guard(label) for label in labels}
    caps = {k: data[k].get("one_hit", 0) for k in guard.keys}
    simple = {}
    for n in range(1, 5):
        scores = {
            k: v.get("one_hit", 0) for k, v in data.items() if 4 - k.count("*") <= n
        }
        best = max(scores.values())
        simple[n] = {
            "limit": best,
            "masks": sorted(k for k, v in scores.items() if v == best),
        }
    return {"singletons": caps, "best_patterns": simple, "all_patterns": data}


def summarize(records):
    summary = {}
    for name, group in (
        ("core", ("core",)),
        ("system", ("system",)),
        ("both", ("core", "system")),
    ):
        g = Guard(rows(records, boundaries=group), BUDGET)
        pairs = {}
        for corner in scoring.reference.CORNERS:
            for gap in (720, 180, 90):
                line = Guard(rows(records, (gap,), group, (corner,)), BUDGET)
                pairs[f"{corner}/{gap}"] = str(line.unconditional)
        direction = g.guard("**01")
        n = direction["one_hit"]
        summary[name] = {
            "largest_differences": pairs,
            "patterns": certificate(g),
            "maximal": [s for s in g.keys if g.guard(s).get("one_hit", 0) >= n],
            "direction": direction,
            "safe": g.extremum("**01", n),
            "unsafe": g.extremum("**01", n + 1),
        }
    return {
        "schema": "sv-hit-certificate-1",
        "scope": "simulation_only",
        "measurements": 0,
        "per_trial_budget_fJ": str(BUDGET),
        "evidence": summary,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()
    doc = summarize(scoring.ingest(scoring.RUNS))
    path = scoring.HERE / "limits.json"
    if args.save:
        write_new(path, dump(doc))
    check(path.read_text() == dump(doc), "Different limits")
    for key, item in doc["evidence"].items():
        print(key, item["patterns"]["best_patterns"])
        print(key, item["safe"], item["unsafe"])
