"""One-step relational proof at all 124 physical state outputs.

Cut the standard cell flops, never their combinational cones. All input and
prior register bits are free, even for unreachable command states. The same
checker works on mapped and routed Verilog. A separate census is needed for
the delay topology, which cannot be inferred from a two-state logic proof.
"""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

from asic.accumulator.proof import DFF, LIB, ports
from characterization.library import verify

from .stage import MODES, TOP, digest, require

WORDS = {
    **{f"q{j}": (j * 8, 8) for j in range(8)},
    "captured": (64, 16),
    "operand": (80, 8),
    "previous": (88, 8),
    "setting": (96, 8),
    "extra": (104, 8),
    "token": (112, 8),
}
FLAGS = ("armed", "pending", "done", "invalid")
BAD = ("reply", "clock", "reset", "sample", "protocol", "tap")
GOOD = tuple(f"lane{k}" for k in range(8)) + ("sensors", "control", "io")
ROLES = ((0, 1, 1, 0, 2, 3, 3, 2), (1, 0, 0, 1, 3, 2, 2, 3))


def state_map(text):
    expected = {
        f"{k}[{j}]": start + j
        for k, (start, size) in WORDS.items()
        for j in range(size)
    }
    expected.update({name: 120 + j for j, name in enumerate(FLAGS)})
    state = {}
    for name, raw in DFF.findall(text):
        p = ports(raw)
        signal = re.sub(r"\s+", "", p["Q"].strip().lstrip("\\"))
        signal = re.sub(r"^lane_([0-7])\.b\[", r"q\1[", signal)
        # Routing may retain an output-bus alias for a storage net.
        # Its proposed identity is also checked in the all-state miter.
        signal = re.sub(r"^a\[([1-7])\]$", r"operand[\1]", signal)
        signal = signal.replace("result[12][", "setting[")
        signal = signal.replace("result[14][", "token[")
        require(signal in expected and name not in state, "unidentified flop " + signal)
        state[name] = (expected.pop(signal), p)
    require(
        not expected and len(state) == 124, "incomplete state " + str(sorted(expected))
    )
    return state


def harness(text, mode):
    require(mode in MODES, "unknown mode")
    locations = state_map(text)

    def cut(match):
        i, p = locations[match[1]]
        return (
            f"assign {p['Q']} = sv_prior[{i}]; assign sv_d[{i}] = {p['D']} ;\n"
            f"assign sv_ck[{i}] = {p['CLK']} ; assign sv_rb[{i}] = {p['RESET_B']} ;"
        )

    raw = DFF.sub(cut, text)
    require(
        raw.count("input clk;") == 1
        and raw.count("endmodule") == 1
        and not DFF.search(raw),
        "unrecognized netlist",
    )
    reports = ",".join(["sv_" + k for k in GOOD] + ["bad_" + k for k in BAD])
    raw, n = re.subn(
        r"module\s+" + TOP + r"\s*\(", f"module {TOP}(sv_prior,{reports},", raw
    )
    require(n == 1, "top identity")
    raw = raw.replace(
        "input clk;",
        f"""input clk;
  input [123:0] sv_prior;
  output {reports};
  wire [123:0] sv_d, sv_ck, sv_rb;""",
    )
    # The reference uses a complete command decode and computes expected
    # words arithmetically. No generated filter text enters the reference.
    parts = [
        r"""
    wire [7:0] st = sv_prior[103:96];
    wire [7:0] a_old = sv_prior[87:80];
    wire [3:0] state = sv_prior[123:120];
    wire [7:0] oldcount = sv_prior[111:104];
    wire writing = (uio_in>=16 && uio_in<=23) || uio_in==26 || uio_in==31;
    wire load_ok = ena && !state[1] && writing;
    wire prepare = ena && !state[1] && uio_in==48;
    wire start_ok = ena && uio_in==32 && state[0];
    wire capture_ok = ena && uio_in==32 && state[1];
    wire idle_extra = ena && !state[1] && !state[0] && state[2] && uio_in==32;
    wire [7:0] a_next = (load_ok && uio_in==26) ? ui_in :
                         a_old ^ ((start_ok && !st[6]) ? 8'd1 : 8'd0);
    wire [7:0] count_next = prepare ? 0 :
                           (idle_extra && oldcount!=255) ? oldcount+8'd1 : oldcount;
    wire [3:0] command_next =
        state[1] ? {~capture_ok,capture_ok,1'b0,state[0]} :
        prepare ? 4'h1 :
        start_ok ? {state[3:2],2'b10} :
        load_ok ? 4'h0 :
        idle_extra ? state :
        ((!ena && state[0]) || (ena && uio_in>=16)) ? 4'h8 : state;
    wire [43:0] next_controls = {
        command_next,
        capture_ok ? ui_in : sv_prior[119:112],
        count_next,
        prepare ? ui_in : st,
        start_ok ? a_old : sv_prior[95:88],
        a_next};
    wire [15:0] next_sensors = capture_ok ? {16{a_old[0]}} : sv_prior[79:64];
    wire [127:0] bytes_out = {4'hb,sv_prior};
    wire [7:0] reading = ena ? bytes_out[8*uio_in[3:0]+:8] : 0;
    assign sv_sensors = sv_d[79:64] != (rst_n ? next_sensors : 16'd0);
    assign sv_control = sv_d[123:80] != (rst_n ? next_controls : 44'd0);
    assign sv_io = (uo_out != reading || uio_oe != 0 || uio_out != 0 ||
                    sv_ck != {124{clk}} || !(&sv_rb));
    assign bad_reply = ((uo_out ^ 8'd128) != reading);
    assign bad_clock = ((sv_ck ^ 124'd1) != {124{clk}});
    assign bad_reset = !(&(sv_rb ^ 124'd1));
    assign bad_protocol = ((sv_d[123:80] ^ (44'd1<<40)) != (rst_n ? next_controls : 44'd0));
    assign bad_tap = ((sv_d[79:64] ^ 16'd4) != (rst_n ? next_sensors : 16'd0));
"""
    ]
    for i, k in enumerate(ROLES[int("swap" in mode)]):
        parts.append(f"""
    wire [7:0] prior_{i}=sv_prior[{i * 8}+:8];
    wire [7:0] math_{i}=8'd21*a_old+8'd25*prior_{i};
    wire [7:0] expect_{i}= !rst_n ? 8'd0 :
        (load_ok && (uio_in=={16 + i} || uio_in==31)) ? ui_in :
        (capture_ok && st[{k}]) ? (st[7] ? {{8{{a_old[0]}}}} : math_{i}) : prior_{i};
    assign sv_lane{i}=sv_d[{i * 8}+:8]!=expect_{i};""")
    parts.append("    assign bad_sample=((sv_d[63:56]^8'd128)!=expect_7);")
    return raw.replace("endmodule", "\n".join(parts) + "\nendmodule")


def prove(text, mode, dest):
    dest.mkdir(parents=True, exist_ok=False)
    model = harness(text, mode)
    (dest / "miter.v").write_text(model)
    claims = {}
    # Keep the exact same unrestricted state cut in each partition.
    read = f"""read_liberty -ignore_miss_func {os.path.relpath(LIB, dest)}
read_verilog -sv miter.v
prep -flatten -top {TOP}
check -assert
design -save shared
"""
    steps = []
    for kind, tests in (("sv", GOOD), ("bad", BAD)):
        for name in tests:
            port = kind + "_" + name
            option = "-verify" if kind == "sv" else "-falsify"
            steps.append(f"""design -load shared
delete -output o:* w:{port} %d
opt_clean -purge
sat {option} -prove {port} 0 -show-inputs
""")
            claims[port] = "proved" if kind == "sv" else "counterexample"
    (dest / "check.ys").write_text(read + "".join(steps))
    log = dest / "proof.log"
    with log.open("wb") as fd:
        result = subprocess.run(
            ["yosys", "-s", "check.ys"],
            cwd=dest,
            stdout=fd,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=3600,
        )
    transcript = log.read_text()
    verdicts = re.findall(r"SAT proof finished - ([^\n]+)", transcript)
    require(
        result.returncode == 0
        and verdicts
        == ["no model found: SUCCESS!"] * len(GOOD) + ["model found: FAIL!"] * len(BAD),
        transcript[-1200:],
    )
    report = {
        "schema": "sv-offset-relation-1",
        "physical": False,
        "approved": False,
        "verilog": digest(text.encode()),
        "miter": digest(model.encode()),
        "liberty": digest(LIB.read_bytes()),
        "prior_bits": 124,
        "layout": mode,
        "claims": claims,
    }
    (dest / "proof.json").write_text(
        json.dumps(report, sort_keys=True, indent=2) + "\n"
    )
    print(mode, len(GOOD), "proofs and", len(BAD), "counterexamples", flush=True)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("netlist", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    verify()
    prove(args.netlist.read_text(), args.mode, args.out)
