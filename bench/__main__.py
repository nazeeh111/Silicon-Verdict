"""Run with python3 -m bench from the checkout root."""

import argparse
import sys
from pathlib import Path

from .archive import collect, inputs
from .fixture import rehearse
from .model import check_bytes, loads, require, schedule, sha
from .reduce import summarize, write_csv
from .rig import Rig


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(required=True, dest="action")
    smoke = commands.add_parser("smoke-check", help="verify one unclocked-readback JSON, no timing")
    smoke.add_argument("file", type=Path)
    demo = commands.add_parser("rehearse", help="run isolated synthetic fixture")
    demo.add_argument("dest", type=Path)
    for action in ("summarize", "energy"):
        cmd = commands.add_parser(action, help="verify an archive and write CSV to stdout")
        cmd.add_argument("run", type=Path)
        cmd.add_argument("--frozen", type=Path, required=True)
    for action in ("check", "capture"):
        cmd = commands.add_parser(action, help="validate lab inputs" if action == "check"
                                  else "ACQUIRE from an authorized lab setup")
        for name in ("plan", "setup", "frozen"):
            cmd.add_argument("--" + name, type=Path, required=True)
        if action == "capture":
            cmd.add_argument("dest", type=Path)
            cmd.add_argument("--port", required=True, help="USB CDC device with serve(tt) waiting")
            cmd.add_argument("--bridge", type=Path, required=True, help="reviewed local instrument adapter")
            cmd.add_argument("--procedure", type=Path, required=True)
            cmd.add_argument("--timeout", type=int, default=120)
            cmd.add_argument("--setup-sha256", required=True, help="precommitted setup SHA-256")
    args = cli.parse_args()
    if args.action == "smoke-check":
        data = loads(args.file.read_bytes())
        require(data.pop("evidence") == "smoke_only", "need smoke output")
        errors, flags = check_bytes(data, data["vector"], data["lane"])
        require(not (errors or flags), f"mismatch lanes {sorted(errors)}, controls {flags}")
        print("Smoke bytes match. No timing or provenance claim.")
    elif args.action == "rehearse":
        rehearse(args.dest)
        print("Fixture only. Verified timing and power CSV files in", args.dest)
    elif args.action in ("summarize", "energy"):
        write_csv(summarize(args.run, args.frozen, energy=args.action == "energy"), sys.stdout)
    else:
        plan, setup = inputs(args.plan, args.setup, args.frozen)
        if args.action == "check":
            print(setup["evidence"], sum(1 for _ in schedule(plan)), "trials")
            print("setup sha256", sha(args.setup))
            return
        require(setup["evidence"] == "asic_silicon", "fixture profiles cannot arm a real bench")
        require(sha(args.setup) == args.setup_sha256, "unrecognized setup")
        require(0 < args.timeout <= 3600, "timeout must be 1..3600 seconds")
        rig = Rig(args.port, args.bridge, args.procedure, args.setup, setup, args.timeout)
        collect(args.dest, args.plan, args.setup, args.frozen, rig)
        rows = summarize(args.dest, args.frozen)
        print("Archive sealed and replayed.", rows[0]["run_sha256"])
        if rows[0]["invalid_trials"]:
            raise ValueError("invalid controls, preserve this run and diagnose")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, EOFError) as exc:
        sys.exit(f"bench stopped: {exc}")
