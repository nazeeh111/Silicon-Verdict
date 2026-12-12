"""Retain all outcomes on the first hardening. Never search an ineligible layout."""

import argparse
import json

from characterization.library import verify
from manufacturing.records import compare, digest, formatted, require
from .evidence import inputs, record
from .paths import Network
from .proof import harness, prove, FAULTS
from .stage import BASE, OUT


def recreate(fetch, formal):
    primary = record("first", fetch)
    repeat = record("first-repeat", fetch)
    a, b = [item[0] for item in (primary, repeat)]
    require(
        a["run"] != b["run"]
        and not a["electrically_eligible"]
        and not b["electrically_eligible"],
        "ineligible repeat check",
    )
    checked = []
    for pin in ("first", "first-repeat"):
        _, meta, files, _ = inputs(pin)
        checked.append((meta, files))
    comparison = compare(
        checked, gate_count=8320, gate_trials=260, expected_fanout_faults=1
    )
    require(
        a["netlist"] == b["netlist"] and primary[1] == repeat[1],
        "different logic on rerun",
    )
    net = primary[1]
    if formal:
        verify()
        proof = prove(net.decode(), OUT / "first/sat")
    else:
        proof = json.loads((BASE / "first.json").read_bytes())["proof"]
    require(
        proof["arbitrary_prior_bits"] == 124
        and proof["faults_rejected"] == list(FAULTS)
        and proof["layout_netlist"] == digest(net)
        and proof["harness"] == digest(harness(net.decode()).encode())
        and proof["next_state"] == proof["outputs_and_control"] == "proved",
        "missing proof",
    )
    graph = Network(net).overlap()
    return dict(
        builds=[a, b],
        reproduction=comparison,
        proof=proof,
        overlap=graph,
        timing_eligible=False,
        submission_approved=False,
        device_observations=0,
    )


def verify_compact():
    report = json.loads((BASE / "first.json").read_bytes())
    require(
        report["timing_eligible"] is False
        and report["submission_approved"] is False
        and report["device_observations"] == 0
        and len(report["builds"]) == 2,
        "wrong exclusion type",
    )
    for name, b in zip(("first", "first-repeat"), report["builds"], strict=True):
        require(
            b["electrically_eligible"] is False
            and b["exclusion"]["classification"] == "clock_fanout"
            and len(b["exclusion"]["observed"]) == 3
            and all(
                row.split() == ["clkbuf_0_clk/X", "8", "16", "-8", "(VIOLATED)"]
                for row in b["exclusion"]["observed"]
            ),
            "unexpected fanout exception",
        )
        require(
            b["run_receipt"]
            == json.loads((BASE / "input" / (name + ".json")).read_bytes())
            and b["netlist"] == report["proof"]["layout_netlist"],
            "unknown layout",
        )
    r = report["reproduction"]
    require(
        r["exact_files"] > 0
        and r["total_files"] == r["exact_files"] + len(r["metadata_differences"]),
        "missing repeat",
    )
    print(
        "Excluded one-tile attempt",
        r["exact_files"],
        "/",
        r["total_files"],
        "exact files. Clock fanout 16 exceeds 8 at three corners.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--formal", action="store_true")
    p.add_argument("--save", action="store_true")
    args = p.parse_args()
    if args.fetch or args.raw or args.formal or args.save:
        f = BASE / "first.json"
        data = formatted(recreate(args.fetch, args.formal))
        if args.save:
            require(args.formal, "save requires full proof")
            with f.open("xb") as out:
                out.write(data)
        require(data == f.read_bytes(), "changed implementation or verdict")
    verify_compact()
