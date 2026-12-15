"""Compile a dual-function test or verify an archive. No device I/O."""

import argparse
from collections import Counter
from pathlib import Path

from ..model import dumps, loads, sha
from ..recording import line
from . import catalog, fixture, plan, reader


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    menu = actions.add_parser("menu")
    example = actions.add_parser("exercise", help="Write a new synthetic campaign")
    for cmd in menu, example:
        cmd.add_argument("layout", choices=catalog.LAYOUTS)
        cmd.add_argument("family", choices=catalog.FAMILIES)
    example.add_argument("dest", type=Path)
    example.add_argument("--timing-only", action="store_true")
    example.add_argument(
        "--all", action="store_true", help="Use every registered test for this family"
    )
    header = actions.add_parser(
        "basis", help="Construct the exact basis for an integration declaration"
    )
    bind = actions.add_parser(
        "bind", help="Pin settings, procedure, code, geometry and predictions"
    )
    for cmd in (header, bind):
        cmd.add_argument("settings", type=Path)
    header.add_argument("integration", type=Path)
    bind.add_argument("procedure", type=Path)
    bind.add_argument("out", type=Path)
    bind.add_argument(
        "--integrated",
        action="store_true",
        help="Check the integration directory next to the plan",
    )
    compile_cmd = actions.add_parser("compile", help="Print the passive bus program")
    replay = actions.add_parser(
        "replay", help="Verify a complete archive, then print every result"
    )
    for cmd in (compile_cmd, replay):
        cmd.add_argument("plan", type=Path)
        cmd.add_argument("procedure", type=Path)
        cmd.add_argument("pin")
    replay.add_argument("raw", type=Path)
    replay.add_argument("digest")
    args = cli.parse_args()
    if args.action == "menu":
        items = catalog.read(args.layout)
        items["vectors"] = {
            k: v for k, v in items["vectors"].items() if v["family"] == args.family
        }
        print(dumps(items))
    elif args.action == "exercise":
        result = fixture.exercise(
            args.dest, args.layout, args.family, not args.timing_only, args.all
        )
        print(
            dumps(
                {
                    "source": result["source"],
                    "events": len(result["events"]),
                    "outcomes": Counter(
                        a["status"] for a in result["summary"].values()
                    ),
                    "final_digest": result["final_digest"],
                }
            )
        )
    elif args.action == "basis":
        print(dumps(plan.binding(loads(args.settings.read_bytes()), args.integration)))
    elif args.action == "bind":
        folder = args.out.parent / "integration" if args.integrated else None
        data = plan.build(
            loads(args.settings.read_bytes()), args.procedure.read_bytes(), folder
        )
        with args.out.open("xb") as s:
            s.write(line(data))
        print(sha(args.out))
    elif args.action == "compile":
        f = plan.resolve(args.plan, args.procedure, args.pin)
        for row in reader.commands(f, args.pin):
            print(dumps(row))
    else:
        print(
            dumps(
                reader.replay(
                    args.plan, args.procedure, args.pin, args.raw, args.digest
                )
            )
        )


if __name__ == "__main__":
    main()
