"""Generate portable test and exception tables. No equipment interface."""

import csv
import json
from collections import Counter
from dataclasses import asdict, replace
from fractions import Fraction
from hashlib import sha256
from io import StringIO

from . import audit, solve
from .records import (
    Grid,
    Protocol,
    first_accepted,
    last_accepted,
    parse,
    predict,
    ps,
    require,
)

SCHEMA = "silicon-verdict-clock-plan-v1"
COLUMNS = (
    "case",
    "stimulus",
    "weight",
    "status",
    "run",
    "clock",
    "leading_method",
    "request_ps",
    "first_ps",
    "last_ps",
    "pass_limit",
    "late_limit",
    "closest_ps",
    "max_error_ps",
    "problem",
)
PINS = (
    "case",
    "stimulus",
    "run",
    "clock",
    "request_ps",
    "method",
    "lane",
    "setup_ps",
    "hold_ps",
    "bit",
    "held",
    "before",
    "after",
    "model_test",
    "spare_ps",
)


def csv_body(header, rows):
    dst = StringIO(newline="")
    writer = csv.writer(dst, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return dst.getvalue().encode()


def packed(data):
    return (json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def diagnose(bound, protocol):
    """Describe the tightest pair of constraints even for an impossible window."""
    grid = protocol.grid
    point, margin = solve.nearest(bound, grid)
    require(
        audit.allowed(grid, point, point)
        and bound.low + margin <= point <= bound.high - margin
        and not audit.allowed(grid, bound.low + margin + 1, bound.high - margin - 1),
        "wrong local tolerance limit",
    )
    jitter = protocol.delivery
    left, right = bound.low + jitter, bound.high - jitter
    endpoints = audit.allowed(grid, left, right)
    if bound.low > bound.high:
        reason = (
            "reader or threshold conflict at zero delivery error"
            if protocol.rate is not None
            else "overlap even with exact delivery"
        )
    elif left > right:
        reason = "delivery error"
    elif right < grid.first or left > grid.last:
        reason = "outside clock range"
    elif not endpoints:
        reason = "between settings"
    else:
        reason = ""
    require(
        (not reason) == (margin >= jitter) and endpoints == grid.clip(left, right),
        "clock conflict",
    )
    return endpoints or (None, None), point, margin, reason


def make_rows(candidate, protocol, plan, chosen):
    trial = candidate.trial
    errors = [problem + " at " + where for where, problem in candidate.problems]
    details = {}
    if not errors:
        for b in candidate.bounds:
            (first, last), closest, margin, reason = diagnose(b, protocol)
            if reason:
                errors.append(reason + " at " + b.clock)
            request = None
            if chosen:
                hits = [
                    t
                    for t in plan.points
                    if b.low + plan.tolerance <= t <= b.high - plan.tolerance
                ]
                require(hits, "missing robust request")
                request = max(hits, key=lambda t: (min(t - b.low, b.high - t), -t))
            details[b.clock] = (
                request,
                first,
                last,
                b.passes,
                b.misses,
                closest,
                margin,
            )
    state = "covered" if chosen else "blocked" if errors else "budget"
    require(not chosen or not errors, "covered a blocked trial")
    reason = " | ".join(errors)
    prefix = (trial.id, trial.stimulus, trial.weight, state)
    rows = []
    pins = []
    for run, winner in zip(trial.runs, candidate.winners, strict=True):
        key = "common" if protocol.common else run.clock
        time, lo, hi, early, late, near, limit = details.get(key, (None,) * 7)
        line = [
            ps(v) if type(v) is int else v
            for v in (time, lo, hi, early, late, near, limit)
        ]
        rows.append((*prefix, run.label, key, winner, *line, reason))
        if not chosen:
            continue
        for a in run.lanes:
            miss = a.method not in ("control", winner)
            target = "late" if miss else "meet"
            # Slack to the first *invalid* integer setting, minus one fs.
            room = (
                last_accepted(a.setup - protocol.model, protocol) - time
                if miss
                else time - first_accepted(a.setup + protocol.model, protocol)
            ) - protocol.delivery
            require(room >= plan.tolerance - protocol.delivery, "pin guard")
            words = tuple(
                hex(t) if t is not None else None for t in (a.held, a.before, a.after)
            )
            hold = None if a.hold is None else ps(a.hold)
            pins.append(
                (
                    trial.id,
                    trial.stimulus,
                    run.label,
                    key,
                    ps(time),
                    a.method,
                    a.lane,
                    ps(a.setup),
                    hold,
                    a.bit,
                    *words,
                    target,
                    ps(room),
                )
            )
    return rows, pins, state


def generate(source, protocol, budget=None):
    trials = parse(source)
    candidates = [predict(trial, protocol) for trial in trials]
    plan = solve.optimize(candidates, protocol, budget)
    chosen = audit.check(candidates, protocol, budget, plan)
    rows = []
    pins = []
    counts = Counter()
    weights = Counter()
    causes = Counter()
    for c in candidates:
        lines, checks, state = make_rows(c, protocol, plan, c.trial.id in chosen)
        rows.extend(lines)
        pins.extend(checks)
        counts[state] += 1
        weights[state] += c.trial.weight
        if state == "blocked":
            causes.update({t.split(" at ")[0] for t in lines[0][-1].split(" | ")})
    require(weights["covered"] == plan.value, "wrong summary")
    index = {c.trial.id: c for c in candidates}
    minimum = [
        {
            "case": case,
            "clock": index[case].bounds[i].clock,
            "first_fs": lo,
            "last_fs": hi,
        }
        for lo, hi, (case, i) in plan.minimum
    ]
    summary = {
        "schema": SCHEMA,
        "evidence": "conditional_setup_model",
        "physical": False,
        "approved": False,
        "measurements": 0,
        "decision": "HOLD",
        "input_sha256": sha256(source).hexdigest(),
        "protocol": asdict(protocol),
        "budget": budget,
        "unknown_hold_rows": sum(
            a.hold is None for t in trials for r in t.runs for a in r.lanes
        ),
        "cases": len(trials),
        "total_weight": sum(weights.values()),
        "covered_cases": counts["covered"],
        "blocked_cases": counts["blocked"],
        "budget_cases": counts["budget"],
        "covered_weight": plan.value,
        "blocked_weight": weights["blocked"],
        "budget_weight": weights["budget"],
        "fraction": str(Fraction(plan.value, sum(weights.values()))),
        "problems_by_case": dict(causes),
        "requests_fs": list(plan.points),
        "last_delivery_fs": plan.tolerance,
        "one_fs_more_weight": plan.next_value,
        "full_cover_lower_bound": minimum,
        "full_cover_settings_fs": sorted(
            [*protocol.keep, *(b["last_fs"] for b in minimum)]
        ),
        "scheduled_rows": len(pins),
    }
    if protocol.goal is not None:
        from .targets import threshold

        summary["coverage_goal"] = threshold(
            candidates, protocol, budget, summary["total_weight"], plan.value
        )
    else:
        summary["protocol"].pop("goal")
    if protocol.rate is None:
        # Keep the first release's byte-level receipts replayable.
        for key in ("rate", "guard"):
            summary["protocol"].pop(key)
    else:
        summary["sample_brackets"] = brackets(protocol, plan.points)
    if protocol.keep:
        free = replace(protocol, keep=())
        replacement = solve.optimize(candidates, free, budget)
        other = audit.check(candidates, free, budget, replacement)
        require(
            replacement.value >= plan.value, "retained schedule beat free optimization"
        )
        summary["alternative"] = {
            "requests_fs": list(replacement.points),
            "last_delivery_fs": replacement.tolerance,
            "covered_weight": replacement.value,
            "fraction": str(Fraction(replacement.value, summary["total_weight"])),
            "gain_weight": replacement.value - plan.value,
            "gained": sorted(other.keys() - chosen.keys()),
            "lost": sorted(chosen.keys() - other.keys()),
        }
    return summary, rows, pins


def files(source, protocol, budget, *, reports=None):
    summary, rows, pins = generate(source, protocol, budget)
    if reports is not None:
        require(
            reports["csv_sha256"] == summary["input_sha256"]
            and reports["cases"] == summary["cases"],
            "different report source",
        )
        summary["timing_import"] = reports
    from .view import report

    tables = {
        "cases.csv": csv_body(COLUMNS, rows),
        "pins.csv": csv_body(PINS, pins),
        "index.html": report(summary, rows, pins),
    }
    summary["files"] = {name: sha256(data).hexdigest() for name, data in tables.items()}
    return {"plan.json": packed(summary), **tables}


def brackets(p, points):
    """Exact endpoints in fs, including the stated delivery error."""
    output = []
    for t in points:
        h = Fraction(1_000_000, p.rate)
        low = -(-(t - p.delivery) // h)
        high = (t + p.delivery) // h
        output.append(
            {
                "setting_fs": t,
                "minimum_fs": str((low - 2) * h - p.guard),
                "maximum_fs": str((high + 2) * h + p.guard),
            }
        )
    return output


def printout(summary):
    points = summary["requests_fs"]
    lines = [
        "Silicon Verdict   /   setup model   /   hardware HOLD",
        f"{summary['covered_cases']} of {summary['cases']} cases covered   ·   weighted fraction {summary['fraction']}",
        f"{summary['blocked_cases']} blocked   ·   {summary['budget_cases']} outside budget",
    ]
    if "coverage_goal" in summary:
        from .targets import explain

        lines.append(explain(summary["coverage_goal"]))
    if "sample_brackets" in summary:
        p = summary["protocol"]
        lines.append(
            f"Ideal reader at {p['rate']} GSa/s, extra interval error ±{ps(p['guard'])} ps. All phases."
        )
    if summary["unknown_hold_rows"]:
        count = summary["unknown_hold_rows"]
        note = (
            "ignored by setup-only request"
            if summary["protocol"]["setup_only"]
            else "blocks affected cases"
        )
        lines.append(f"Missing hold slack on {count} rows, {note}.")
    keep = summary["protocol"]["keep"]
    if keep:
        lines.append(
            "Retained inside the budget · " + " / ".join(ps(t) for t in keep) + " ps"
        )
    if summary["covered_weight"]:
        lines.append("Request " + " / ".join(ps(v) for v in points) + " ps")
        v = summary["last_delivery_fs"]
        lines.append(
            f"Coverage holds through ±{ps(v)} ps. "
            f"At ±{ps(v + 1)} ps the best weighted fraction is "
            f"{Fraction(summary['one_fs_more_weight'], summary['total_weight'])}."
        )
    else:
        lines.append("No complete test at this budget and tolerance.")
    if keep:
        alt = summary["alternative"]
        request = " / ".join(ps(t) for t in alt["requests_fs"])
        lines.append(
            f"Replanning from scratch covers {alt['fraction']} of the weight. "
            f"The alternative gains {len(alt['gained'])} cases and loses {len(alt['lost'])}."
        )
        if request:
            lines.append("Alternative · " + request + " ps")
    n = len(summary["full_cover_settings_fs"])
    if summary["cases"] > summary["blocked_cases"]:
        lines.append(
            f"Covering every eligible case requires exactly {n} settings at the requested tolerance."
        )
    for key, v in sorted(
        summary["problems_by_case"].items(), key=lambda p: (-p[1], p[0])
    ):
        lines.append(f"  {v:>5}   {key}")
    return "\n".join(lines)


def recover(receipt):
    doc = json.loads(receipt)
    require(type(doc) is dict and doc.get("schema") == SCHEMA, "unexpected receipt")
    p = doc["protocol"].copy()
    g = p.pop("grid")
    p["keep"] = tuple(p["keep"])
    grid = Grid(g["first"], g["last"], g["step"], tuple(g["menu"]))
    return Protocol(grid, **p), doc["budget"]


def readback(path, source, expected=None, *, reports=None):
    receipt = (path / "plan.json").read_bytes()
    protocol, budget = recover(receipt)
    require(
        json.loads(receipt)["input_sha256"] == sha256(source).hexdigest(),
        "different CSV from run",
    )
    require(
        json.loads(receipt).get("timing_import") == reports,
        "changed report set or input mode",
    )
    generated = (
        files(source, protocol, budget, reports=reports)
        if expected is None
        else expected
    )
    require(
        {p.name for p in path.iterdir()} == set(generated),
        "unexpected output inventory",
    )
    for name, data in generated.items():
        file = path / name
        require(
            not file.is_symlink() and file.is_file() and file.read_bytes() == data,
            "changed " + name,
        )
    return json.loads(receipt)
