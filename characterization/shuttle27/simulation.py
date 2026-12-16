"""Exercise the public 27a controller, mux, pads and both test projects in Icarus."""

import argparse
import subprocess
from pathlib import Path

from bench.fourway import wires
from manufacturing.records import digest, formatted, require

from . import assemble as a
from . import inputs as i

REG = "02a627426650565ae2270d0fb713eaeb559431bf5863d38ea3cea5b6417ed63c"
ROLE = ("source", "routed")
FAULTS = {
    "misaddress": "wrong active project",
    "short": "byte mismatch",
    "extra": "byte mismatch",
}


def probe():
    lines = ["wire [1023:0] selects,power_up;"]
    for j in range(32):
        active = j < 24 and j not in (2, 5, 8, 10)
        for target, source in (("selects", "ena"), ("power_up", "pg_ena")):
            value = (
                "{16'd0,carrier.tt.top_I.branch["
                + str(j)
                + "].check_mask.l_um_"
                + source
                + "}"
                if active
                else "32'd0"
            )
            lines.append(f"assign {target}[{32 * j}+:32] = {value};")
    return ("\n".join(lines) + "\n").encode()


def prepare(out, small, fetch=False, native=False):
    built = a.assemble(out, fetch, native)
    require(
        digest(formatted(built)) == digest(a.REGISTRY.read_bytes()) == REG,
        "integration fixture",
    )
    (out / "tb.sv").write_bytes((i.HERE / "tb.sv").read_bytes())
    (out / "probe.svh").write_bytes(probe())
    expected = [b"CENSUS 1024 320 704 1 1\n", b"CONTROLS 256 256\n"]
    records = {}
    for j, mode in enumerate(a.NAMES):
        tx, rx, marks = wires.vectors(mode)
        codes = tx.splitlines(keepends=True)
        responses = rx.splitlines(keepends=True)
        if small:
            codes = [c for c in codes if int(c.split()[0]) < 2]
            responses = responses[:2]
            edges = sum({1: 1, 3: 2}.get(int(c.split()[1]), 0) for c in codes)
            responses.append(f"DONE 2 {len(codes)} 512 {edges}\n".encode())
        info = responses[-1].split()
        n = int(info[1])
        require(
            len(responses) == n + 1
            and int(info[2]) == len(codes)
            and int(info[3]) == 256 * n,
            "counts",
        )
        tx = b"".join(codes)
        rx = b"".join(
            x.replace(b" ", b" " + str(j).encode() + b" ", 1) for x in responses
        )
        expected.append(rx)
        records[mode] = {
            "stimulus": digest(tx),
            "replies": digest(rx),
            "packets": n,
            "reads": n * 256,
            "actions": len(codes),
            "edges": int(info[4]),
            "catalog": marks["catalog"],
        }
        (out / (mode + ".txt")).write_bytes(tx)
    expected.append(b"END OK\n")
    return b"".join(expected), records


def compile_design(out, kind):
    name = kind + ".vvp"
    options = ["-DGL_TEST", "-DFUNCTIONAL"] if kind == "routed" else []
    cmd = [
        "iverilog",
        "-g2012",
        "-DSIM",
        "-DRTL_TESTBENCH",
        *options,
        "-I.",
        "-s",
        "shuttle_trial",
        "-o",
        name,
        *a.sources(kind),
        "tb.sv",
    ]
    run = subprocess.run(
        cmd,
        cwd=out,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=2400,
        check=False,
    )
    (out / (kind + "-build.log")).write_bytes(run.stdout)
    require(
        run.returncode == 0,
        "compiler failure " + run.stdout[-1280:].decode(errors="replace"),
    )


def execute(out, kind, expected, fault=""):
    args = ["vvp", "-i", kind + ".vvp"]
    if fault:
        args += ["+skip_control", "+" + fault]
    file = out / (kind + "-" + (fault or "nominal") + ".log")
    with file.open("wb") as log:
        run = subprocess.run(
            args,
            cwd=out,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=28800,
            check=False,
        )
    data = file.read_bytes()
    if fault:
        require(
            run.returncode != 0
            and FAULTS[fault].encode() in data
            and b"END OK" not in data,
            "fault not detected " + fault + " " + data[-310:].decode(errors="replace"),
        )
        return FAULTS[fault]
    require(
        run.returncode == 0
        and data.startswith(expected)
        and all(
            t.startswith(b"tb.sv:") and b"$finish called" in t
            for t in data[len(expected) :].splitlines()
        ),
        "carrier readback failure " + data[-500:].decode(errors="replace"),
    )
    return digest(data[: len(expected)])


def check(out, small=False, fetch=False, native=False, kinds=ROLE):
    expected, cases = prepare(out, small, fetch, native)
    results = {}
    print("ASSEMBLED", cases, flush=True)
    for k in kinds:
        compile_design(out, k)
        print(k, "compiled", flush=True)
        result = {}
        for fault in FAULTS:
            result[fault] = execute(out, k, expected, fault)
            print(k, fault, "detected", flush=True)
        result["clean"] = execute(out, k, expected)
        results[k] = result
        print(k, "passed", result["clean"], flush=True)
    data = {
        "schema": "sv-carrier27-exercise-1",
        "evidence": "logic_simulation",
        "physical": False,
        "approved": False,
        "occupied": False,
        "timing_model": False,
        "fixture": REG,
        "quick": small,
        "bench": digest((out / "tb.sv").read_bytes()),
        "probe": digest(probe()),
        "inputs": cases,
        "outputs": results,
    }
    (out / "result.json").write_bytes(formatted(data))
    print(digest(formatted(data)), flush=True)
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--kind", choices=ROLE)
    for flag in ("small", "fetch", "native"):
        p.add_argument("--" + flag, action="store_true")
    args = p.parse_args()
    check(
        args.out,
        args.small,
        args.fetch,
        args.native,
        (args.kind,) if args.kind else ROLE,
    )
