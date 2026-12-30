"""Check a named-replication certificate. Standard library only, no project imports."""

import argparse
import csv
import hashlib
import io
import json
import re
from bisect import bisect_left
from pathlib import Path


def need(claim, why):
    if not claim:
        raise ValueError(why)


def unique(items):
    obj = {}
    for k, v in items:
        need(k not in obj, "duplicate key")
        obj[k] = v
    return obj


def num(x):
    need(
        isinstance(x, str) and re.fullmatch(r"0|[1-9][0-9]*", x), "integer fs expected"
    )
    return int(x)


def period(x):
    need(
        isinstance(x, str) and re.fullmatch(r"[0-9]+(\.[0-9]{1,3})?", x), "ps expected"
    )
    a, _, b = x.partition(".")
    return int(a) * 1000 + int((b + "000")[:3])


def digest(content):
    return hashlib.sha256(content).hexdigest()


def hold(record):
    need(
        record["evidence"] == "conditional_setup_model"
        and record["decision"] == "HOLD"
        and record["approved"] is False
        and record["physical"] is False
        and type(record["measurements"]) is int
        and record["measurements"] == 0,
        "wrong evidence",
    )


def menu_of(grid):
    lo, hi, step = (grid[k] for k in ("first", "last", "step"))
    values = grid["menu"]
    need(
        isinstance(values, list)
        and all(type(t) is int and t > 0 for t in (lo, hi, step, *values))
        and hi >= lo,
        "invalid menu",
    )
    if values:
        need(
            values == sorted(set(values))
            and (values[0], values[-1], 1) == (lo, hi, step),
            "ambiguous menu",
        )

    def ceil(x):
        if values:
            i = bisect_left(values, x)
            return values[i] if i < len(values) else hi + 1
        return lo + max(0, (x - lo + step - 1) // step) * step

    def legal(x):
        return lo <= x <= hi and x == ceil(x)

    return ceil, legal


def audit_bound(wanted, span, ceiling, keep, minimum, proof):
    """Verify the lower-bound proof, with mirrored greedy choices at each leaf."""
    initial = set()
    for a, b in wanted.values():
        initial.update(((a, b, 2), (a, b - span - 1, 1), (a + span + 1, b, 1)))

    def check(node, requirements):
        if node is not None:
            need(isinstance(node, list) and len(node) == 5, "invalid proof branch")
            tag, group, edge, left, right = node
            a, b = wanted[tag, group]
            x = num(edge)
            need(a < x and x + span < b, "invalid split point")
            check(left, requirements | {(a, x - 1, 1)})
            check(right, requirements | {(x + span + 1, b, 1)})
            return
        # Latest starts first. Choose the leftmost legal points to
        # maximize their availability to subsequent (earlier) rows.
        marked = set(keep)
        for a, b, demand in sorted(requirements, key=lambda t: (-t[0], t[1], t[2])):
            if len(marked) >= minimum:
                return
            have = sum(1 for t in marked if a <= t <= b)
            while have < demand:
                x = ceiling(a)
                while x in marked:
                    x = ceiling(x + 1)
                need(x <= b, "invalid relaxation")
                marked.add(x)
                have += 1
        need(len(marked) >= minimum, "unproved minimum")

    check(proof, initial)


def verify(files, cert, names, span, release=False):
    """The requested cases, loss width and locked-clock policy come from the caller."""
    doc = json.loads(files["plan.json"], object_pairs_hook=unique)
    hold(doc)
    hold(cert)
    need(
        doc["schema"] == "silicon-verdict-clock-plan-v1"
        and cert["schema"] == "sv-cohort-1",
        "wrong schema",
    )
    need(
        doc["files"]
        == {k: digest(files[k]) for k in ("cases.csv", "index.html", "pins.csv")},
        "source changed",
    )
    p = doc["protocol"]
    expected = {
        "report_sha256": digest(files["plan.json"]),
        "input_sha256": doc["input_sha256"],
        "all_cases": doc["cases"],
        "blocked_cases": doc["blocked_cases"],
        "total_weight": str(doc["total_weight"]),
        "eligible_weight": str(doc["total_weight"] - doc["blocked_weight"]),
        "model_fs": str(p["model"]),
        "delivery_fs": str(p["delivery"]),
        "setup_only": p["setup_only"],
        "unknown_hold_rows": doc["unknown_hold_rows"],
        "rate_gsps": str(p["rate"]) if p.get("rate") is not None else None,
        "reader_fs": str(p.get("guard", 0)),
        "kept_fs": list(map(str, p["keep"])),
        "reversal": p["reversal"],
        "common": p["common"],
    }
    need(
        json.dumps(cert["source"], sort_keys=True)
        == json.dumps(expected, sort_keys=True),
        "different plan",
    )
    need(
        cert["release"] is release and num(cert["band_fs"]) == span,
        "different loss policy",
    )
    ceiling, legal = menu_of(doc["protocol"]["grid"])
    keep = () if release else tuple(doc["protocol"]["keep"])
    need(type(release) is bool and type(span) is int and span >= 0, "bad loss policy")
    need(
        all(type(x) is int and legal(x) for x in keep) and len(set(keep)) == len(keep),
        "retained settings",
    )
    links = {}
    source = csv.DictReader(
        io.StringIO(files["cases.csv"].decode(), newline=""), strict=True
    )
    all_runs = set()
    runs = {}
    states = {}
    windows = {}
    for line in source:
        name, k, run, state = line["case"], line["clock"], line["run"], line["status"]
        need(
            state in ("covered", "budget", "blocked")
            and states.setdefault(name, state) == state,
            "status",
        )
        need(
            k and run and name and links.setdefault(run, k) == k, "changed clock group"
        )
        all_runs.add(run)
        seen = runs.setdefault(name, set())
        need(run not in seen, "duplicate run")
        seen.add(run)
        if state == "blocked":
            continue
        lo, hi = period(line["first_ps"]), period(line["last_ps"])
        need(
            legal(lo)
            and legal(hi)
            and lo <= hi
            and windows.setdefault((name, k), (lo, hi)) == (lo, hi),
            "invalid window",
        )
    need(
        len(states) == doc["cases"] and all(s == all_runs for s in runs.values()),
        "missing case or run",
    )
    if isinstance(names, str):
        need(names in ("original", "eligible"), "unknown roster")
        names = [
            k
            for k, v in states.items()
            if v == "covered" or (v == "budget" and names == "eligible")
        ]
    need(
        names
        and len(set(names)) == len(names)
        and sorted(names) == cert["cases"]
        and all(states.get(k) in ("covered", "budget") for k in names),
        "different or unavailable cohort",
    )
    wanted = {key: w for key, w in windows.items() if key[0] in names}
    blocked = [
        {"case": k, "clock": g, "lo_fs": str(a), "hi_fs": str(b)}
        for (k, g), (a, b) in sorted(wanted.items())
        if b - a <= span
    ]
    common = {
        "schema",
        "evidence",
        "decision",
        "physical",
        "measurements",
        "approved",
        "source",
        "cases",
        "band_fs",
        "release",
        "possible",
    }
    if blocked:
        need(
            set(cert) == common | {"blocked_windows"}
            and cert["possible"] is False
            and cert["blocked_windows"] == blocked,
            "obstruction",
        )
        return None
    need(
        set(cert) == common | {"minimum", "requests_fs", "observations_fs", "proof"}
        and cert["possible"] is True,
        "wrong feasibility",
    )
    need(isinstance(cert["requests_fs"], list), "missing settings list")
    points = list(map(num, cert["requests_fs"]))
    need(
        points == sorted(set(points))
        and all(legal(x) for x in points)
        and set(keep) <= set(points)
        and type(cert["minimum"]) is int
        and len(points) == cert["minimum"],
        "illegal settings",
    )
    observed = cert["observations_fs"]
    need(
        set(observed) == set(names)
        and {(k, g) for k, row in observed.items() for g in row} == set(wanted),
        "missing observations",
    )
    for (k, g), (a, b) in wanted.items():
        need(
            isinstance(observed[k][g], list) and len(observed[k][g]) == 2,
            "expected a pair",
        )
        left, right = map(num, observed[k][g])
        need(
            a <= left < right <= b
            and left in points
            and right in points
            and right - left > span,
            "bad separation",
        )
    audit_bound(wanted, span, ceiling, keep, len(points), cert["proof"])
    return len(points)


def verify_tolerance(files, report, names, budget, release=False):
    """Check both neighbors. No optimality search and no trust in a declared limit."""
    hold(report)
    need(
        set(report)
        == {
            "schema",
            "evidence",
            "decision",
            "physical",
            "approved",
            "measurements",
            "budget",
            "last_fs",
            "feasible",
            "first_failure",
        }
        and report["schema"] == "sv-cohort-tolerance-1"
        and type(report["budget"]) is int
        and report["budget"] == budget
        and type(budget) is int
        and budget >= 0,
        "wrong calibration budget",
    )
    last = report["last_fs"]
    if last is None:
        need(report["feasible"] is None, "unexpected schedule")
        stop = 0
    else:
        width = num(last)
        cost = verify(files, report["feasible"], names, width, release)
        need(cost is not None and cost <= budget, "infeasible boundary")
        stop = width + 1
    next_cost = verify(files, report["first_failure"], names, stop, release)
    need(next_cost is None or next_cost > budget, "higher width still feasible")
    return stop - 1 if stop > 0 else None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("certificate", type=Path)
    goal = p.add_mutually_exclusive_group(required=True)
    goal.add_argument("--band-ps", help="width of one closed rejection band in ps")
    goal.add_argument(
        "--budget",
        type=int,
        help="find the widest loss band at this total setting budget",
    )
    p.add_argument("--release", action="store_true")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--original", action="store_true")
    g.add_argument("--eligible", action="store_true")
    g.add_argument("--case", action="append")
    g.add_argument(
        "--case-list", type=Path, help="file with one required case ID per line"
    )
    args = p.parse_args()
    try:
        files = {}
        required = {"plan.json", "cases.csv", "pins.csv", "index.html"}
        need(
            args.plan.is_dir()
            and not args.plan.is_symlink()
            and {x.name for x in args.plan.iterdir()} == required,
            "report inventory",
        )
        for name in sorted(required):
            path = args.plan / name
            need(path.is_file() and not path.is_symlink(), "missing or linked " + name)
            files[name] = path.read_bytes()
        cases = (
            args.case_list.read_text(encoding="utf-8-sig").splitlines()
            if args.case_list
            else args.case or ("original" if args.original else "eligible")
        )
        cert = json.loads(args.certificate.read_bytes(), object_pairs_hook=unique)
        if args.budget is not None:
            width = verify_tolerance(files, cert, cases, args.budget, args.release)
            if width is None:
                print("Verified no guarantee even for loss of one setting.")
            else:
                print(
                    "Verified last supported width",
                    width,
                    "fs. Checked the next fs too.",
                )
        else:
            minimum = verify(files, cert, cases, period(args.band_ps), args.release)
            print(
                "Verified obstruction."
                if minimum is None
                else f"Verified minimum of {minimum} settings."
            )
        print("Conditional timing model. No measurements. HOLD.")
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
