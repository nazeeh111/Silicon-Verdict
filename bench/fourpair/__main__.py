"""Offline registration and paired evidence replay. No equipment access."""

import argparse
from pathlib import Path

from ..model import dumps
from . import evidence, roster


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    for name in ("exercise", "freeze", "inspect", "close", "score"):
        cmd = commands.add_parser(name)
        cmd.add_argument("root", type=Path)
        if name == "freeze":
            cmd.add_argument("--seed", type=int, required=True)
        if name in ("inspect", "close", "score"):
            cmd.add_argument("--roster", required=True)
        if name == "score":
            cmd.add_argument("--outcomes", required=True)
    a = p.parse_args()
    if a.command == "exercise":
        from .exercise import exercise

        print(dumps(exercise(a.root)))
    elif a.command == "freeze":
        print(roster.freeze(a.root, a.seed))
    elif a.command == "inspect":
        print(dumps(roster.reopen(a.root, a.roster)[0]))
    elif a.command == "close":
        print(evidence.close(a.root, a.roster))
    else:
        print(dumps(evidence.score(a.root, a.roster, a.outcomes)))


if __name__ == "__main__":
    main()
