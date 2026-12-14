"""Offline replay with a pinned training cohort, test design and forecast."""

import argparse
from pathlib import Path

from .campaign import encode, freeze, replay


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    demo = actions.add_parser(
        "demo", help="build software-only fixtures in a fresh directory"
    )
    demo.add_argument("directory", type=Path)
    for command in ("freeze", "score"):
        sub = actions.add_parser(command)
        for field in ("training", "target", "seal"):
            sub.add_argument(field, type=Path)
        sub.add_argument("--calibration-sha256", required=True)
        sub.add_argument("--target-sha256", required=True)
        if command == "score":
            sub.add_argument("--published", required=True)
            sub.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.action == "demo":
        from .demo import demo

        report = demo(args.directory)
        print(
            "Fixture only. Complete decisions by task",
            [(t["task"], t["complete_cases"]) for t in report["tasks"]],
        )
        print("No measurements or device authorization.")
        return
    params = (
        args.training,
        args.target,
        args.calibration_sha256,
        args.target_sha256,
        args.seal,
    )
    if args.action == "freeze":
        print(freeze(*params))
    else:
        report = replay(*params, args.published)
        with args.out.open("xb") as f:
            f.write(encode(report))
        print(report["evidence"], "requires independent review")


if __name__ == "__main__":
    main()
