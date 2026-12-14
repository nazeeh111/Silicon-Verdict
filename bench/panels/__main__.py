"""Compile or audit the stopped readout. No device commands execute here."""

import argparse
from collections import Counter
from pathlib import Path

from ..model import dumps, loads, sha
from . import archive, compressed, fixture, model, plan


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    actions = ap.add_subparsers(dest="action", required=True)
    menu = actions.add_parser("menu", help="List checks for one layout")
    example = actions.add_parser(
        "exercise", help="Produce a synthetic recording in a new directory"
    )
    for p in (menu, example):
        p.add_argument("layout", choices=plan.catalog.MODES)
        p.add_argument(
            "--suite",
            choices=compressed.MODES,
            help="Share all identical commands in this multiplier suite",
        )
    example.add_argument("dest", type=Path)
    example.add_argument("--all", action="store_true", help="Rehearse the full menu")
    example.add_argument("--timing-only", action="store_true")
    build = actions.add_parser("bind", help="Write a plan and print its SHA-256")
    build.add_argument("settings", type=Path)
    build.add_argument("procedure", type=Path)
    build.add_argument("out", type=Path)
    build.add_argument(
        "--integration",
        type=Path,
        help="Post-integration declaration. Omit for synthetic fixtures",
    )
    compile_cmd = actions.add_parser("compile", help="Write a passive action list")
    replay = actions.add_parser(
        "replay", help="Replay a capture against independent plan and recording hashes"
    )
    for p in (compile_cmd, replay):
        p.add_argument("plan", type=Path)
        p.add_argument("procedure", type=Path)
        p.add_argument("pin")
    replay.add_argument("root", type=Path)
    replay.add_argument("end")
    args = ap.parse_args()
    if args.action == "menu":
        print(dumps(plan.menu_for(args.layout, args.suite)))
    elif args.action == "exercise":
        tags = (
            sorted(plan.menu_for(args.layout, args.suite)["vectors"])
            if args.all
            else None
        )
        report = fixture.exercise(
            args.dest, args.layout, not args.timing_only, tags, args.suite
        )
        print(
            dumps(
                {
                    "source": report["source"],
                    "events": len(report["events"]),
                    "outcomes": Counter(
                        r["status"] for r in report["summary"].values()
                    ),
                    "final_digest": report["final_digest"],
                }
            )
        )
    elif args.action == "bind":
        integration = loads(args.integration.read_bytes()) if args.integration else None
        f = plan.build(
            loads(args.settings.read_bytes()), args.procedure.read_bytes(), integration
        )
        with args.out.open("xb") as stream:
            stream.write(archive.line(f))
        print(sha(args.out))
    elif args.action == "compile":
        f = plan.resolve(args.plan, args.procedure, args.pin)
        for row in model.commands(f, args.pin):
            print(dumps(row))
    else:
        print(
            dumps(
                archive.replay(args.plan, args.procedure, args.pin, args.root, args.end)
            )
        )


if __name__ == "__main__":
    main()
