"""Remove both gain-sharing assumptions. Audit all calibration assignments.

A different bounded current gain and frequency gain is now allowed for each
device and setting. Within one reading all its uses still share the same gain.
The test describes five external oscillators, with no new measurements.
"""

import argparse
import hashlib
import json
from fractions import Fraction as F
from itertools import combinations, product

from . import gain as g

DEST = g.DIR / "local-errors.json"
ORDER = (24, 12, 22)
LIMIT = F(1, 500)
UP = g.multiplier(LIMIT)


def state_doc(mask):
    q, target = g.data()
    # Bit one selects the higher ID 09. The same assignment is used by
    # both policies at an anchor, even across many different target labels.
    chosen = {i: int(z < 1) for i, z in q[g.PAIR].items()}
    chosen.update(zip(ORDER, mask, strict=True))
    active = [
        (chosen[b] - chosen[a], r)
        for a, b, r, _ in target.values()
        if chosen[b] != chosen[a]
    ]

    def at(direction):
        # All active contributions use distinct target labels. Extremes can
        # be attained together by applying opposite channel gains per label.
        total = sum((s * g.g(r * UP ** (s * direction)) for s, r in active), F(0))
        return g.bound(total / 2040)

    return {
        "choose09": list(mask),
        "decision_07": sum(s == 1 for s, r in active),
        "decision_09": sum(s == -1 for s, r in active),
        "lower": at(-1),
        "nominal": at(0),
        "upper": at(1),
    }


def locks(table, strict):
    # If the selected comparisons are kept on their original side, the
    # other comparisons and all target ratios are free in the 0.2% range.
    baseline = (1, 0, 0)
    for size in range(4):
        winners = []
        for subset in combinations(range(3), size):
            remaining = [
                obj
                for obj in table
                if all(obj["choose09"][n] == baseline[n] for n in subset)
            ]
            if all(
                (obj["lower"][0] > 0 if strict else obj["lower"][0] >= 0)
                for obj in remaining
            ):
                winners.append(sorted(ORDER[i] for i in subset))
        if winners:
            return winners
    raise ValueError("no safe locks")


def certificate():
    prior = (g.DIR / "reissue.json").read_bytes()
    g.check(
        prior
        == (json.dumps(g.certificate(), sort_keys=True, indent=2) + "\n").encode(),
        "precondition",
    )
    q, _ = g.data()
    g.check(
        {
            (pair, k)
            for pair, terms in q.items()
            for k, w in terms.items()
            if 1 / UP <= w <= UP
        }
        == {(g.PAIR, k) for k in ORDER},
        "more than three relevant contrasts",
    )
    g.check([int(q[g.PAIR][k] < 1) for k in ORDER] == [1, 0, 0], "wrong nominal word")
    table = [state_doc(m) for m in product((0, 1), repeat=3)]
    weak = locks(table, False)
    strict = locks(table, True)
    g.check(weak == [[22]] and strict == [[22, 24]], "minimum guard")
    g.check(table[5]["nominal"][1] < 0 and table[0]["upper"] == [0, 0], "necessity")
    return {
        "gain_certificate_sha256": hashlib.sha256(prior).hexdigest(),
        "scope": "post hoc, external readings, errors may differ by setting",
        "approves_fabrication": False,
        "project_devices": 0,
        "scale": 10**12,
        "radius": 2000000000,
        "anchor_order": list(ORDER),
        "assignments": table,
        "all_minimum_weak": weak,
        "all_minimum_strict": strict,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    result = certificate()
    raw = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    if parser.parse_args().save:
        with DEST.open("xb") as f:
            f.write(raw)
    g.check(DEST.read_bytes() == raw, "changed setting-specific sensitivity")
    for row in result["assignments"]:
        print(
            "".join(map(str, row["choose09"])),
            row["decision_07"],
            row["decision_09"],
            *(row[k][0] / 1e6 for k in ("lower", "nominal", "upper")),
        )
    print(
        "Minimum sets keeping Fit weakly or strictly ahead",
        result["all_minimum_weak"],
        result["all_minimum_strict"],
    )
