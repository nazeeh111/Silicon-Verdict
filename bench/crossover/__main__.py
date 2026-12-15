"""Register an experiment and read archives. No acquisition command."""

import argparse
from pathlib import Path

from ..model import dumps, sha
from . import practice, report, roster


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("freeze", "inspect", "score", "exercise", "partial"):
        cmd = commands.add_parser(name)
        cmd.add_argument("directory", type=Path)
        if name == "freeze":
            cmd.add_argument("--seed", required=True, type=int)
        if name in ("inspect", "score", "partial"):
            cmd.add_argument("--roster", required=True)
        if name == "score":
            cmd.add_argument("--outcomes", required=True)
        if name == "partial":
            cmd.add_argument("--run", required=True)
    args = parser.parse_args()
    root = args.directory
    if args.action == "freeze":
        print(roster.freeze(root, args.seed))
    elif args.action == "inspect":
        print(dumps(roster.reopen(root, args.roster)[0]))
    elif args.action == "partial":
        data, plans = roster.reopen(root, args.roster)
        f = plans[args.run]
        print(report.partial(root / "raw" / args.run, f, data["plans"][args.run])[0])
    elif args.action == "exercise":
        response = practice.exercise(root)
        print(
            dumps(
                {
                    k: response[k]
                    for k in ("source", "roster", "outcomes", "devices", "runs")
                }
            )
        )
        print("replayed.json", sha(root / "replayed.json"))
    else:
        print(dumps(report.score(root, args.roster, args.outcomes)))


if __name__ == "__main__":
    main()
