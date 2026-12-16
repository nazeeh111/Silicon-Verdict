"""Offline preparation and replay. No instrument driver is selected by this CLI."""

import argparse
from pathlib import Path

from ..model import dumps, loads, sha
from ..recording import line
from . import capture, catalog, fixture, plan


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("exercise")
    demo.add_argument("mode", choices=catalog.LAYOUTS)
    demo.add_argument("out", type=Path)
    demo.add_argument("--timing-only", action="store_true")
    sub.add_parser("menu")
    basis = sub.add_parser("basis")
    bind = sub.add_parser("bind")
    for cmd in (basis, bind):
        cmd.add_argument("settings", type=Path)
        cmd.add_argument("procedure", type=Path)
    basis.add_argument("integration", type=Path)
    bind.add_argument("output", type=Path)
    bind.add_argument("--integrated", action="store_true")
    replay = sub.add_parser("replay")
    emit = sub.add_parser("compile")
    for cmd in (emit, replay):
        cmd.add_argument("lock", type=Path)
        cmd.add_argument("procedure", type=Path)
        cmd.add_argument("pin")
    replay.add_argument("root", type=Path)
    replay.add_argument("end")
    args = p.parse_args()
    if args.command == "exercise":
        r = fixture.exercise(args.out, args.mode, not args.timing_only)
        print(
            dumps(
                {
                    "source": r["source"],
                    "events": len(r["events"]),
                    "final_digest": r["final_digest"],
                }
            )
        )
    elif args.command == "menu":
        print(dumps(catalog.read()))
    elif args.command in ("basis", "bind"):
        cfg = loads(args.settings.read_bytes())
        procedure = args.procedure.read_bytes()
        if args.command == "basis":
            print(dumps(plan.binding(cfg, procedure, args.integration)))
        else:
            exposure = args.output.parent / "integration" if args.integrated else None
            data = plan.build(cfg, procedure, exposure)
            with args.output.open("xb") as stream:
                stream.write(line(data))
            print(sha(args.output))
    elif args.command == "compile":
        bound = plan.resolve(args.lock, args.procedure, args.pin)
        for event in capture.commands(bound, args.pin):
            print(dumps(event))
    else:
        print(
            dumps(
                capture.replay(args.lock, args.procedure, args.pin, args.root, args.end)
            )
        )


if __name__ == "__main__":
    main()
