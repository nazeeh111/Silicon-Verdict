"""Compare reporting protocols for a finite, fixed decision. No device access."""

import argparse
import json
import sys
from fractions import Fraction as Q

from . import check, data, guard, meter, panel, read_meter, solver


def verify(p, d, ppm, lost):
    if d["format"] == "readings-1":
        return read_meter.verify(p, d, ppm, lost)
    data.require(ppm is None and lost == 0, "reading limits require a readings proof")
    return guard.verify(p, d) if d["format"] == "reserve-1" else check.verify(p, d)


def walk(p, d, answers):
    node = d["strategy"]
    for bit in answers:
        data.require(
            bit in "LR" and "branches" in node,
            "use L or R only on a requested comparison",
        )
        node = node["branches"][int(bit == "R")]
        data.require(node is not None, "these answers contradict the model")
    if "choose" in node:
        return "Choose " + p["names"][node["choose"]]
    i, j, a, b, w, c = p["tests"][node["test"]]
    return f"Test {node['test']} · {b} × {p['names'][i]} (L) against {a} × {p['names'][j]} (R) · error {w} ppm · cost {c}"


def display(p, d, answers="", ppm=None, lost=0):
    cost = verify(p, d, ppm, lost)
    if d["format"] == "reserve-1":
        return (
            "Two tests with credible forecasts · worst excess ≤ "
            + str(meter.ceiling(Q(d["ratio"]) ** 2))
            + " ppm\nThree tests without cost forecasts · worst excess ≤ "
            + str(meter.ceiling(Q(d["fallback"]) ** 2))
            + " ppm\n  "
            + guard.follow(p, d, answers)
        )
    if d["format"] == "readings-1":
        data.require(not answers, "use read with a JSON object of readings")
        detail = (
            "Buy tests "
            + str(d["tests"])
            + " · retain "
            + str([p["names"][i] for i in d["read"]])
            + " · lost channels allowed "
            + str(d["lost"])
        )
        limit = d["upper_ppm"]
    else:
        detail = walk(p, d, answers)
        limit = meter.ceiling(Q(d["ratio"]) ** 2)
    return f"{d['format']} · worst excess ≤ {limit:,} ppm · maximum effort {cost}\n  {detail}"


def parse(argv):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = cli.add_subparsers(required=True, dest="mode")

    def add(name, desc):
        return sub.add_parser(name, help=desc, allow_abbrev=False)

    a = add("example", "extract one real routed case into a new file")
    a.add_argument("out")
    a.add_argument("--case", default="reserve-17-29")
    a.add_argument(
        "--coupling", choices=["shared", "one-free", "separate"], default="separate"
    )
    a = add("import", "convert a complete wire-1 route file to a comparison model")
    a.add_argument("wire")
    a.add_argument("out")
    a.add_argument(
        "--coupling", choices=["shared", "one-free", "separate"], required=True
    )
    for item in ("import", "example"):
        a = sub.choices[item]
        a.add_argument("--budget", type=int, default=2)
        a.add_argument(
            "--error", type=int, default=1000, help="comparison dead band, ppm"
        )
    a = add("plan", "optimize and write a new proof")
    a.add_argument("model")
    a.add_argument("protocol", choices=["adaptive", "fixed", "readings", "reserve"])
    a.add_argument("out")
    a.add_argument("--ppm", type=int, help="factor error on each retained reading, ppm")
    a.add_argument("--lost", type=int, default=0)
    a = add(
        "verify", "verify a proof and optionally follow a sequence, e.g. --answers RL"
    )
    a.add_argument("model")
    a.add_argument("proof")
    a.add_argument(
        "--ppm",
        type=int,
        help="expected retained-reading error, required for readings proofs",
    )
    a.add_argument("--lost", type=int, default=0)
    a.add_argument("--answers", default="")
    a = add("read", "choose using archived upper readings, in the model units")
    a.add_argument("model")
    a.add_argument("proof")
    a.add_argument(
        "--ppm",
        type=int,
        help="expected retained-reading error, required for readings proofs",
    )
    a.add_argument("--lost", type=int, default=0)
    a.add_argument(
        "values", help="JSON object keyed by name, integer or quoted decimal"
    )
    add("demo", "replay the 17–29 case and compare the three reporting protocols")
    add("list", "list routed case identifiers")
    a = add(
        "relative",
        "interpret partial readings with unknown common gain, conditional only",
    )
    a.add_argument("model")
    a.add_argument("values")
    a.add_argument("--ppm", type=int, required=True)
    a = add(
        "diagnose", "find minimum conflicting readings, allowing unknown common gain"
    )
    a.add_argument("model")
    a.add_argument("values")
    a.add_argument("--ppm", type=int, required=True)
    sub.choices["read"].add_argument(
        "--calibrated",
        action="store_true",
        required=True,
        help="values use the model units, with verified absolute gain",
    )
    return cli.parse_args(argv)


def examples():
    if __loader__ and hasattr(__loader__, "archive"):
        return json.loads(__loader__.get_data("duel/cases.json"))
    return dict(data.routes())


def main(argv=None):
    opt = parse(argv)
    if opt.mode == "list":
        print(*sorted(examples()), sep="\n")
        return
    if opt.mode in ("example", "demo", "import"):
        w = (
            data.load(opt.wire)
            if opt.mode == "import"
            else examples()[getattr(opt, "case", "reserve-17-29")]
        )
        p = data.from_wire(w, getattr(opt, "budget", 2), getattr(opt, "error", 1000))
        p["coupling"] = getattr(opt, "coupling", "separate")
        if opt.mode != "demo":
            data.save(opt.out, p)
            print("Model", data.digest(p))
            return
        print("17–29 · separate wire scales · modeled comparisons only")
        s = solver.Solver(p)
        for d in (
            panel.panel(s),
            s.proof(),
            meter.plan(p, 1000),
            meter.plan(p, 1000, 1),
        ):
            print(display(p, d, ppm=d.get("ppm"), lost=d.get("lost", 0)))
        return
    p = data.validate(data.load(opt.model))
    if opt.mode == "plan":
        if opt.protocol == "readings":
            data.require(opt.ppm is not None, "set --ppm for the retained readings")
            d = meter.plan(p, opt.ppm, opt.lost)
        else:
            data.require(
                opt.ppm is None and opt.lost == 0,
                "binary comparisons use individual test margins and no lost answers",
            )
            s = solver.Solver(p)
            d = (
                guard.plan(p)
                if opt.protocol == "reserve"
                else panel.panel(s)
                if opt.protocol == "fixed"
                else s.proof()
            )
        message = display(p, d, ppm=opt.ppm, lost=opt.lost)
        data.save(opt.out, d)
        print(message)
    elif opt.mode == "verify":
        print(display(p, data.load(opt.proof), opt.answers, opt.ppm, opt.lost))
    elif opt.mode == "diagnose":
        from .diagnose import analyze

        response = analyze(p, data.load(opt.values), opt.ppm)
        print(json.dumps(response, indent=2))
        if response["result"] == "HOLD":
            raise SystemExit(2)
    elif opt.mode == "relative":
        from .relative import interpret

        print(json.dumps(interpret(p, opt.ppm, data.load(opt.values)), indent=2))
    else:
        d = data.load(opt.proof)
        print(
            json.dumps(
                meter.choose(p, d, data.load(opt.values), opt.ppm, opt.lost), indent=2
            )
        )


def run():
    try:
        main()
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        ArithmeticError,
        IndexError,
        RecursionError,
    ) as error:
        sys.exit("HOLD · " + str(error))


if __name__ == "__main__":
    run()
