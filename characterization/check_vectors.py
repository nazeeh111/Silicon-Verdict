"""Replay all selected transitions against the archived IHP cells and uncut netlist."""

import argparse
from collections import defaultdict
import hashlib
import json
import re
import subprocess

from guard import strict
from library import HERE, ROOT, CMOS, verify
from shuttle import TOP, SHUTTLE, validate

FOLDER = ROOT / "build/sg13/vector-check"
RESULTS = HERE / "results"


def assignments(netlist):
    """Obtain pin names directly from the submitted-form structural Verilog."""
    table = {}
    for instance, body in re.findall(
        r"^ sg13cmos5l_\w+ (\w+) \(([^;]*)\);", netlist, re.M
    ):
        table[instance] = {
            p: v.strip() for p, v in re.findall(r"\.(\w+)\(([^()]*)\)", body)
        }
    return table


def make_testbench(raw, net):
    pins = assignments(net)
    by_vector = defaultdict(list)
    vectors = [tuple(s["inputs"]) for s in raw["stimuli"]]
    if not vectors or len(set(vectors)) != len(vectors):
        raise ValueError("no unique transitions")
    for lane, r in raw["lanes"].items():
        for c in ("tt", "ss", "ff"):
            for entry in r["witnesses"][c]:
                x, y = entry["start"], entry["stop"]
                if (x ^ y) != (1 << entry["bit"]):
                    raise ValueError("multi-bit launch")
                vector = (x & 255, x >> 8, y & 255, y >> 8)
                if int(lane) == 15:
                    if (x, y) != (6, 7):
                        raise ValueError("wrong counter launch")
                    vector = vectors[0]
                if vector not in vectors:
                    raise ValueError("missing selected stimulus")
                by_vector[vector].append((int(lane), entry))
    if set(by_vector) != set(vectors) or sum(map(len, by_vector.values())) != 96:
        raise ValueError("need both endpoint witnesses in every view and lane")
    # Use the independent, already-tested transaction primitives.
    prefix = (ROOT / "test/tb.sv").read_text().split("  task automatic trial(")[0]
    # An external address change between launch and capture would violate
    # the two-edge experiment. Observe the simulated Q pins hierarchically.
    qpins = {
        p["Q"].lstrip("\\"): "dut." + n + ".Q" for n, p in pins.items() if "Q" in p
    }
    if len(qpins) != 392:
        raise ValueError("register mapping")
    prefix += """reg locked = 0;
wire [7:0] sample_q [0:15];
always @(uio or ui or rst_n or ena)
  if (locked && (uio!==8'hd0 || ui!==0 || rst_n!==1 || ena!==1))
    $fatal(1,"pair bus changed");
"""
    for k in range(16):
        key = "edges" if k == 15 else f"lane_{k}.sampled"
        bits = ",".join(qpins[f"{key}[{j}]"] for j in range(7, -1, -1))
        prefix += f"assign sample_q[{k}] = {{{bits}}};\n"
    body = []
    claims = fixed = 0
    for v in vectors:
        if len(v) != 4 or any(type(b) is not int or b < 0 or b > 255 for b in v):
            raise ValueError("unsafe vector")
        a, b, c, d = v
        body += [
            "tests=tests+1; rst_n=0; rise(0,0,0,0); rst_n=1;",
            f"rise(1,{a},0,0); rise(2,{b},0,0); rise(3,{c},0,0); rise(4,{d},0,0);",
            "rise(5,0,1,0); rise(5,0,1,0);",
            f"for(k=0;k<15;k=k+1) check_byte(k,oracle(k,{a},{b}));",
            "check_byte(15,6); uio=8'hd0; ui=0; #30; locked=1;",
        ]
        switches = {}
        others = set()

        def mark(inst, pin, r):
            if pin not in pins[inst] or r not in (0, 1):
                raise ValueError("pin or polarity")
            full = "dut." + inst + "." + pin
            if switches.setdefault(full, r) != r:
                raise ValueError("contradictory switch")

        for lane, record in by_vector[v]:
            hops = record["hops"]
            start = record["launch"]
            dest = record["capture"]
            final = {"rise": 0, "fall": 1}[record["edge"]]
            e = hops[0][2] if hops else final
            mark(start, "Q", e)
            connection = pins[start]["Q"]
            for gate, p, old, new in hops:
                entry = pins[gate]
                if old != e or entry[p] != connection:
                    raise ValueError("broken path")
                (q,) = [key for key in entry if key in ("X", "Y")]
                mark(gate, p, old)
                mark(gate, q, new)
                others.update("dut." + gate + "." + s for s in entry if s not in (p, q))
                e = new
                connection = entry[q]
            expected = (
                "edges" if lane == 15 else f"lane_{lane}.sampled"
            ) + f"[{record['output_bit']}]"
            if (
                e != final
                or pins[dest]["D"] != connection
                or pins[dest]["Q"].lstrip("\\") != expected
            ):
                raise ValueError("wrong capture")
            mark(dest, "D", final)
        if others.intersection(switches):
            raise ValueError("switching side pin")
        for pin, e in sorted(switches.items()):
            body.append(f'if ({pin} !== 1\'b{e}) $fatal(1,"before {pin}");')
        for j, pin in enumerate(sorted(others)):
            body.append(f"saved[{j}]={pin};")
        body += ["clk=1; #30; clk=0; #30;"]
        for pin, e in sorted(switches.items()):
            body.append(f'if ({pin} !== 1\'b{1 - e}) $fatal(1,"after {pin}");')
        for j, pin in enumerate(sorted(others)):
            body.append(
                f"if ((saved[{j}]===1'bx)||(saved[{j}]===1'bz)||({pin}!==saved[{j}])) $fatal(1,\"side {pin}\");"
            )
        body += [
            "for(k=0;k<16;k=k+1) begin",
            "checks=checks+1;",
            f'if (sample_q[k] !== ((k==15) ? 7 : oracle(k,{a},{b}))) $fatal(1,"intermediate register");',
            "end",
            "clk=1; #30; clk=0; #30; locked=0;",
            f"for(k=0;k<15;k=k+1) check_byte(k,oracle(k,{c},{d}));",
            "check_byte(15,8);",
        ]
        claims += len(switches)
        fixed += len(others)
    body += [
        '$display("PASS tests=%0d checks=%0d",tests,checks); $finish; end',
        "endmodule",
    ]
    content = (
        prefix
        + f"integer k;\nreg [{max(fixed - 1, 0)}:0] saved;\ninitial begin\n"
        + "\n".join(body)
        + "\n"
    )
    return content, dict(
        vectors=len(vectors),
        witnesses=96,
        toggling_pin_checks=claims,
        stable_side_checks=fixed,
        byte_checks=48 * len(vectors),
        internal_byte_checks=16 * len(vectors),
        external_byte_checks=32 * len(vectors),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    verify()
    validate()
    raw = (RESULTS / "transitions.json").read_bytes()
    net = SHUTTLE / "submission" / (TOP + ".v")
    script, counts = make_testbench(strict(raw), net.read_text())
    FOLDER.mkdir(exist_ok=True, parents=True)
    (FOLDER / "paths.sv").write_text(script)
    lib = CMOS / "verilog"
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "check.vvp",
            lib / "sg13cmos5l_udp.v",
            lib / "sg13cmos5l_stdcell.v",
            net,
            "paths.sv",
        ],
        cwd=FOLDER,
        check=True,
        timeout=900,
    )
    run = subprocess.run(
        ["vvp", "check.vvp"], cwd=FOLDER, capture_output=True, text=True, timeout=900
    )
    print(run.stdout[-640:], run.stderr[-310:])
    if (
        run.returncode
        or f"PASS tests={counts['vectors']} checks={counts['byte_checks']}"
        not in run.stdout.splitlines()
    ):
        raise ValueError("zero-delay witness failed")
    # Exercise the monitor between pulses, restoring the original command
    # before capture. This must fail even if the final bytes are all correct.
    timing = "clk=1; #30; clk=0; #30;"
    faulty = script.replace(timing, timing + " uio=0; #1; uio=8'hd0; #1;", 1)
    if faulty == script:
        raise ValueError("negative test not applied")
    (FOLDER / "mutant.sv").write_text(faulty)
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "mutant.vvp",
            lib / "sg13cmos5l_udp.v",
            lib / "sg13cmos5l_stdcell.v",
            net,
            "mutant.sv",
        ],
        cwd=FOLDER,
        check=True,
        timeout=900,
    )
    bad = subprocess.run(
        ["vvp", "mutant.vvp"], cwd=FOLDER, capture_output=True, text=True, timeout=900
    )
    if bad.returncode == 0 or "pair bus changed" not in bad.stdout + bad.stderr:
        raise ValueError("between-edge address change went undetected")
    result = dict(
        domain="shuttle_settled_logic",
        between_edge_address_fault="detected",
        hardware=False,
        **counts,
        vectors_sha256=hashlib.sha256(raw).hexdigest(),
        testbench_sha256=hashlib.sha256(script.encode()).hexdigest(),
    )
    path = RESULTS / "witness-check.json"
    if args.write:
        path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    elif strict(path.read_text()) != result:
        raise ValueError("witnesses changed")
    print(result)


if __name__ == "__main__":
    main()
