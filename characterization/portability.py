"""Recompute the finite host and layout contrasts, with separate denominators."""

from itertools import combinations, product
from math import isfinite
import argparse
import json
from statistics import mean

from compare import checked_table, rows
from library import HERE
from report import COLUMNS, METHODS, MODES, SCENARIOS, TASKS
from guard import require_checks, strict
from chip import mapping

EVIDENCE = HERE / "results"


def compare_pairs(pairs):
    """A tie in either column is a separate category."""
    total = tied = flips = over_one = 0
    for (a, b), (c, d) in pairs:
        if any(not (isfinite(x) and x > 0) for x in (a, b, c, d)):
            raise ValueError("invalid period")
        total += 1
        if a == b or c == d:
            tied += 1
        elif (a - b) * (c - d) < 0:
            flips += 1
            if min(abs(a - b) / min(a, b), abs(c - d) / min(c, d)) > 0.01:
                over_one += 1
    return dict(
        total=total, tied=tied, reversed=flips, reversed_over_one_percent=over_one
    )


def linux_reference(folder):
    records = rows(folder / "corners-linux-x64.csv")
    index = {}
    for r in records:
        if list(r) != COLUMNS:
            raise ValueError("unexpected comparator columns")
        k = tuple(r[col] for col in COLUMNS[:4])
        if k in index:
            raise ValueError("duplicate comparison")
        for col in COLUMNS[4:]:
            x = float(r[col])
            if not isfinite(x) or (x < 0 and col != "hold_margin_ps"):
                raise ValueError("invalid comparison")
            r[col] = x
        index[k] = r
    if set(index) != set(product(TASKS, METHODS, MODES, SCENARIOS)):
        raise ValueError("incomplete comparator")
    return index


def hosts(folder):
    original = checked_table(folder)
    rebuilt = linux_reference(folder)
    changed = {
        mode: sum(original[k] != rebuilt[k] for k in original if k[2] == mode)
        for mode in MODES
    }
    if changed["standard"]:
        raise ValueError("default mapping diverged")
    out = {"changed_rows": changed, "cases": {}}
    for scenario in SCENARIOS:
        summary = {}
        for scope, modes in [
            ("standard", ("standard",)),
            ("fast", ("fast",)),
            ("both", MODES),
        ]:
            pairs = []
            unclipped = []
            losses = []
            for task in TASKS:
                keys = [(task, m, mode, scenario) for m in METHODS for mode in modes]
                best = min(original[k]["required_ps"] for k in keys)
                chosen = [k for k in keys if original[k]["required_ps"] == best]
                winner = min(rebuilt[k]["required_ps"] for k in keys)
                regrets = [rebuilt[k]["required_ps"] / winner - 1 for k in chosen]
                losses.append((min(regrets), max(regrets)))
                for left, right in combinations(keys, 2):
                    cells = [[t[k] for k in (left, right)] for t in (original, rebuilt)]
                    item = [
                        [r["required_ps"] for r in condition] for condition in cells
                    ]
                    pairs.append(item)
                    if all(r["clipped"] == 0 for condition in cells for r in condition):
                        unclipped.append(item)
            summary[scope] = dict(
                all=compare_pairs(pairs),
                no_clipping=compare_pairs(unclipped),
                changed_winner_tasks=sum(lo > 0 for lo, hi in losses),
                mean_regret_range=[
                    round(mean(x[i] for x in losses), 8) for i in [0, 1]
                ],
                max_regret=round(max(hi for lo, hi in losses), 8),
            )
        out["cases"][scenario] = summary
    return out


def layouts(folder):
    data = {}
    corners = ("tt", "ff", "ss")
    labels = ("paired", "swapped")
    lanes = mapping(strict((HERE.parent / "data/selection.json").read_text()))
    for label in labels:
        rc = strict((folder / f"{label}-rc.json").read_text())
        checks = strict((folder / f"{label}.json").read_text())
        require_checks(checks, rc["inputs"])
        if rc["nets"] != 2636 or rc["loops"] != 0:
            raise ValueError("changed RC graph")
        for r in rows(folder / f"{label}-lanes.csv"):
            n, corner = int(r["lane"]), r["corner"]
            key = label, corner, n
            if (
                key in data
                or n not in range(1, 15)
                or corner not in corners
                or (
                    r["layout"] != label
                    or r["name"] != lanes[n]
                    or int(r["clock_buffer_clips"]) != rc[corner + "_clock_clips"]
                )
            ):
                raise ValueError("corrupt routed row")
            for k in ("required_ps", "hold_margin_ps"):
                r[k] = float(r[k])
                if not isfinite(r[k]) or (k == "required_ps" and r[k] <= 0):
                    raise ValueError("invalid routed estimate")
            data[key] = r
    if set(data) != set(product(labels, corners, range(1, 15))):
        raise ValueError("incomplete routed study")
    summary = {}
    for c in corners:
        get = lambda label, n: data[label, c, n]["required_ps"]
        # Separate source copies into the two three-lane blocks of each function.
        blocks = [(2, 3, 4), (7, 6, 5), (8, 9, 10), (13, 12, 11)]
        pairs = []
        moves = {}
        flipped = []
        for block in blocks:
            for a, b in combinations(block, 2):
                item = [[get(label, n) for n in (a, b)] for label in labels]
                pairs.append(item)
                if compare_pairs([item])["reversed"]:
                    flipped.append([a, b])
            for a in block:
                moves[str(a)] = round(get("swapped", a) - get("paired", a), 3)
        clean = all(
            int(data[label, c, n][key]) == 0
            for label, n, key in product(
                labels, range(1, 15), ("clock_buffer_clips", "path_clips", "hold_clips")
            )
        )
        summary[c] = dict(
            comparisons=compare_pairs(pairs),
            flipped_lane_pairs=flipped,
            selected_paths_and_clock_in_table=clean,
            delta_ps=moves,
            max_abs_move_ps=max(abs(v) for v in moves.values()),
            min_lane_hold_ps=min(
                data[l, c, n]["hold_margin_ps"]
                for l, n in product(labels, range(1, 15))
            ),
            clock_skew_ps={
                l: strict((folder / f"{l}-rc.json").read_text())[c + "_clock_skew_ps"]
                for l in labels
            },
        )
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    out = dict(
        evidence="post_hoc_computational_sensitivity",
        hardware=False,
        mapping=hosts(EVIDENCE),
        placement=layouts(EVIDENCE),
    )
    path = EVIDENCE / "portability.json"
    if args.write:
        path.write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")
    elif strict(path.read_text()) != out:
        raise ValueError("computed sensitivity differs")
    print(out["mapping"]["changed_rows"])
    print(out["mapping"]["cases"]["tt_0"])
    for c, r in out["placement"].items():
        print(c, r["comparisons"], r["flipped_lane_pairs"], r["max_abs_move_ps"])


if __name__ == "__main__":
    main()
