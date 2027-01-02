"""Layout-informed reference for the partial-product transfer.

Keep this module independent of the prior. It accepts only circuit contexts and
numerical settings, emits all choices and never receives estimated energies.
"""

import argparse
import json
from itertools import pairwise, product
from pathlib import Path

from ..geometry import layout_library, layouts
from ..inputs import check, digest, inputs
from ..spice import integral, solve, trace, verify_meter
from ..switches import evaluate_instances, logic_tables

CORNERS = {"tt": ("1.80", 25), "ss": ("1.65", 85), "ff": ("1.90", -20)}
SETTINGS = {"trap": ("trap", "2e-5", "1"), "gear": ("gear", "8e-6", "0.5")}
MASKS = ("00", "01", "10", "11")
CASES = (
    (0, 0),
    (0, 720),
    (720, 0),
    (720, 720),
    (0, 180),
    (180, 0),
    (180, 180),
    (0, 90),
    (90, 0),
    (90, 90),
)
TOPOLOGIES = {
    "sum": (
        ("g", "and2", "ab"),
        ("p", "or2", "ab"),
        ("j", "and3", "puv"),
        ("y", "or2", "gj"),
    ),
    "product": (
        ("g", "and2", "ab"),
        ("p", "or2", "ab"),
        ("j", "a21o", "uvg"),
        ("y", "and2", "pj"),
    ),
    "majority": (("w", "and2", "uv"), ("y", "maj3", "abw")),
}
CELLS = {"buf_2", "inv_1", "and2_1", "or2_1", "and3_1", "a21o_1", "maj3_1"}
BOUNDS = (1e-9, 7.8e-9)


def prepare(corner):
    files = inputs() | inputs(extra=True)
    drawings = layouts()
    check(all(k in drawings for k in CELLS), "Missing geometry")
    return layout_library(files, {n: drawings[n] for n in sorted(CELLS)}, corner=corner)


def surface(corner, method, uv, ta, tb, devices):
    check((ta, tb) in CASES and uv in MASKS, "Unknown mask or slot")
    voltage, temp = CORNERS[corner]
    scheme, rel, step = SETTINGS[method]
    lines = ["Differential carry experiment with isolated pad loads", devices]
    for k, value in zip("uv", uv, strict=True):
        lines.append(f"v{k} {k} 0 " + (voltage if value == "1" else "0"))
    for node, i, j, delta in (("a", 0, voltage, ta), ("b", voltage, 0, tb)):
        lines.append(
            f"vin{node} in{node} 0 pwl(0 {i} {2000 + delta}p {i} {2100 + delta}p {j} 5000p {j} 5100p {i} 8000p {i})"
        )
    saves = ["v(ina)", "v(inb)", "v(u)", "v(v)"]
    supplies = []

    def link(tag, ohms, half):
        lines.extend(
            [
                f"c{tag}near d{tag} 0 {half}f",
                f"r{tag} d{tag} n{tag} {ohms}",
                f"c{tag}far n{tag} 0 {half}f",
            ]
        )
        saves.append(f"v(n{tag})")

    def cell(tag, gate, signal, rail, target):
        lines.append(
            f"x{tag} {signal} 0 0 {rail} {rail} {target} sky130_fd_sc_hd__{gate}"
        )

    for entry, steps in TOPOLOGIES.items():
        for meter in ("source", "core", "load"):
            k = meter + entry
            supplies.append(k)
            lines.append(f"v{k} {k} 0 {voltage}")
            saves.append(f"i(v{k})")
        wires = {"u": "u", "v": "v"}
        for name in "ab":
            k = entry + name
            cell(k, "buf_2", "in" + name, "source" + entry, "d" + k)
            link(k, 70, "2")
            wires[name] = "n" + k
        for node, part, args in steps:
            k = entry + node
            cell(
                k,
                part + "_1",
                " ".join(wires[c] for c in args),
                "core" + entry,
                "d" + k,
            )
            if node == "y":
                link(k, 80, "2.5")
            else:
                link(k, 90, "1.5")
            wires[node] = "n" + k
        if "g" in wires:
            lines.append(f"c{entry}mutual {wires['g']} {wires['p']} 0.20f")
        for tail in "12":
            k = entry + "r" + tail
            cell(k, "inv_1", wires["y"], "load" + entry, k)
            lines.append(f"c{k} {k} 0 3f")
            saves.append(f"v({k})")
    lines.extend(
        [
            f".temp {temp}",
            f".option reltol={rel} vntol=1e-7 abstol=1e-14 method={scheme} maxord=2",
            ".control",
            "set noaskquit",
            "set filetype=binary",
            "set numdgt=13",
            f"tran {step}p 8000p 0 {step}p",
        ]
    )
    for tag in supplies:
        lines.append(f"meas tran q_{tag} integ i(v{tag}) from=1000p to=7800p")
    lines += [
        "write run.raw " + " ".join(saves),
        "echo SV_COMPLETE",
        "quit",
        ".endc",
        ".end",
        "",
    ]
    check(len(set(saves)) == len(saves) and len(supplies) == 9, "Reference signals")
    return "\n".join(lines), saves


def connectivity(deck, tables):
    for a, b, u, v in product([0, 1], repeat=4):
        nodes = evaluate_instances(deck, tables, {"ina": a, "inb": b, "u": u, "v": v})
        bit = (a + b + u * v) // 2
        for name in TOPOLOGIES:
            check(nodes[f"n{name}y"] == bit, "Wrong carry output")
            check(
                all(nodes[f"{name}r{tail}"] == 1 - bit for tail in "12"),
                "Wrong receiver",
            )


def verify_values(time, samples, expected, tag):
    before, middle, after = expected
    for low, high, value in [
        (1.0, 1.85, before),
        (4.5, 4.94, middle),
        (7.4, 7.8, after),
    ]:
        segment = [v for t, v in zip(time, samples) if low * 1e-9 <= t <= high * 1e-9]
        check(
            len(segment) >= 300 and max(abs(v - value) for v in segment) < 0.005,
            ("Unsettled node", tag, low, value, min(segment), max(segment)),
        )


def evaluate(data, log, corner, method, uv, ta, tb):
    v = float(CORNERS[corner][0])
    t = data["time"]
    check(
        abs(t[-1] - 8e-9) < 1e-18
        and max(b - a for a, b in pairwise(t))
        <= float(SETTINGS[method][2]) * 1.0001e-12,
        "Incomplete trace",
    )
    for key, reverse, dt in (("a", False, ta), ("b", True, tb)):
        for when, value in zip(t, data[f"v(in{key})"]):
            ns = when * 1e9
            ratio = min(1, max(0, 10 * (ns - 2 - dt / 1000)), max(0, 10 * (5.1 - ns)))
            check(
                abs(value / v - (1 - ratio if reverse else ratio)) < 1e-7, "Input ramp"
            )
    for tag, bit in zip("uv", uv, strict=True):
        check(
            max(abs(w / v - int(bit)) for w in data[f"v({tag})"]) < 1e-9,
            "Static control",
        )
    h = int(uv == "11")
    results = {}
    for choice in TOPOLOGIES:
        want = {"y": (h, h, h), "a": (0, 1, 0), "b": (1, 0, 1)}
        if choice != "majority":
            want.update(g=(0, 0, 0), p=(1, 1, 1), j=(h, h, h))
        else:
            want["w"] = (h, h, h)
        swings = {}
        for key, logic in want.items():
            net = f"v(n{choice}{key})"
            wave = [x / v for x in data[net]]
            verify_values(t, wave, logic, net)
            if key not in ("a", "b"):
                excursion = max(
                    (logic[0] - x if logic[0] else x)
                    for u, x in zip(t, wave)
                    if 1.9e-9 <= u <= 4.5e-9
                )
                swings[key] = round(1e6 * excursion)
        for k in "12":
            net = f"v({choice}r{k})"
            verify_values(t, [x / v for x in data[net]], (1 - h,) * 3, net)
        readings = {}
        for part in ("source", "core", "load"):
            meter = part + choice
            estimate = -v * 1e15 * integral(t, data[f"i(v{meter})"], *BOUNDS)
            # A receiver with no transition can have a very small signed integral.
            # Require 2 aJ absolute or 0.2% relative agreement for every rail.
            secondary = verify_meter(
                log, meter, estimate, v, tolerance=0.002, minimum=0.002
            )
            readings[part] = [round(1000 * x, 5) for x in (estimate, secondary)]
        check(
            all(x > 0 for k in ("source", "core") for x in readings[k]),
            "Nonpositive active work",
        )
        results[choice] = {"supply_aJ": readings, "excursion_ppm": swings}
    return results


def spec_id(corner, method, uv, ta, tb):
    return f"{corner}-{method}-{uv}-{ta}-{tb}"


def run_job(out, corner, method, uv, ta, tb, lib):
    name = spec_id(corner, method, uv, ta, tb)
    target = out / (name + ".json")
    deck, signals = surface(corner, method, uv, ta, tb, lib)
    h = digest(deck.encode())
    if target.exists():
        prior = json.loads(target.read_text())
        check(
            prior["identity"] == name
            and prior["deck_sha256"] == h
            and set(prior["readings"]) == set(TOPOLOGIES),
            "Stale reference",
        )
        print("present", name, flush=True)
        return
    log, raw, version = solve(deck, timeout=1800)
    data, trace_id = trace(raw, signals, log)
    readings = evaluate(data, log, corner, method, uv, ta, tb)
    doc = {
        "identity": name,
        "deck_sha256": h,
        "data_sha256": trace_id,
        "points": len(data["time"]),
        "ngspice": version,
        "readings": readings,
    }
    with target.open("x") as fp:
        json.dump(doc, fp, sort_keys=True, indent=2, allow_nan=False)
        fp.write("\n")
    print(name, version, doc["points"], "steps", flush=True)


def plan_only():
    tables = logic_tables(inputs())
    result = {}
    for corner in CORNERS:
        devices = prepare(corner)
        deck, saved = surface(corner, "trap", "10", 180, 0, devices)
        connectivity(deck, tables)
        check(
            deck.count(" 0 0 source") == 6 and deck.count(" 0 0 load") == 6,
            "Driver inventory",
        )
        check(
            deck.count(" 0.20f\n") == 2 and deck.count(" 80\n") == 3, "Wire inventory"
        )
        for method, uv, slots in product(SETTINGS, MASKS, CASES):
            a, b = slots
            raw, signals = surface(corner, method, uv, a, b, devices)
            check(signals == saved, "Changed observables")
            result[spec_id(corner, method, uv, a, b)] = digest(raw.encode())
    check(len(result) == len(set(result.values())) == 240, "Independent deck inventory")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--plan",
        action="store_true",
        help="Check topology and list deck identities without simulation",
    )
    p.add_argument("--out", type=Path)
    p.add_argument("--corner", choices=tuple(CORNERS), default="tt")
    p.add_argument("--method", choices=tuple(SETTINGS))
    p.add_argument("--mask", choices=MASKS)
    args = p.parse_args()
    if args.plan:
        plan = plan_only()
        print(
            len(plan),
            "distinct decks,",
            digest(json.dumps(plan, sort_keys=True).encode()),
        )
    else:
        if not args.out:
            p.error("Specify --out or --plan")
        args.out.mkdir(parents=True, exist_ok=True)
        lib = prepare(args.corner)
        for method, uv, (a, b) in product(
            [args.method] if args.method else SETTINGS,
            [args.mask] if args.mask else MASKS,
            CASES,
        ):
            run_job(args.out, args.corner, method, uv, a, b, lib)
