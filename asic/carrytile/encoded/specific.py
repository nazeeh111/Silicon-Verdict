"""Retrospective optimum for the published E targets, not for new physical layouts."""

import argparse
from fractions import Fraction
from itertools import combinations, product

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from . import bounds, mapping
from .design import MODES, TABLE_SHA
from .visibility import CORNERS, mass, targets

LIMIT = 1 - bounds.THRESHOLD
CUTOFF = 7


def events():
    table = targets()
    for t, c, k in product(CORNERS, (0, 1), range(33)):
        bits = tuple(bit for m in MODES for bit in table[m, t, c, k])
        yield t, c, k, bits, mass(k) / 2


def costs(rows, mask):
    """Set of required (lane, bit) controls, physical lanes in project order."""
    fail = dict.fromkeys(CORNERS, Fraction(0))
    for t, _, _, bits, weight in rows:
        exposed = {b for i, b in enumerate(bits) if (i, b) not in mask}
        fail[t] += weight * (1 - Fraction(1, 2 ** len(exposed)))
    return fail


def words(chosen):
    return [f"{sum(1 << b for n, b in chosen if i == n):08x}" for i in range(4)]


def adversarial(chosen):
    """Worst fixed targets computed via reachable sets of simultaneous demands."""
    miss = Fraction(0)
    for k in range(33):
        # There are four lanes, so only demand cardinalities up to four matter.
        # Maximum matching by augmenting paths on the unprotected positions.
        match = {}

        last = min(k, 31)

        def augment(i, visited, stop=last, matches=match):
            for bit in range(stop + 1):
                if (i, bit) in chosen or bit in visited:
                    continue
                visited.add(bit)
                if bit not in matches or augment(matches[bit], visited):
                    matches[bit] = i
                    return True
            return False

        for lane in range(4):
            augment(lane, set())
        miss += mass(k) * (1 - Fraction(1, 2 ** len(match)))
    return 1 - miss


def solve():
    cases = list(events())
    prefix = [row for row in cases if row[2] <= CUTOFF]
    needed = set()
    seen = set()
    for _, _, _, bits, weight in prefix:
        seen.update(enumerate(bits))
        if weight / 2 > LIMIT:
            needed.update(enumerate(bits))
    extra = sorted(seen - needed)
    census = []
    possible = []
    for n in range(len(extra) + 1):
        best = Fraction(1)
        count = 0
        valid = 0
        for subset in combinations(extra, n):
            count += 1
            candidate = needed.union(subset)
            worst = max(costs(prefix, candidate).values())
            best = min(best, worst)
            if worst <= LIMIT:
                valid += 1
                if not possible or len(candidate) <= len(possible[0]):
                    possible.append(candidate)
        census.append(
            {
                "cost": len(needed) + n,
                "tested": count,
                "prefix_feasible": valid,
                "lowest_prefix_failure": str(best),
            }
        )
    require(possible, "no surviving prefix")
    # At the cheapest surviving cost all controls must be used in the prefix.
    # Recheck every such allocation with all later classes and all corners.
    full = []
    for chosen in possible:
        fail = costs(cases, chosen)
        if max(fail.values()) <= LIMIT:
            full.append(
                {
                    "masks": words(chosen),
                    "all_fixed_lower_bound": str(adversarial(chosen)),
                    "conditional_coverage": {k: str(1 - v) for k, v in fail.items()},
                }
            )
    require(
        full
        and len(possible[0]) == min(r["cost"] for r in census if r["prefix_feasible"]),
        "prefix certificate did not close",
    )
    return {
        "schema": "sv-mask-optimization-1",
        "evidence": "published_E_targets_only",
        "decision": "HOLD",
        "approved": False,
        "physical": False,
        "timing_targets": TABLE_SHA,
        "threshold": str(bounds.THRESHOLD),
        "k_through": CUTOFF,
        "necessary_positions": len(needed),
        "necessary_masks": words(needed),
        "additional_options": len(extra),
        "prefix": census,
        "minimum": len(possible[0]),
        "optimal": full,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    result = solve()
    data = formatted(result)
    if args.record:
        write(mapping.RECORDS, {"specific.json": data})
    require(
        (mapping.RECORDS / "specific.json").read_bytes() == data, "allocation changed"
    )
    print(
        "Verified",
        result["minimum"],
        "positions,",
        len(result["optimal"]),
        "solutions",
        digest(data),
    )
    for record in result["optimal"]:
        print(record)
