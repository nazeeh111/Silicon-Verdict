"""Compare a calibration budget, protect named cases or verify a certificate."""

import argparse
import importlib.resources
import json
import sys
from pathlib import Path

from . import certificate, cohort, reserve


def embedded(name):
    return importlib.resources.files(__package__).joinpath(name).read_bytes()


def demo(export=None):
    files = {k: embedded("example/" + k) for k in sorted(reserve.INVENTORY)}
    names = embedded("fourteen.txt")
    cases = names.decode().splitlines()
    data = reserve.panel(files)
    saved = json.loads(embedded("named.json"), object_pairs_hook=reserve.unique)
    print("Routed adder model · same 14 cases · 0 measurements · HOLD")
    print("The roster was selected retrospectively from the 29 eligible cases.")
    for budget in (23, 24, 25, 26):
        expected = saved[str(budget)]
        doc = cohort.tolerance(data, cases, budget)
        reserve.check(reserve.packed(doc) == reserve.packed(expected), "changed proof")
        width = certificate.verify_tolerance(files, expected, cases, budget)
        left = "no supported loss" if width is None else reserve.ps(width) + " ps"
        blocked = doc["first_failure"].get("minimum")
        fail = "no budget suffices" if blocked is None else f"need {blocked} settings"
        print(f"{budget} settings · {left} · at the first failing width, {fail}")
    if export is not None:
        export.mkdir(mode=0o700)
        plan = export / "original"
        plan.mkdir(mode=0o700)
        for k, b in [
            *((plan / n, v) for n, v in files.items()),
            (export / "fourteen.txt", names),
            (export / "explore.html", embedded("explore.html")),
        ]:
            with k.open("xb") as output:
                output.write(b)
            reserve.check(k.read_bytes() == b, "saved example differs")
        print("Example report, case list and offline explorer saved in", export)


def main():
    actions = {
        "compare": reserve.main,
        "protect": cohort.main,
        "verify": certificate.main,
    }
    if len(sys.argv) > 1 and sys.argv[1] in actions:
        key = sys.argv.pop(1)
        sys.argv[0] = "reserve " + key
        actions[key]()
        return
    cmd = argparse.ArgumentParser(
        prog="reserve",
        description=__doc__,
        epilog="Use compare --help, protect --help or verify --help for each command. No network or equipment interface.",
    )
    cmd.add_argument("command", choices=["demo", *actions], nargs="?", default="demo")
    cmd.add_argument(
        "--export",
        type=Path,
        help="save a verified example and viewer in a new directory",
    )
    args = cmd.parse_args()
    try:
        reserve.check(args.command == "demo", "put the command first")
        demo(args.export)
    except (OSError, ValueError) as exc:
        cmd.error(str(exc))


if __name__ == "__main__":
    main()
