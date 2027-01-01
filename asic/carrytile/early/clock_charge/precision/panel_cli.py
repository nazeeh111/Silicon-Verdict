"""Keep file input local and separate panel verification from optimization."""

import json
from pathlib import Path

from ..audit import distinct, must
from . import access_check, panel
from .replay import fixed


def ask(limit, error):
    return {"error_ff": str(error), "strict_sign": limit is None or error < limit}


def run(args, error):
    data = panel.load(Path(args.panel).read_bytes())
    budget = args.budget
    capacity = args.access
    if args.check is not None:
        record = json.loads(Path(args.check).read_bytes(), object_pairs_hook=distinct)
        must(
            type(record) is dict and type(record.get("query")) is dict,
            "expected a proof and query",
        )
        old = record.pop("query")
        if budget is None:
            budget = record.get("budget")
        if capacity is None and record.get("schema") == "sv-wire-access-proof-v1":
            capacity = record.get("capacity")
        limit = (
            panel.verify(data, budget, record)
            if capacity is None
            else access_check.verify(data, budget, capacity, record)
        )
        seen = panel.exact(old.get("error_ff"))
        must(
            seen >= 0
            and type(old.get("strict_sign")) is bool
            and old == ask(limit, seen),
            "stored decision differs",
        )
        if args.error_ff is None:
            error = seen
    elif capacity is not None:
        from .access import optimize as plan_access

        record = plan_access(data, budget, capacity)
        limit = access_check.verify(data, budget, capacity, record)
    else:
        from .choose import optimize

        record = optimize(data, budget)
        limit = panel.verify(data, budget, record)
    query = ask(limit, error)
    if args.json:
        print(json.dumps(record | {"query": query}, sort_keys=True))
        return
    print(
        "Verified the saved proof."
        if args.check is not None
        else "Optimized and verified the supplied model."
    )
    print("No physical measurements. HOLD.")
    print("Wire budget", budget, "of", len(data.names))
    if capacity is not None:
        print("Known outage of one wire. Access budget", capacity)
    if limit is None:
        print("The sign already holds on the entire box without readings.")
    else:
        print("Best uniform limit in fF", f"[{fixed(limit)}, {fixed(limit, True)}]")
        if capacity is None:
            print("Selected wires", ", ".join(record["selection"]) or "(none)")
        elif limit:
            print("Prepare", ", ".join(record["pool"]))
            for lost, reply in sorted(record["responses"].items()):
                print("  Without", lost, "read", ", ".join(reply["selection"]))
        else:
            print("Every allowed pool has a defeating outage.")
        print("Zero-score points covering all choices", len(record["zero_points"]))
        if limit:
            print(
                "The strict guarantee ends at equality. Decisions use the exact fraction."
            )
        else:
            print("Even exact reference readings can permit zero.")
    if capacity is None:
        result = (
            "the sign is determined."
            if query["strict_sign"]
            else "zero remains possible for every selection."
        )
    else:
        result = (
            "a plan tolerates any one loss."
            if query["strict_sign"]
            else "every access plan admits zero after some single loss."
        )
    print(
        "At",
        fixed(error).rstrip("0").rstrip(".")
        if 10**12 % error.denominator == 0
        else str(error),
        "fF",
        result,
    )
