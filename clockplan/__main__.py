"""Turn timing forecasts into the smallest set of shared clock requests."""

import argparse
import csv
import sys
from importlib.resources import files
from pathlib import Path

from . import sheets
from .records import Grid, Protocol, fs, parse, require


def demo(key):
    resource = files("clockplan").joinpath(key + ".csv")
    if resource.is_file():
        return resource.read_bytes()
    from . import examples

    return examples.encode(
        examples.adder() if key == "adder" else examples.feedback(key)
    )


def save_file(path, raw):
    with path.open("xb") as f:
        f.write(raw)
    require(path.read_bytes() == raw, "file readback failed")


def parser():
    cli = argparse.ArgumentParser(
        prog="clockplan",
        description=__doc__,
        epilog="Only setup predictions. No hardware or network I/O. Use --demo adder --budget 3 for an example.",
    )
    src = cli.add_mutually_exclusive_group(required=True)
    src.add_argument(
        "source", nargs="?", type=Path, help="lane CSV in ps, or - for stdin"
    )
    src.add_argument(
        "--demo",
        choices=("adder", "signed", "binary", "starter"),
        help="archived examples or a small synthetic CSV",
    )
    src.add_argument(
        "--sta-map", type=Path, help="local map of OpenSTA JSON and direction files"
    )
    src.add_argument(
        "--example-map",
        type=Path,
        help="write a synthetic timing example to a new folder and stop",
    )
    action = cli.add_mutually_exclusive_group()
    action.add_argument(
        "--out", type=Path, help="write a new directory with HTML, tables and proof"
    )
    action.add_argument(
        "--verify",
        type=Path,
        help="replay the saved configuration against the supplied source",
    )
    action.add_argument("--export", type=Path, help="save one demo CSV and stop")
    g = cli.add_argument_group(
        "experiment", "Use decimal ps with up to 3 digits after the point."
    )
    g.add_argument("--model-ps", help="error on each threshold (default 25)")
    g.add_argument("--delivery-ps", help="error on each requested clock (default 25)")
    g.add_argument(
        "--rate-gsps",
        type=int,
        help="apply an ideal all-phase bracket reader at this many billion samples per second",
    )
    g.add_argument(
        "--reader-ps",
        help="extra error per reconstructed interval. Required with --rate-gsps",
    )
    g.add_argument(
        "--goal", help="requested share of input weight, for example 1/128 or 0.25"
    )
    g.add_argument("--step-ps", help="programming increment (default 1)")
    g.add_argument("--first-ps", help="first programmable period (default 1)")
    g.add_argument("--last-ps", help="inclusive upper limit (default 1000000000000)")
    g.add_argument(
        "--menu-ps",
        help="comma-separated list of actual settings instead of a regular grid",
    )
    g.add_argument(
        "--keep-ps",
        help="retain these comma-separated settings inside the total budget",
    )
    g.add_argument(
        "--budget",
        type=int,
        help="limit on distinct settings. Default covers every eligible case",
    )
    g.add_argument(
        "--common",
        action="store_true",
        help="use the same request in all runs of each case",
    )
    g.add_argument(
        "--reversal",
        action="store_true",
        help="require opposite winners on two runs (always on for --demo adder)",
    )
    g.add_argument(
        "--setup-only",
        action="store_true",
        help="allow missing hold checks. Negative hold still blocks",
    )
    return cli


def settings(a):
    if a.menu_ps is not None:
        require(a.step_ps is a.first_ps is a.last_ps is None, "choose a menu or a grid")
        grid = Grid.explicit(fs(v.strip()) for v in a.menu_ps.split(","))
    else:
        grid = Grid(
            fs(a.first_ps if a.first_ps is not None else "1"),
            fs(a.last_ps if a.last_ps is not None else "1000000000000"),
            fs(a.step_ps if a.step_ps is not None else "1"),
        )
    require(
        (a.rate_gsps is None) == (a.reader_ps is None),
        "supply --rate-gsps and --reader-ps together",
    )
    return Protocol(
        grid,
        fs(a.model_ps if a.model_ps is not None else "25"),
        fs(a.delivery_ps if a.delivery_ps is not None else "25"),
        a.common,
        a.reversal or a.demo == "adder",
        a.setup_only,
        tuple(sorted(fs(x.strip()) for x in a.keep_ps.split(",")))
        if a.keep_ps is not None
        else (),
        a.rate_gsps,
        0 if a.reader_ps is None else fs(a.reader_ps),
        a.goal,
    )


def run(a):
    options = (
        any(
            v is not None
            for v in (
                a.budget,
                a.rate_gsps,
                a.reader_ps,
                a.goal,
                a.model_ps,
                a.delivery_ps,
                a.menu_ps,
                a.keep_ps,
                a.first_ps,
                a.last_ps,
                a.step_ps,
            )
        )
        or a.common
        or a.reversal
        or a.setup_only
    )
    require(
        not (options and (a.verify or a.export)),
        "export and verification take no new experiment options",
    )
    reports = None
    if a.example_map:
        from .fixture import make_example
        from .opensta import convert, local

        require(
            not (options or a.export or a.out or a.verify), "use --example-map alone"
        )
        table, inputs = make_example()
        ref = convert(table, inputs.__getitem__)
        a.example_map.mkdir(mode=0o700)
        for name, data in {"map.csv": table, **inputs}.items():
            save_file(a.example_map / name, data)
        require(
            ref
            == convert((a.example_map / "map.csv").read_bytes(), local(a.example_map)),
            "different saved fixture",
        )
        print("Synthetic 17-bit example. Use --sta-map", a.example_map / "map.csv")
        return
    if a.demo:
        raw = demo(a.demo)
    elif a.sta_map:
        from .opensta import convert, local

        reports_dir = a.sta_map.parent
        raw, reports = convert(a.sta_map.read_bytes(), local(reports_dir))
        print(
            "Checked",
            len(reports["reports"]),
            "local reports and",
            reports["rows"],
            "map rows",
        )
    else:
        raw = sys.stdin.buffer.read() if str(a.source) == "-" else a.source.read_bytes()
    if a.export:
        require(a.demo, "--export needs --demo")
        parse(raw)
        save_file(a.export, raw)
        print("Saved", a.export)
        return
    if a.verify:
        summary = sheets.readback(a.verify, raw, reports=reports)
        print(
            "Replayed all decisions, checked optimality and verified every output byte."
        )
    else:
        protocol = settings(a)
        if a.out:
            require(
                not a.out.exists() and not a.out.is_symlink(),
                "use a new output directory",
            )
            result = sheets.files(raw, protocol, a.budget, reports=reports)
            a.out.mkdir(mode=0o700)
            for k, data in result.items():
                save_file(a.out / k, data)
            summary = sheets.readback(a.out, raw, result, reports=reports)
            print("Open", a.out / "index.html")
        else:
            summary, _, _ = sheets.generate(raw, protocol, a.budget)
    if a.demo:
        print(
            {
                "starter": "Synthetic worked example",
                "adder": "Routed adder model · stage 108 · typical · reversal required",
                "binary": "Feedback model · Binary and Skew · all corners",
                "signed": "Feedback model · Signed and Direct · all corners",
            }[a.demo]
        )
    print(sheets.printout(summary))
    if summary["unknown_hold_rows"] and not summary["protocol"]["setup_only"]:
        print(
            "Provide hold slacks. For exploratory setup analysis, --setup-only allows missing values."
        )


def main(argv=None):
    cli = parser()
    a = cli.parse_args(argv)
    try:
        run(a)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
