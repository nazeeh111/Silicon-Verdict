"""Separate a verified enable mapping from an unobservable implementation swap."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from asic.fourway import stage
from manufacturing.records import digest, formatted, require

from . import signatures as sig

MODES = ("four", "exchange4")
ORIGINAL = "sv_direct lane_6 (ui_in, q6, y6);"
REPLACEMENT = "sv_signed lane_6 (ui_in, q6, y6);"
TRUTH = """module all_functions(input [7:0] a,b, output ok);
    wire [7:0] wd,ws,wb,wk;
    wire [7:0] expected = 8'd21*a+8'd25*b;
    sv_direct a0(a,b,wd);
    sv_signed a1(a,b,ws);
    sv_binary a2(a,b,wb);
    sv_skew a3(a,b,wk);
    assign ok = wd==expected && ws==expected && wb==expected && wk==expected;
endmodule
"""
BENCH = """module check_all;
    reg [7:0] a, b;
    wire ok;
    integer i;
    all_functions f(a,b,ok);
    initial begin
        for (i=0;i<65536;i=i+1) begin
            {b,a}=i[15:0];
            #1;
            if (ok!==1'b1) $fatal(1, "arithmetic mismatch %d",i);
        end
        $display("PASS 65536 operands 262144 responses");
        $finish;
    end
endmodule
"""
TRUTH_SCRIPT = """read_verilog -sv check.v
prep -top all_functions -flatten
sat -verify -prove ok 1 -show a,b,ok
"""
EQUIV_SCRIPT = """read_verilog -sv check.v
proc
flatten tt_um_silicon_verdict changed_arithmetic
opt_clean
equiv_make tt_um_silicon_verdict changed_arithmetic same_pins
hierarchy -check -top same_pins
equiv_simple
equiv_status -assert
"""


def mutation(text):
    require(text.count(ORIGINAL) == 1 and REPLACEMENT not in text, "unexpected lane")
    new = text.replace(ORIGINAL, REPLACEMENT)
    require(new.replace(REPLACEMENT, ORIGINAL) == text, "other changes")
    return new


def normalize(text, mode):
    """Confirm exactly how the variants differ, including all enable wires."""
    for lane, role in stage.positions(mode).items():
        before = f"sv_{stage.METHODS[role]} lane_{lane} (ui_in, q{lane}, y{lane});"
        enable = f"if (sample && addr[{role}]) q{lane} <= y{lane};"
        require(
            text.count(before) == 1 and text.count(enable) == 1, "unexpected wiring"
        )
        text = text.replace(before, f"arith lane_{lane} (ui_in, q{lane}, y{lane});")
        text = text.replace(enable, f"if (sample && enabled) q{lane} <= y{lane};")
    require(text.count("if (sample && enabled)") == 8, "unknown lane count")
    return text


def sources():
    original = json.loads(stage.INPUTS.read_bytes())
    require(digest((sig.HERE / "plan.md").read_bytes()) == sig.PLAN, "identity plan")
    a, b = (stage.rtl(mode) for mode in MODES)
    for mode, src in zip(MODES, (a, b), strict=True):
        require(
            digest(src.encode())
            == original["projects"][mode]["files"]["src/project.v"],
            "source does not match frozen RTL",
        )
    require(
        normalize(a, "four") == normalize(b, "exchange4"), "other project differences"
    )
    mutant = mutation(a)
    top = mutant.split("endmodule", 1)[0].replace(
        "module " + stage.TOP + "(", "module changed_arithmetic("
    )
    # Distinct instance names prevent equivalence matching of unrelated
    # internal nodes (n2, n3, n4). The full top-level y6 and q6 buses stay
    # named and must still agree, along with every observable output.
    top = top.replace("sv_signed lane_6 (", "sv_signed alternative_lane_6 (")
    require(
        "module changed_arithmetic(" in top and top.count("alternative_lane_6 (") == 1,
        "top and instance names",
    )
    combined = a + "\n" + top + "endmodule\n" + TRUTH
    return a, b, mutant, combined


def check(folder):
    a, b, mutant, combined = sources()
    folder.mkdir(parents=True, exist_ok=False)
    for file, body in (
        ("check.v", combined),
        ("bench.v", BENCH),
        ("truth.ys", TRUTH_SCRIPT),
        ("pins.ys", EQUIV_SCRIPT),
    ):
        (folder / file).write_text(body)

    def trial(name, args, confirm):
        log = folder / (name + ".log")
        with log.open("wb") as f:
            res = subprocess.run(
                args,
                stdout=f,
                stderr=subprocess.STDOUT,
                timeout=3600,
                cwd=folder,
                check=False,
            )
        text = log.read_text(errors="replace")
        require(
            res.returncode == 0 and confirm in text, name + " failed\n" + text[-720:]
        )
        print(name, confirm, flush=True)
        return text

    trial(
        "compiler",
        [
            "iverilog",
            "-g2012",
            "-s",
            "check_all",
            "-o",
            "truth.vvp",
            "check.v",
            "bench.v",
        ],
        "",
    )
    trial("table", ["vvp", "truth.vvp"], "PASS 65536 operands 262144 responses")
    trial(
        "universal",
        ["yosys", "-Q", "-s", "truth.ys"],
        "SAT proof finished - no model found: SUCCESS!",
    )
    pin = trial(
        "substitution",
        ["yosys", "-Q", "-s", "pins.ys"],
        "Equivalence successfully proven!",
    )
    require(re.search(r"Found [1-9][0-9]* \$equiv cells", pin), "empty proof")
    doc = {
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "plan": sig.PIN,
        "primary": digest(a.encode()),
        "exchanged": digest(b.encode()),
        "substitution": digest(mutant.encode()),
        "miter": digest(combined.encode()),
        "table": digest(BENCH.encode()),
        "scripts": [digest(body.encode()) for body in (TRUTH_SCRIPT, EQUIV_SCRIPT)],
        "arithmetic_responses": 262144,
        "universal_byte_function": True,
        "equivalent_after_single_substitution": True,
    }
    (folder / "result.json").write_bytes(formatted(doc))
    return doc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    doc = formatted(check(args.folder))
    ref = sig.HERE / "logic.json"
    if args.record:
        with ref.open("xb") as stream:
            stream.write(doc)
    require(ref.read_bytes() == doc, "different proof")
    print(digest(doc), "source function proved, physical identity unresolved. HOLD")


if __name__ == "__main__":
    main()
