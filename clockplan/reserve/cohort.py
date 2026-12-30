"""Find the exact calibration cost of a named replication cohort.

The reduction never enumerates the full clock grid. Start with necessary
observations before and after each extreme band. When the chosen menu loses
a group, the erasing band gives another necessary condition. A feasible
optimum for the relaxed constraints also solves the original problem.
"""

import argparse
import csv
from bisect import bisect_right
from pathlib import Path

if __package__:
    from . import reserve as r
else:
    import reserve as r


def at_most(menu, t):
    if menu.values:
        j = bisect_right(menu.values, t)
        return menu.values[j - 1] if j else None
    if t < menu.first:
        return None
    last = min(t, menu.last)
    return last - (last - menu.first) % menu.step


def intervals(data, names):
    out = {}
    for name in names:
        for group, edge in zip(data.clocks[name], data.jobs[name][0], strict=True):
            out.setdefault(edge, (name, group))
    return out


def relaxed(menu, keep, rules):
    """Greedy interval multicover with preselected points, from left to right."""
    points = set(keep)
    for a, b, count in sorted(rules, key=lambda x: (x[1], -x[0], -x[2])):
        missing = count - sum(a <= x <= b for x in points)
        t = b
        for _ in range(missing):
            x = at_most(menu, t)
            while x in points:
                x = at_most(menu, x - 1)
            r.check(x is not None and x >= a, "infeasible branch")
            points.add(x)
            t = x - 1
    return tuple(sorted(points))


def optimize(menu, keep, windows, needed, span, charge):
    # Every window requires two distinct settings. Also require a hit
    # surviving the leftmost and the rightmost possible deletion.
    rules = {(a, b, 2) for a, b in needed}
    for a, b in needed:
        rules.update(((a, b - span - 1, 1), (a + span + 1, b, 1)))
    best = tuple(sorted(set(keep).union(*(set(pair) for pair in needed))))

    def visit(demands):
        nonlocal best
        charge()
        points = relaxed(menu, keep, demands)
        if len(points) >= len(best):
            return None
        for a, b in needed:
            seq = [t for t in points if a <= t <= b]
            if seq[-1] - seq[0] <= span:
                # A protected schedule has to collect an observation
                # on at least one side of the erasing band.
                start = (seq[-1] - span + seq[0]) // 2
                r.check(a < start and start + span < b, "empty split")
                left = visit(demands | {(a, start - 1, 1)})
                if len(best) == len(points):
                    return None
                right = visit(demands | {(start + span + 1, b, 1)})
                if len(best) == len(points):
                    return None
                return [*windows[a, b], str(start), left, right]
        best = points
        return None

    proof = visit(rules)
    return best, proof


def nominate(data, names, span, release=False, limit=200000):
    """Never remove an impossible case. Return its exact bottleneck instead."""
    r.integer(span)
    r.integer(limit)
    r.check(
        names and all(name in data.jobs for name in names),
        "empty, blocked or unknown selection",
    )
    r.check(len(names) == len(set(names)), "duplicate case")
    names = sorted(names)
    keep = () if release else data.keep
    windows = intervals(data, names)
    fixed = {
        "schema": "sv-cohort-1",
        "evidence": "conditional_setup_model",
        **r.HOLD,
        "source": data.source,
        "cases": names,
        "band_fs": str(span),
        "release": release,
    }
    impossible = [
        {"case": name, "clock": group, "lo_fs": str(a), "hi_fs": str(b)}
        for name in names
        for group, (a, b) in zip(data.clocks[name], data.jobs[name][0], strict=True)
        if b - a <= span
    ]
    if impossible:
        return {**fixed, "possible": False, "blocked_windows": impossible}
    work = 0

    def charge():
        nonlocal work
        work += 1
        r.check(
            not limit or work <= limit,
            "search limit reached, no minimum issued. Increase --limit",
        )

    # Drop supersets. Two separated hits in a smaller window also serve
    # every containing window. Equal windows share one representative.
    needed = []
    for a, b in sorted(windows, key=lambda pair: (pair[1], -pair[0])):
        if not needed or a > needed[-1][0]:
            needed.append((a, b))
    points, proof = optimize(data.menu, keep, windows, needed, span, charge)

    # Supply two contrasting requests for every required group. One
    # observation cannot survive a loss centered on that observation.
    checklist = {}
    for name in names:
        row = {}
        for group, (a, b) in zip(data.clocks[name], data.jobs[name][0], strict=True):
            seq = [x for x in points if a <= x <= b]
            r.check(seq and seq[-1] - seq[0] > span, "unprotected group")
            row[group] = [str(seq[0]), str(seq[-1])]
        checklist[name] = row

    return {
        **fixed,
        "possible": True,
        "minimum": len(points),
        "requests_fs": list(map(str, points)),
        "observations_fs": checklist,
        "proof": proof,
    }


def tolerance(data, names, budget, release=False, limit=200000):
    """Largest integer-fs rejection width at a fixed, named roster and budget."""
    r.integer(budget)
    base = nominate(data, names, 0, release, limit)
    low = -1
    feasible = None
    if base["possible"] and base["minimum"] <= budget:
        low = 0
        feasible = base
        high = min(b - a for a, b in intervals(data, names))
        while high - low > 1:
            mid = (high + low) // 2
            candidate = nominate(data, names, mid, release, limit)
            if candidate["possible"] and candidate["minimum"] <= budget:
                low = mid
                feasible = candidate
            else:
                high = mid
    return {
        "schema": "sv-cohort-tolerance-1",
        "evidence": "conditional_setup_model",
        **r.HOLD,
        "budget": budget,
        "last_fs": None if low < 0 else str(low),
        "feasible": feasible,
        "first_failure": base
        if low < 0
        else nominate(data, names, low + 1, release, limit),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path, help="verified clockplan folder")
    p.add_argument(
        "--out", type=Path, required=True, help="new proof JSON outside the plan folder"
    )
    p.add_argument(
        "--release", action="store_true", help="release previously retained clocks"
    )
    goal = p.add_mutually_exclusive_group(required=True)
    goal.add_argument("--band-ps", help="width of one closed rejection band in ps")
    goal.add_argument(
        "--budget",
        type=int,
        help="find the widest loss band at this total setting budget",
    )
    p.add_argument(
        "--limit",
        type=int,
        default=200000,
        help="maximum search states per width, or 0 for unrestricted",
    )
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument(
        "--original",
        action="store_true",
        help="protect every case covered before any loss",
    )
    g.add_argument(
        "--eligible",
        action="store_true",
        help="protect every case the upstream planner did not block",
    )
    g.add_argument(
        "--case",
        action="append",
        help="required case ID. Repeat to include multiple inputs",
    )
    g.add_argument(
        "--case-list", type=Path, help="file with one required case ID per line"
    )
    args = p.parse_args()
    try:
        r.check(
            args.plan.resolve() not in args.out.resolve().parents,
            "save outside the original report",
        )
        r.check(
            not args.case_list or args.case_list.resolve() != args.out.resolve(),
            "do not overwrite the case list",
        )
        r.check(
            not args.out.exists() and not args.out.is_symlink(),
            "choose a fresh proof path",
        )
        files = r.read_folder(args.plan)
        data = r.panel(files)
        span = r.fs(args.band_ps) if args.band_ps is not None else None
        if args.original:
            names = sorted(r.survives(data.jobs, data.original))
        elif args.eligible:
            names = sorted(data.jobs)
        else:
            names = (
                args.case_list.read_text(encoding="utf-8-sig").splitlines()
                if args.case_list
                else args.case
            )
        if __package__:
            from . import certificate
        else:
            import certificate
        request = (
            ("original" if args.original else "eligible")
            if not (args.case or args.case_list)
            else names
        )
        if args.budget is None:
            result = nominate(data, names, span, args.release, args.limit)
            checked = certificate.verify(files, result, request, span, args.release)
            r.check(checked == result.get("minimum"), "certificate mismatch")
        else:
            result = tolerance(data, names, args.budget, args.release, args.limit)
            span = certificate.verify_tolerance(
                files, result, request, args.budget, args.release
            )
            checked = result["feasible"]["minimum"] if span is not None else None
        blob = r.packed(result)
        with args.out.open("xb") as destination:
            destination.write(blob)
        r.check(blob == args.out.read_bytes(), "file readback failed")
        print("Named replication · conditional timing model · no measurements · HOLD")
        print("Certificate SHA-256", r.sha(blob))
        if args.budget is not None:
            if span is None:
                print(
                    "Even loss of one setting cannot be guaranteed within the budget."
                )
                failed = result["first_failure"]
                if failed["possible"]:
                    print(
                        "Protecting this roster needs at least",
                        failed["minimum"],
                        "settings.",
                    )
                else:
                    print(
                        "No budget can protect all cases. See blocked_windows in the certificate."
                    )
                return
            print(
                f"Last supported width {r.ps(span)} ps. One more femtosecond exceeds the budget or is impossible."
            )
            result = result["feasible"]
        print(
            f"{len(names)} required case{'s' if len(names) != 1 else ''}, one closed {r.ps(span)} ps rejection band"
        )
        if checked is not None:
            print(
                f"Minimum {checked} settings including {0 if args.release else len(data.keep)} retained"
            )
            print(
                "Periods in ps", ", ".join(r.ps(int(x)) for x in result["requests_fs"])
            )
            print(
                "Case and clock assignments",
                2 * sum(len(w) for w in result["observations_fs"].values()),
            )
        else:
            blocked = result["blocked_windows"]
            print(
                f"Impossible at any budget. {len(blocked)} required windows can be erased entirely."
            )
            for row in blocked[:5]:
                print(
                    row["case"],
                    row["clock"],
                    "spans",
                    r.ps(int(row["hi_fs"]) - int(row["lo_fs"])),
                    "ps",
                )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
        csv.Error,
    ) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
