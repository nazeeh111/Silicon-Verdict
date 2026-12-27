"""How sensitive is the change in winner under a cap on distinct maps?"""

import argparse

from ....program import canonical, need
from . import check, cuts, distinct, envelope, ledger

OUT = ledger.HERE / "impact.json"


def compare(budget, y, ranked, totals):
    """One score per distinct oriented map pair. Neither side is backfilled."""
    score = totals["scenarios"]["total_fs"] - totals["margin"]["total_fs"]
    pos = []
    neg = []
    probes = 0
    for k, v in sorted(y.items()):
        a, b = (set(distinct.select(ranked[k][s], budget)) for s in check.COMPARE)
        p, n = sorted(a - b), sorted(b - a)
        data = check.narrow(v, (p, n))
        for plus, minus, curves in ((p, n, pos), (n, p, neg)):
            line = envelope.curve(plus, minus, data)
            probes += cuts.prove(data, plus, minus, line, 1)
            curves.append(line)
    lo, hi = envelope.combine(neg), envelope.combine(pos)
    need(-lo[0][1] == hi[0][1] == score, "distinct zero-radius contrast")
    root = envelope.tie(lo if score > 0 else hi)
    return {
        "nominal_fs": score,
        "checks": probes,
        "tie_fs": str(root) if root is not None else None,
        "lower": envelope.encode([(x, -v) for x, v in lo]),
        "upper": envelope.encode(hi),
    }


def run(record=False):
    y, ranked = ledger.read()
    totals = distinct.audit()
    need(canonical(totals) == distinct.OUT.read_bytes(), "changed accounting")
    result = {
        **ledger.metadata(),
        "distinct": {
            k: compare(int(k), y, ranked, v) for k, v in totals["by_budget"].items()
        },
    }
    raw = canonical(result)
    if record:
        with OUT.open("xb") as out:
            out.write(raw)
    need(raw == OUT.read_bytes(), "changed map sensitivity")
    for k, u in result["distinct"].items():
        print(k, u["nominal_fs"], u["tie_fs"], u["checks"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    run(**vars(cli.parse_args()))
