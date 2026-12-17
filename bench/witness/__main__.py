"""Offline handoff for the five probes. The CLI cannot start a real acquisition."""

import argparse
from pathlib import Path

from bench.fourpair import roster
from bench.model import dumps, loads

from . import cohort, plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for key in (
        "demo",
        "basis",
        "bind",
        "freeze",
        "inspect",
        "recipes",
        "close",
        "score",
    ):
        cmd = sub.add_parser(key)
        cmd.add_argument("root", type=Path)
        if key in ("basis", "bind"):
            cmd.add_argument("settings", type=Path)
        if key == "freeze":
            cmd.add_argument("--seed", type=int, required=True)
        if key in ("inspect", "recipes", "close", "score"):
            cmd.add_argument("--roster", required=True)
        if key == "score":
            cmd.add_argument("--outcomes", required=True)
    a = parser.parse_args()
    root = a.root
    if a.action == "demo":
        from .exercise import demo

        print(dumps(demo(root)))
    elif a.action in ("basis", "bind"):
        settings = loads(roster.regular(a.settings).read_bytes())
        procedure = roster.regular(root / "procedure.txt").read_bytes()
        folder = roster.directory(root / "integration")
        if a.action == "basis":
            print(dumps(plan.basis(settings, procedure, folder)))
        else:
            print(
                roster.write(
                    root / "plan.json", plan.build(settings, procedure, folder)
                )
            )
    elif a.action == "freeze":
        print(cohort.freeze(root, a.seed))
    elif a.action == "inspect":
        print(dumps(cohort.reopen(root, a.roster)[0]))
    elif a.action == "recipes":
        for row in cohort.recipes(root, a.roster):
            print(dumps(row))
    elif a.action == "close":
        print(cohort.close(root, a.roster))
    else:
        print(dumps(cohort.compare(root, a.roster, a.outcomes)))


if __name__ == "__main__":
    main()
