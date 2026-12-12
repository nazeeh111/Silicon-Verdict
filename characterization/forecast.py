"""Derive a frozen engineering comparison from the archived STA reports.

No test plan, physical calibration or authorization to drive a device is supplied.
"""

import argparse
import csv
from hashlib import sha256
import json
import math
import re
import sys
from pathlib import Path
from itertools import combinations

from library import ROOT, HERE, FIVE
from guard import strict
from receipts import validate, hashfile
from shuttle import validate as checked_registers, TOP, FILES, SHUTTLE
from opensta import censor
from transitions import Circuit, responses
from portability import compare_pairs
from designs import render
from chip import mapping

sys.path.insert(1, str(ROOT))
from bench.model import check_plan
from bench.study import validate_freeze

EVIDENCE = HERE / "results"
CANDIDATES = range(2, 14)
BLOCKS = ((2, 3, 4), (7, 6, 5), (8, 9, 10), (13, 12, 11))
DEFECTS = {"clkload" + str(n) + "/X" for n in range(7)}


def checks(folder, labels):
    archived = strict((folder / "summary.json").read_text())
    if (
        archived["census"] != 392
        or len(labels) != 392
        or archived["signoff"] is not False
        or archived["corner"] != folder.name
        or archived["layout"] != folder.parent.name
    ):
        raise ValueError("invalid timing domain or coverage")
    full = {reg + "/D" for reg in labels}
    groups = {}
    worst = {}
    for kind in ("max", "min"):
        raw = strict((folder / f"reg_{kind}.json").read_text())["checks"]
        if len(raw) != len(full) or {r["endpoint"] for r in raw} != full:
            raise ValueError("endpoint census")
        for r in raw:
            e = r["endpoint"][:-2]
            g = labels[e]
            if (
                r["type"] != "check"
                or r["path_type"] != kind
                or not r["startpoint"].endswith("/Q")
                or r["source_path"][-1]["pin"] != r["endpoint"]
                or r["source_path"][0]["pin"] != r["startpoint"]
                or r["target_clock_path"][-1]["pin"] != e + "/CLK"
                or r["source_clock_path"][-1]["pin"] != r["startpoint"][:-2] + "/CLK"
                or r["source_clock_edge"] != r["target_clock_edge"]
            ):
                raise ValueError("invalid path identity")
            if (
                g.startswith("capture_")
                and labels[r["startpoint"][:-2]] != "launch_" + g[-2:]
            ):
                raise ValueError("foreign launch")
            slack = 1e12 * r["slack"]
            if not math.isfinite(slack):
                raise ValueError("nonfinite slack")
            value = 20000 - slack if kind == "max" else slack
            scores = groups.setdefault(g, {})
            if kind not in scores or (
                value > scores[kind] if kind == "max" else value < scores[kind]
            ):
                scores[kind] = value
                if kind == "max":
                    worst[g] = r
    table = {k: {t: round(v, 3) for t, v in g.items()} for k, g in groups.items()}
    if table != archived["reg_paths_ps"]:
        raise ValueError("register timing mismatch")
    for name, h in archived["diagnostics"].items():
        if hashfile(folder / (name + ".rpt")) != h:
            raise ValueError("stale diagnostic")
    ann = (folder / "annotation.rpt").read_text().strip().splitlines()
    count = set(t.strip() for t in ann[1:-1])
    if (
        ann[-1] != "Found 0 partially unannotated drivers."
        or ann[0] != f"Found {len(count)} unannotated drivers."
    ):
        raise ValueError("missing annotation coverage")
    if count != (DEFECTS if folder.parent.name == "shuttle" else set()):
        raise ValueError("unknown unannotated net")
    pulse = (folder / "pulse.rpt").read_text()
    (ps,) = re.findall(r"^\s*(-?[\d.]+)\s+slack \((?:MET|VIOLATED)\)", pulse, re.M)
    width = round(float(ps) * 1000, 3)
    limits = (folder / "limits.rpt").read_text()
    violations = limits.count("(VIOLATED)")
    hold = min(r["min"] for r in table.values())
    left = archived["constrained_worst_ps"]
    clean = (
        not limits.strip()
        and not (folder / "setup.rpt").read_text().strip()
        and left["min"] >= 0
        and left["max"] <= 20000
    )
    refs = [
        k
        for k in table
        if not k.startswith("capture_")
        or k in ("capture_00", "capture_01", "capture_14")
    ]
    control = max(refs, key=lambda k: table[k]["max"])
    threshold = table[control]["max"]
    if control != archived["slowest_reference"] or hold != archived["min_hold_ps"]:
        raise ValueError("incorrect control bound")
    periods = {str(i): table[f"capture_{i:02d}"]["max"] for i in CANDIDATES}
    reasons = {i: censor(v, threshold, hold, width, clean) for i, v in periods.items()}
    metrics = dict(
        periods_ps=periods,
        control=control,
        control_ps=threshold,
        hold_ps=hold,
        constrained_worst_ps=left,
        minimum_pulse_slack_at_20ns_ps=width,
        dangling_load_outputs=len(count),
        limit_violations=violations,
        static_screen_reasons={k: r for k, r in reasons.items() if r},
        tested=False,
    )
    return metrics, worst


def features(path, net):
    """Q through D, excluding clock buffers. Delay fraction uses CLK->Q through D."""
    source = path["source_path"]
    launch = path["source_clock_path"][-1]["arrival"]
    capture = path["target_clock_path"][-1]["arrival"]
    if len(source) % 2:
        raise ValueError("path parity")
    total = source[-1]["arrival"] - launch
    wire = 0.0
    fanout = 0
    for a, b in zip(source[::2], source[1::2], strict=True):
        if (
            net.source(*b["pin"].split("/")) != a["pin"].replace("/", ".")
            or a["net"] != b["net"]
        ):
            raise ValueError("path disagreement")
        wire += b["arrival"] - a["arrival"]
        fanout = max(fanout, net.uses[a["net"]])
    if not 0 <= wire <= total or fanout <= 0:
        raise ValueError("invalid path components")
    return dict(
        logic_stages=len(source) // 2 - 1,
        wire_fraction=round(wire / total, 9),
        fanout=fanout,
        clock_skew_ps=round((capture - launch) * 1e12, 3),
    )


def contrasts(a, b):
    return compare_pairs(
        [
            [[float(s[str(j)]) for j in pair] for s in (a, b)]
            for block in BLOCKS
            for pair in combinations(block, 2)
        ]
    )


def forecast():
    validate("first")
    folder = validate("sta") / "timing"
    regs = checked_registers()
    source = SHUTTLE / "submission" / (TOP + ".v")
    net = Circuit(source)
    if {n + "/X" for n in net.out if n.startswith("clkload")} != DEFECTS:
        raise ValueError("unexpected load buffers")
    report = {}
    predicted = {}
    for label in ("shuttle", "paired", "swapped"):
        d = folder / "opensta" / label
        labels = strict((d / "registers.json").read_text())
        if label == "shuttle" and labels != regs:
            raise ValueError("mislabeled state")
        results = report[label] = {}
        for corner in ("tt", "ff", "ss"):
            results[corner], paths = checks(d / corner, labels)
            if label == "shuttle" and corner == "tt":
                predicted = {
                    str(i): features(paths[f"capture_{i:02d}"], net) for i in CANDIDATES
                }
    diff = {}
    for c in ("tt", "ff", "ss"):
        pairs, swap, official = [
            report[k][c]["periods_ps"] for k in ("paired", "swapped", "shuttle")
        ]
        diff[c] = {
            "placement": contrasts(pairs, swap),
            "paired_to_shuttle": contrasts(pairs, official),
        }
        for k, ref in [("paired", pairs), ("swapped", swap)]:
            with (EVIDENCE / (k + "-lanes.csv")).open() as f:
                custom = {
                    r["lane"]: float(r["required_ps"])
                    for r in csv.DictReader(f)
                    if r["corner"] == c
                }
            diff[c][k + "_custom_to_sta"] = contrasts(custom, ref) | {
                "max_abs_ps": round(max(abs(custom[i] - ref[i]) for i in ref), 3)
            }
    simulation = strict((folder / "shuttle-sim/receipt.json").read_text())
    inp = simulation["inputs"]
    if not (
        simulation["domain"] == "shuttle_gate_zero_delay"
        and simulation["hardware"] is False
        and simulation["checks"] == 3605580
        and simulation["trials"] == 65556
        and inp[TOP + ".v"] == hashfile(source)
        and inp["tb.sv"] == hashfile(ROOT / "test/tb.sv")
        and all(
            inp[f] == FIVE["files"]["verilog/" + f]
            for f in ("sg13cmos5l_stdcell.v", "sg13cmos5l_udp.v")
        )
    ):
        raise ValueError("wrong gate simulation record")
    tw = strict((EVIDENCE / "transitions.json").read_text())
    if tw["netlist_sha256"] != hashfile(source) or tw["hardware"] is not False:
        raise ValueError("wrong vector provenance")
    for s in tw["stimuli"]:
        a, b, c, d = s["inputs"]
        if (
            s["primed"] != responses(a, b)
            or s["captured"] != responses(c, d)
            or ((a ^ c).bit_count() + (b ^ d).bit_count() != 1)
        ):
            raise ValueError("incorrect vector")
    names = mapping(strict((ROOT / "data/selection.json").read_text()))
    lane = {str(i): names[i] for i in CANDIDATES}
    task = {k: name.split("_")[0] for k, name in lane.items()}
    designs = {
        k: sha256(render(*v.split("_")).encode()).hexdigest() for k, v in lane.items()
    }
    packet = dict(
        schema="sv-engineering-forecast-v1",
        evidence="extracted_prediction",
        endpoint="two_edge_period",
        process="ihp-sg13cmos5l",
        role="original",
        plan_status="unbound",
        authorized_for_testing=False,
        plans=[],
        gds_sha256=FILES["submission/" + TOP + ".gds"],
        lanes=lane,
        task=task,
        design_sha256=designs,
        periods_ps=report["shuttle"]["tt"]["periods_ps"],
        features=predicted,
        vectors_sha256=hashfile(EVIDENCE / "transitions.json"),
        controls=report["shuttle"]["tt"]["static_screen_reasons"],
    )
    return {
        "evidence": "computational_replay",
        "timing": report,
        "comparisons": diff,
        "simulation": simulation,
    }, packet


def bind(packet, plans, run_id):
    """Bind a predeclared plan only after receipt of real lab approval, outside this code."""
    vectors = [
        r["inputs"]
        for r in strict((EVIDENCE / "transitions.json").read_text())["stimuli"]
    ]
    checks = []
    for file in plans:
        raw = file.read_bytes()
        plan = strict(raw.decode())
        check_plan(plan)
        if plan["vectors"] != vectors:
            raise ValueError("the selected transitions are fixed")
        checks.append(sha256(raw).hexdigest())
    if not checks or len(set(checks)) != len(checks):
        raise ValueError("need distinct plan files")
    frozen = packet | dict(
        schema="sv-physical-v1",
        evidence="asic_prediction",
        run_id=run_id,
        plans=checks,
        plan_status="bound_pending_lab_qualification",
    )
    return validate_freeze(frozen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--plan", type=Path, action="append", help="bind this approved local plan"
    )
    parser.add_argument("--run-id")
    parser.add_argument(
        "--out", type=Path, help="new, local plan-bound prediction file"
    )
    args = parser.parse_args()
    report, packet = forecast()
    for name, data in [("routed.json", report), ("forecast.json", packet)]:
        path = EVIDENCE / name
        if args.write:
            path.write_text(
                json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n"
            )
        elif strict(path.read_text()) != data:
            raise ValueError("published " + name + " differs")
    if args.plan or args.out or args.run_id:
        if args.write or not (args.plan and args.out and args.run_id):
            parser.error(
                "use --plan FILE --run-id ID --out NEW_FILE after checking the frozen inputs"
            )
        result = bind(packet, args.plan, args.run_id)
        with args.out.open("x") as out:
            out.write(json.dumps(result, sort_keys=True, indent=2) + "\n")
        print("plan-bound digest", hashfile(args.out))
    print("Nominal static control screen", packet["controls"])
    print("Typical period comparisons", report["comparisons"]["tt"])


if __name__ == "__main__":
    main()
