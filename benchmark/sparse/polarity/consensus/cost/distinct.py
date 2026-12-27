"""A post-hoc audit counting a pair of mapped graphs once per task."""

import argparse

from ....program import canonical, need
from . import check, cuts, ledger

OUT = ledger.HERE / "distinct.json"


def select(sequence, budget):
    result = []
    used = set()
    for _, pair in sequence:
        if pair in result or len(used.union(pair)) > budget:
            continue
        result.append(pair)
        used.update(pair)
    return result


def audit():
    y, ranked = ledger.read()
    table, alternate = check.tables(ledger.metadata())
    need(table == y, "different periods")
    costs = ledger.metrics(y, ranked)["budget"]
    results = {}
    for b in range(2, 7):
        result = {}
        for method in ledger.ORDERS:
            gaps = []
            repeats = []
            total = 0
            for k, v in sorted(y.items()):
                edges = select(ranked[k][method], b)
                used = {i for pair in edges for i in pair}
                total += len(used)
                gaps.extend(max(0, v[i] - v[j]) for i, j in edges)
                # Enumerating the feasible decision vectors in priority order
                # is an independent check of the greedy cap, including repeats.
                menu = alternate[k][method]
                first = [menu[j][1] for j in (1, 2, 3)]
                for mask in range(7, 0, -1):
                    keep = [
                        pair
                        for i, pair in zip((4, 2, 1), first, strict=True)
                        if i & mask
                    ]
                    if len(set().union(*keep)) <= b:
                        break
                need(
                    set(keep) == set(edges) and len(set(keep)) == len(edges),
                    "budget tie",
                )
                repeats.append(cuts.gap(v, keep, []))
            request = costs[str(b)][method]
            need(
                2 * total == request["layouts"] and sum(repeats) == request["total"],
                "raw budget changed",
            )
            result[method] = {
                "layouts": total * 2,
                "pairs": len(gaps),
                "hits": len(gaps) - gaps.count(0),
                "total_fs": sum(gaps),
                "repeated_fs": request["total"] - sum(gaps),
            }
        results[str(b)] = result
    return {
        "status": "exploratory",
        "physical": False,
        "approved": False,
        "unit": "fs",
        "by_budget": results,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    opts = cli.parse_args()
    raw = canonical(audit())
    if opts.record:
        with OUT.open("xb") as f:
            f.write(raw)
    need(raw == OUT.read_bytes(), "distinct accounting")
    print(raw.decode().strip())
