"""Bound the cost of choosing from recorded periods under simultaneous errors.

Use the same job code only for matching cases. Select --separate if equal
job codes cannot share a multiplier. No instruments or design tools are run.
"""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scale

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import schedule


def make(raw, limit=20100, local=0, common=0, separate=False, fixed=None):
    tab = schedule.parse(raw)
    return scale.analyze(tab, limit, local, common, separate, fixed) | {
        "menu": schedule.as_csv(tab)
    }


def main():
    cli = schedule.Usage(description=__doc__, allow_abbrev=False)
    cli.add_argument("menu", type=Path)
    for name in ["limit", "local", "common", "fixed", "proof"]:
        cli.add_argument("--" + name, action="append")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--matched",
        action="store_true",
        help="one common factor per identical job code",
    )
    mode.add_argument(
        "--separate",
        action="store_true",
        help="separate factors despite equal job codes",
    )
    args = cli.parse_args()
    try:

        def one(name, default=None):
            items = getattr(args, name)
            if not items:
                return default
            scale.require(len(items) == 1, "duplicate option")
            return items[0]

        limit = schedule.integer(one("limit", "20100"), 0, 10 * scale.M)
        local = schedule.integer(one("local", "0"), 0, scale.M - 1)
        common = schedule.integer(one("common", "0"), 0, scale.M - 1)
        scale.require(args.menu.stat().st_size <= 3_000_000)
        result = make(
            args.menu.read_text(encoding="utf8"),
            limit,
            local,
            common,
            args.separate,
            one("fixed"),
        )
        if one("proof"):
            with Path(one("proof")).open("x", encoding="utf8") as file:
                json.dump(result, file, allow_nan=False, indent=2, sort_keys=True)
                file.write("\n")
        choice = result["choice"]
        if choice:
            item = result["candidates"][choice]
            print("Choose", choice, "under the specified finite menu.")
            print(
                "Fewest effort units in a certificate",
                item["effort"],
                "using",
                item["jobs"],
                "reports.",
            )
        else:
            print("ABSTAIN. No certificate under these assumptions.")
        tol = result["minimum_limit_ppm"]
        print(
            "Minimum sufficient tolerance in ppm",
            tol if tol is not None else "unbounded",
        )
        print(
            "Hindsight evidence only. Physical error limits require separate support."
        )
        return 0 if choice else 2
    except (ValueError, UnicodeError, OSError, csv.Error, ArithmeticError) as exc:
        print("Rejected.", type(exc).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
