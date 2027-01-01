"""Which modeled clock-wire differences identify the sign at a given error?"""

import argparse
import json
import re
from fractions import Fraction as F

from .. import audit
from .replay import ROOT, SCALE, fixed, replay

CASES = {
    "direct112": "carrytile-b112/initial-bare",
    "direct108": "carrytile-b108/initial-bare",
    "neural112": "carryfliptile-b112/initial-bare",
    "neural108": "carryfliptile-b108/revised-bare",
    "neural108-first": "carryfliptile-b108/initial-bare",
    "neural108-repair": "carryfliptile-b108/revised-initial",
}


def amount(text):
    """A decimal, never a binary float. Bound exponents before conversion."""
    if len(text) > 96 or not re.fullmatch(
        r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,3})?", text
    ):
        raise argparse.ArgumentTypeError("expected a nonnegative decimal error in fF")
    return F(text)


def decision(stage, error, allowed, smaller=None):
    """Classify exactly this many wires. Never extrapolate past a pruning bound."""
    count = stage.count
    choices = [(v, k) for k, v in stage.tested.items() if allowed.issuperset(k)]
    screened = None if stage.cutoff is None else F(stage.cutoff, SCALE)
    if smaller and smaller["status"] == "sign_certified" and len(allowed) >= count:
        # A working smaller set stays sufficient with another reading.
        before = smaller["wires"]
        extra = min(allowed - set(before))
        choices.append((smaller["witness_limit"], tuple(sorted([*before, extra]))))
    value = max((q for q, _ in choices), default=F(0))
    names = min((k for q, k in choices if q == value), default=())
    complete = screened is None or value >= screened
    if len(allowed) < count:
        status = "insufficient_wires"
    elif error < value:
        status = "sign_certified"
    elif screened is None or error >= screened:
        status = "zero_possible"
    else:
        status = "unresolved"
    return {
        "count": count,
        "status": status,
        "witness_limit": value,
        "wires": list(names) if status == "sign_certified" else [],
        "upper": value if complete else screened,
        "exact_optimum": complete and len(allowed) >= count,
    }


def formatted(row):
    return {
        "count": row["count"],
        "status": row["status"],
        "wires": row["wires"],
        "optimum_ff": None
        if row["status"] == "insufficient_wires"
        else {
            "floor": fixed(row["witness_limit"]),
            "ceiling": fixed(row["upper"], True),
            "identified": row["exact_optimum"],
        },
    }


def report(data, case, error, omitted):
    code = CASES[case]
    layout = code.split("/")[0]
    document, _ = audit.read(ROOT / (layout + ".json.z"))
    wires = set(document["tree"])
    missing = set(omitted) - wires
    if missing:
        raise ValueError("unknown wire for " + case + " " + ", ".join(sorted(missing)))
    use = wires - set(omitted)
    first, extra = data[code]
    low = decision(first, error, use)
    high = decision(extra, error, use, low)
    least = next(
        (x["count"] for x in (low, high) if x["status"] == "sign_certified"), None
    )
    return {
        "case": case,
        "model": code,
        "wire_pool": len(wires),
        "unavailable": sorted(set(omitted)),
        "minimum_if_resolved": least,
        "budgets": [formatted(low), formatted(high)],
    }


def render(doc, verbose):
    print(
        "CLOCK OBSERVATIONS    Isolated capacitor models only. No measurements. HOLD."
    )
    print("Common absolute error around each quiet difference:", doc["error_ff"], "fF")
    print(
        "Limits are rounded outwards. Decisions use exact fractions. Equality allows zero."
    )
    print()
    for result in doc["comparisons"]:
        print(result["case"], " ", result["model"])
        if result["unavailable"]:
            print("  Unavailable", ", ".join(result["unavailable"]))
        for row in result["budgets"]:
            bounds = row["optimum_ff"]
            label = {
                "sign_certified": "strict sign",
                "zero_possible": "zero possible",
                "unresolved": "unresolved",
                "insufficient_wires": "too few wires",
            }[row["status"]]
            text = f"  {row['count']:2d} wires   {label:16s}"
            if bounds is not None:
                text += f"  [{bounds['floor']}, {bounds['ceiling']}] fF"
                if not bounds["identified"]:
                    text += "  partial bounds"
            print(text)
            if verbose and row["wires"]:
                print(" " * 5 + ", ".join(row["wires"]))
        print()
    print(
        "A reading is a modeled difference. The limits say nothing about probe access, timing or energy."
    )
    if any(
        row["status"] == "unresolved"
        for c in doc["comparisons"]
        for row in c["budgets"]
    ):
        print(
            "Unresolved means some omitted sets may still work below the screening cutoff."
        )


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument(
        "--model", choices=CASES, help="show one comparison and its wire sets"
    )
    ap.add_argument(
        "--error-ff",
        default=None,
        help="uniform absolute departure from reference in fF",
    )
    ap.add_argument(
        "--without",
        action="append",
        default=[],
        metavar="WIRE",
        help="unavailable wire, repeatable with --model",
    )
    ap.add_argument(
        "--json", action="store_true", help="emit the complete decision as JSON"
    )
    ap.add_argument(
        "--example-panel", action="store_true", help="print a six-wire example as JSON"
    )
    ap.add_argument(
        "--panel", metavar="FILE", help="optimize a supplied exact response matrix"
    )
    ap.add_argument(
        "--budget", metavar="K", type=int, help="maximum wires on the supplied panel"
    )
    ap.add_argument(
        "--check", metavar="PROOF", help="verify a panel certificate without optimizing"
    )
    ap.add_argument(
        "--access",
        metavar="P",
        type=int,
        help="prepare at most P wires before one known outage, then take up to K readings",
    )
    ap.add_argument(
        "--stress-panel",
        metavar="K",
        type=int,
        help="print a tight positive-coefficient access example as JSON",
    )
    ap.add_argument(
        "--example-access",
        action="store_true",
        help="print a compressed Neural 108 whole-tree panel for five wires",
    )
    args = ap.parse_args(argv)
    if args.panel == "" or args.check == "":
        ap.error("expected nonempty file paths")
    modes = [
        k
        for k in ("example_panel", "example_access", "stress_panel")
        if vars(args)[k] is not False and vars(args)[k] is not None
    ]
    if modes:
        if len(modes) != 1 or any(
            v is not None and v is not False and v != []
            for k, v in vars(args).items()
            if k != modes[0]
        ):
            ap.error("choose one example with no other options")
        if args.stress_panel is not None:
            from .extremal import example as stress_case

            if args.stress_panel < 1:
                ap.error("stress panel K must be positive")
            raw = stress_case(args.stress_panel)
        else:
            from .sample import example, reserve_example

            raw = reserve_example() if args.example_access else example()
        print(raw.decode(), end="")
        return
    if (
        args.budget is not None or args.check is not None or args.access is not None
    ) and not args.panel:
        ap.error("--budget, --access and --check require --panel")
    if args.panel and (
        args.model or args.without or (args.budget is None and not args.check)
    ):
        ap.error(
            "--panel requires --budget or --check and cannot use --model or --without"
        )
    if args.without and not args.model:
        ap.error("--without requires --model")
    try:
        error = amount(args.error_ff if args.error_ff is not None else "0")
    except argparse.ArgumentTypeError as exc:
        ap.error(str(exc))
    if args.panel is not None:
        from .panel_cli import run

        try:
            run(args, error)
        except (OSError, ArithmeticError, ValueError, RecursionError) as exc:
            ap.error(str(exc))
        return
    results = replay()
    if set(results) != set(CASES.values()):
        raise ValueError("unexpected case inventory")
    try:
        comparisons = [
            report(results, key, error, args.without)
            for key in ([args.model] if args.model else CASES)
        ]
    except ValueError as exc:
        ap.error(str(exc))
    doc = {
        "schema": "sv-quiet-decision-v1",
        "evidence": "isolated_capacitor_model",
        "approved": False,
        "physical": False,
        "integrated": False,
        "measurements": 0,
        "decision": "HOLD",
        "error_ff": args.error_ff if args.error_ff is not None else "0",
        "comparisons": comparisons,
    }
    if args.json:
        print(json.dumps(doc, sort_keys=True))
    else:
        render(doc, bool(args.model))


if __name__ == "__main__":
    main()
