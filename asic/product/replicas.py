"""Price each physical lane comparison on a reported path, with opposite copies kept separate."""

import argparse
import csv
import io
import json
from collections import Counter

from benchmark.product.sources import need, sha

from . import cost, coverage


def generate(key, table, reference):
    standard = key in cost.ASSIGNED
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        [
            "assignment",
            "corner",
            "pair",
            "copy",
            "lane_a",
            "lane_b",
            "method",
            "estimate_a_fs",
            "estimate_b_fs",
            "sta_a_fs",
            "sta_b_fs",
            "predicted_sign",
            "sta_sign",
            "outcome",
            "excess_fs",
            "excess_pct",
        ]
    )
    counts = {m: Counter() for m in cost.fit.METHODS}
    totals = Counter()
    for c in ("tt", "ff", "ss"):
        d = table[c]
        size = 8 if standard else 16
        banks = d["banks"]
        for j, row in banks.items():
            bits = [d["endpoint_fs"][str(size * int(j) + k)] for k in range(size)]
            need(
                all(row[m] == max(bit[m] for bit in bits) for m in cost.POLICIES),
                "wrong endpoint extremum",
            )
        need(len(d["cases"]) == 3, "missing comparison")
        for arm, pair in sorted(d["cases"].items()):
            a, b, x, y = pair["banks"]
            need(len({a, b, x, y}) == 4 and a < b and x < y, "pair orientation")
            for n, (first, second) in enumerate([(a, x), (b, y)], 1):
                l, r = banks[str(first)], banks[str(second)]
                if standard:
                    prev = reference[c, arm, n]
                    need(
                        (first, second, l["sta"], r["sta"])
                        == tuple(
                            int(prev[k])
                            for k in (
                                "first_lane",
                                "second_lane",
                                "first_fs",
                                "second_fs",
                            )
                        ),
                        "different comparison",
                    )
                for m in cost.fit.METHODS:
                    p = (l[m] > r[m]) - (l[m] < r[m])
                    q = (l["sta"] > r["sta"]) - (l["sta"] < r["sta"])
                    result = cost.classify(p, q)
                    counts[m][result] += 1
                    extra = ratio = None
                    if p:
                        extra = (l if p < 0 else r)["sta"] - min(l["sta"], r["sta"])
                        ratio = 100 * extra / min(l["sta"], r["sta"])
                        totals[m] += extra
                    writer.writerow(
                        [
                            key,
                            c,
                            arm,
                            n,
                            first,
                            second,
                            m,
                            l[m],
                            r[m],
                            l["sta"],
                            r["sta"],
                            p,
                            q,
                            result,
                            extra,
                            ratio,
                        ]
                    )
    for m, items in counts.items():
        need(sum(items.values()) == 18, "comparison count")
        print(key, m, dict(items), totals[m], "fs across strict choices")
    return out.getvalue().encode()


def inspect(key, record=False):
    t = coverage.OUTPUT / ("transfer-" + key + ".json")
    d = json.loads(t.read_bytes())
    need(
        d["group"] == key
        and d["conditional_on_reported_path"] is True
        and d["forecast"] == cost.COEFFICIENTS
        and d["approved"] is d["physical"] is False,
        "timing class",
    )
    rebuilt = cost.report(key)
    need(d == rebuilt, "timing data")
    ref = {}
    if key in cost.ASSIGNED:
        from asic.deployment import recount

        recount.check()
        rows = recount.read(recount.ROOT / "changes.csv")
        ref = {
            (v["corner"], v["arm"], int(v["copy"])): v
            for v in rows
            if v["assignment"] == key and v["copy"] != "worst"
        }
        need(len(ref) == 18, "pair coverage")
    body = generate(key, d["results"][key], ref)
    coverage.save(coverage.OUTPUT / ("copies-" + key + ".csv"), body, record)
    print(key, sha(body))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("assignment", choices=(*cost.ASSIGNED, *cost.PRODUCT))
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    inspect(a.assignment, a.record)
