"""Prove the edge stamp and the host transition rules on the actual RTL."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .protocol import require

HERE = Path(__file__).parent.resolve()
RECORD = HERE / "proof.json"


def substitute(text, a, b):
    require(text.count(a) == 1, "the measured RTL changed")
    return text.replace(a, b)


def abstract(core):
    # Remove the entire external clock domain. Neither the return bytes
    # nor any monitor bit is constrained. Retain the exact host always block.
    start = core.index("    wire [7:0] result;")
    end = core.index("    wire [4:0] witness", start)
    require(
        "tt_um_silicon_verdict core(" in core[start:end]
        and "obs <= meta;" in core[start:end],
        "unexpected crossing",
    )
    text = core[:start] + core[end:]
    text = substitute(
        text,
        "    input wire clk, burst, reset,",
        """    input wire clk, burst, reset,
    input wire [7:0] result,
    input wire [20:0] obs,
    output wire entered, sealed, valid_transition,""",
    )
    body, tail = text.rsplit("endmodule", 1)
    return body + (HERE / "transition.vh").read_text() + "\nendmodule" + tail


def check():
    rtl = (HERE / "session.v").read_text()
    bank = abstract(rtl)
    tiny = (HERE / "stamp.sv").read_text()
    # Deliberately remove saturation or bypass the stamp check alone.
    wraps = substitute(
        rtl, "{prior[2:0],1'b1}", "(prior[3:0]==4'hf ? 4'b0001 : {prior[2:0],1'b1})"
    )
    bypass = substitute(bank, " || !count_ok) begin", ") begin")
    answers = {}
    with TemporaryDirectory() as d:
        root = Path(d)

        def sat(name, body, top, query, expected):
            (root / "input.sv").write_text(body)
            commands = f"read_verilog -sv input.sv; hierarchy -top {top}; proc; flatten; memory; opt; check -assert; sat {query}"
            r = subprocess.run(
                ["yosys", "-Q", "-p", commands],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=600,
                check=False,
            )
            text = r.stdout + "\n" + r.stderr
            if r.returncode or text.count(expected) != 1:
                raise ValueError(name + "\n" + text[-1400:])
            answers[name] = {
                "input_sha256": hashlib.sha256(body.encode()).hexdigest(),
                "query": query,
                "expected": expected,
            }
            print("PROOF", name, expected, flush=True)

        proved = "SAT proof finished - no model found: SUCCESS!"
        refuted = "SAT proof finished - model found: FAIL!"
        feasible = "SAT solving finished - model found:"
        sat("count", rtl + "\n" + tiny, "stamp_theorem", "-prove valid 1", proved)
        sat(
            "wrap_control",
            wraps + "\n" + tiny,
            "stamp_theorem",
            "-prove valid 1",
            refuted,
        )
        query = "-seq 2 -prove valid_transition 1"
        sat("transition", bank, "sv_stopped_bank", query, proved)
        sat("bypass_control", bypass, "sv_stopped_bank", query, refuted)
        for signal in ["entered", "sealed"]:
            sat(
                signal,
                bank,
                "sv_stopped_bank",
                f"-seq 2 -set-at 2 {signal} 1",
                feasible,
            )
    return (
        json.dumps(
            {
                "schema": "sv-stamp-sat-1",
                "physical": False,
                "approved": False,
                "evidence": "symbolic_two_state",
                "checks": answers,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    opts = parser.parse_args()
    contents = check()
    if opts.record:
        with RECORD.open("xb") as f:
            f.write(contents)
    require(RECORD.read_bytes() == contents, "solver result drift")
