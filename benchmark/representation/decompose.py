"""Post hoc decomposition of the initially confounded ranking changes.

For a matched decision the same representation category and side are used
for both programs. Relax that convention one factor at a time. Working
with integer periods keeps ties exact at a 25 ps uncertainty per score.
"""

import argparse
import json
from itertools import combinations, product

import independent as audit

M, V, LR = audit.M, audit.V, audit.LR
PAIRINGS = ("matched", "same_side", "same_mode", "independent")


def compare(table, program_a, program_b):
    rows = {}
    for key in PAIRINGS:
        candidates = []
        for (side, mode), (other, version) in product(table, repeat=2):
            if (key in ("matched", "same_side") and side != other) or (
                key in ("matched", "same_mode") and mode != version
            ):
                continue
            delta = table[other, version][program_b] - table[side, mode][program_a]
            candidates.append((delta, side, mode, other, version))
        low, high = min(candidates), max(candidates)
        rows[key] = {
            "min": list(low),
            "max": list(high),
            "robust": (
                program_a if low[0] > 50000 else program_b if high[0] < -50000 else None
            ),
            "reversal": low[0] < 0 < high[0],
            "tied": any(x[0] == 0 for x in candidates),
        }
    return rows


def study(tasks, panels, corner):
    different = set()
    winners = []
    moves = []
    combinations_count = 0
    certificates = {pairing: 0 for pairing in PAIRINGS}
    losses = []
    changes = []
    order_effect = []
    signed = []
    for t in tasks:
        table = {}
        for side, mode in product(LR, V):
            obs = panels[mode + "-" + side]
            values = {}
            for m in M:
                row = obs[t + "_" + m]
                audit.check(not row["issues"], "qualified decomposition required")
                values[m] = audit.period(row["routed"]["views"][corner])
            table[side, mode] = values
        for side in LR:
            before, after = table[side, "base"], table[side, "names"]
            if audit.pick(before) != audit.pick(after):
                winners.append([t, side, audit.pick(before), audit.pick(after)])
            for m in M:
                step = after[m] - before[m]
                signed.append(step)
                if step:
                    changes.append([t, side, m, step])
                for orig, alt in (("base", "order"), ("names", "both")):
                    name = t + "_" + m
                    a = panels[orig + "-" + side][name]["routed"]
                    b = panels[alt + "-" + side][name]["routed"]
                    if a != b:
                        order_effect.append([t, side, m, orig])
            for a, b in combinations(M, 2):
                if (before[a] - before[b]) * (after[a] - after[b]) < 0:
                    moves.append(
                        [t, side, a, b, before[a], before[b], after[a], after[b]]
                    )
        for a, b in combinations(M, 2):
            conditions = compare(table, a, b)
            combinations_count += 1
            if conditions["matched"]["reversal"]:
                different.add(t)
            for key in PAIRINGS:
                certificates[key] += int(conditions[key]["robust"] is not None)
            if (
                conditions["matched"]["robust"]
                and not conditions["independent"]["robust"]
            ):
                losses.append({"task": t, "first": a, "second": b, "gaps": conditions})
    return {
        "functions": len(tasks),
        "pairs": combinations_count,
        "pair_context_reversals": sorted(different),
        "within_side_moves": moves,
        "within_side_moved_tasks": len({x[0] for x in moves}),
        "changed_best": winners,
        "order_changed_routed": order_effect,
        "name_changes": len(changes),
        "abs_delta_sum_fs": sum(map(abs, signed)),
        "decreased": sum(x < 0 for x in signed),
        "increased": sum(x > 0 for x in signed),
        "max_abs_delta": max(changes, key=lambda z: abs(z[-1]), default=None),
        "robust_pair_counts": certificates,
        "lost_when_decoupled": losses,
    }


def derive():
    book = audit.data("programs")
    source = audit.data("map")["observations"]
    panels = audit.phase_tables(source)
    doc = {
        "predeclared": False,
        "physical": False,
        "approved": False,
        "diagnostic_only": True,
        "official": "withheld",
        "difference": "second minus first in fs",
        "radial_error_fs": 25000,
        "evidence_sha256": audit.filehash(audit.REPAIRED / "evidence.json"),
    }
    for group in ("sample", "stress"):
        doc[group] = {k: study(book[group], panels, k) for k in audit.C}
    return doc


def main(issue=False):
    doc = derive()
    path = audit.REPAIRED / "decomposition.json"
    buf = (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode()
    if issue:
        with path.open("xb") as out:
            out.write(buf)
    audit.check(path.read_bytes() == buf, "changed sensitivity calculation")
    for group in ("sample", "stress"):
        for corner, row in doc[group].items():
            print(
                group,
                corner,
                row["robust_pair_counts"],
                row["decreased"],
                row["increased"],
                row["max_abs_delta"],
                len(row["order_changed_routed"]),
            )
        print(doc[group]["tt"]["changed_best"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    main(cli.parse_args().issue)
