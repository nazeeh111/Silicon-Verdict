"""Choose equivalent combinational RTL on the iCE40 timing model with wire uncertainty.

The stated wire ranges are stress assumptions. No hardware is touched.
Only use trusted input files. Run a new study in a new directory.
"""

import argparse
import re
import subprocess
import sys
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import catalog as cat
import decision
import freeze_queue
import lane
import prepare

need = cat.need


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = p.add_subparsers(dest="action", required=True)
    for op in ("solve", "prepare", "select", "audit", "check"):
        sub = commands.add_parser(op, allow_abbrev=False)
        sub.add_argument("directory", type=Path)
        if op in ("solve", "prepare"):
            sub.add_argument(
                "sources",
                type=Path,
                nargs="+",
                help="reference first, trusted .sv or .v files",
            )
            sub.add_argument("--top", default="top")
            sub.add_argument("--seeds", default="17,53,97")
            sub.add_argument("--min-scale", type=Q, default=Q(4, 5))
            sub.add_argument("--max-scale", type=Q, default=Q(6, 5))
            sub.add_argument(
                "--local",
                type=Q,
                default=Q(1, 100),
                help="fractional radius such as 1/100",
            )
            sub.add_argument(
                "--excess", type=Q, default=Q(0), help="fractional loss you can accept"
            )
        else:
            sub.add_argument(
                "--expect", help="verify an independently retained plan digest"
            )
        if op in ("solve", "select", "audit"):
            sub.add_argument("--steps", type=int, help="maximum new routing jobs")
    return p


def settings(opt):
    root = prepare.no_links(opt.directory.absolute())
    routes = prepare.no_links(root / "routes")
    spec = routes / "plan.json"
    mapping = prepare.no_links(root / "maps")
    if opt.action in ("prepare", "solve"):
        prefs = decision.Policy(opt.min_scale, opt.max_scale, opt.local, opt.excess)
        pieces = opt.seeds.split(",")
        need(
            all(re.fullmatch("[1-9][0-9]{0,9}", s) for s in pieces),
            "positive integer seeds",
        )
        if root.exists():
            need(spec.is_file(), "preserve incomplete work. Use a new folder")
        data = prepare.prepare(mapping, opt.sources, opt.top, [int(x) for x in pieces])
        routes.mkdir(exist_ok=True)
    else:
        original = prepare.read(spec)
        need(opt.expect is None or opt.expect == cat.digest(original), "different plan")
        prefs = lane.policy(cat.decode(original))
        data = prepare.confirm(mapping)
    config = data["plan"]
    plan = freeze_queue.settings(
        "custom",
        config["order"],
        config["seeds"],
        prefs,
        {m: d["map_sha256"] for m, d in data["designs"].items()},
        config["tools"],
        cat.digest(cat.encode(data)),
    )
    body = cat.encode(plan)
    if opt.action in ("prepare", "solve"):
        prepare.seal(spec, body)
    need(prepare.read(spec) == body, "plan changed")
    print("Plan SHA-256", cat.digest(body), flush=True)
    print(
        "Common wire multiplier",
        prefs.lo,
        "through",
        prefs.hi,
        "with local radius",
        prefs.local,
        "and allowed excess",
        prefs.excess,
    )
    print("Timing stress model only. No board or chip measurements.")
    return routes, plan, {m: mapping / m for m in config["order"]}


def explain(doc, total):
    decision_record = doc["summary"]["outcome"]
    evidence = decision_record["proof"]
    print(
        "Known placements",
        decision_record["observed"],
        "minimum proof",
        evidence["jobs"],
    )
    if decision_record["status"] == "impossible":
        print(
            "ABSTAIN. No fixed design satisfies this tolerance, even if every remaining job is completed."
        )
        for m, row in evidence["blockers"].items():
            print(
                m,
                "loses to",
                row["rival"],
                "at common scale",
                row["scale"],
                "using seed",
                row["job"],
            )
        bounds = decision_record["bounds"]
        if decision_record["observed"] == total:
            print("Smallest worst excess", bounds["excess"], "for", bounds["choice"])
    else:
        choice = decision_record["choice"]
        print("Certified", choice)
        bound = decision_record["bounds"]
        proof = next(row for row in bound["rows"] if row["design"] == choice)
        print("Worst relative excess", proof["excess"], "within this model")
        print(
            "Limiting rival",
            proof["rival"],
            "at common scale",
            proof["scale"],
            "with period ratio",
            proof["versus"],
        )
    for name, seeds in evidence["add"].items():
        print("Keep", name, "seeds", ", ".join(seeds))


def main():
    args = parser().parse_args()
    try:
        steps = getattr(args, "steps", None)
        need(steps is None or steps >= 0, "negative steps")
        root, record, sources = settings(args)
        if args.action == "prepare":
            return 0
        check = args.action == "check"
        audit = (
            args.action == "audit"
            or check
            and (
                (root / "audit").exists()
                or (root / "audit.json").exists()
                or any((root / "trail").glob("audit-*.json"))
            )
        )
        doc = lane.execute(
            root,
            record,
            sources,
            "audit" if audit else "select",
            steps,
            read_only=check,
        )
        if doc is None:
            return 2
        explain(doc, len(record["order"]) * len(record["seeds"]))
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        ArithmeticError,
        IndexError,
        StopIteration,
        RecursionError,
        subprocess.SubprocessError,
    ) as error:
        print("HOLD.", str(error) or type(error).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
