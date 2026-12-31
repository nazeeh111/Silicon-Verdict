"""Keep file input local and separate panel verification from optimization."""

import json
from pathlib import Path

from ..audit import distinct, must
from . import panel
from .replay import fixed


def ask(limit, error):
    return {"error_ff": str(error), "strict_sign": limit is None or error < limit}


def run(args, error):
    data = panel.load(Path(args.panel).read_bytes())
    budget = args.budget
    if args.check is not None:
        record = json.loads(Path(args.check).read_bytes(), object_pairs_hook=distinct)
        must(
            type(record) is dict and type(record.get("query")) is dict,
            "expected a proof and query",
        )
        old = record.pop("query")
        if budget is None:
            budget = record.get("budget")
        limit = panel.verify(data, budget, record)
        seen = panel.exact(old.get("error_ff"))
        must(
            seen >= 0
            and type(old.get("strict_sign")) is bool
            and old == ask(limit, seen),
            "stored decision differs",
        )
        if args.error_ff is None:
            error = seen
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
    if limit is None:
        print("The sign already holds on the entire box without readings.")
    else:
        print("Best uniform limit in fF", f"[{fixed(limit)}, {fixed(limit, True)}]")
        print("Selected wires", ", ".join(record["selection"]) or "(none)")
        print("Zero-score points covering all choices", len(record["zero_points"]))
        if limit:
            print(
                "The strict guarantee ends at equality. Decisions use the exact fraction."
            )
        else:
            print("Even exact reference readings permit zero.")
    print(
        "At",
        fixed(error).rstrip("0").rstrip(".")
        if 10**12 % error.denominator == 0
        else str(error),
        "fF",
        "the sign is determined."
        if query["strict_sign"]
        else "zero remains possible for every selection.",
    )
