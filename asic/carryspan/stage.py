"""Registered one-by-two-tile carry trials. No placement result enters generation."""

import argparse
import json
from pathlib import Path

from asic.carryline import stage as original
from asic.carryline.stage import PROGRAMS, ROOT, TOP, digest, programs, require
from asic.offset import stage as base
from manufacturing.records import formatted

HERE = Path(__file__).resolve().parent
PLAN = "d00ec838d035a8192cd5113350f1d8d16657c935a0bc6eb0e22fdcac061d51ae"
PREVIOUS = "8b8addfdbaa3d7cce78510174e9dc81072a23d11"
LOCK = HERE / "registered.json"
MODES = ("carryspan", "carryflipspan", "carryspan72", "carryflipspan72")
TAPS = (104, 107, 110, 112, 115, 117, 119, 121, 123, 125, 127, 129, 131, 133, 136, 140)
CASES = 104 * 4 + 128
CHECKS = CASES * 45
SIGNATURE = f"PASS trials={CASES} checks={CHECKS} guards=12"


def methods(mode):
    require(mode in MODES, "mode")
    return list(range(3, -1, -1)) if "flip" in mode else list(range(4))


def stimuli():
    fixed = original.stimuli()
    return fixed + [(a, b ^ 0x80000000) for a, b in fixed[32:]]


def rtl(mode):
    return render(methods(mode))


def render(order):
    """Render the same branch and storage fabric for a specified lane assignment."""
    require(
        len(order) in (2, 3, 4) and all(i in range(4) for i in order), "lane identity"
    )
    text = (HERE / "core.v.in").read_text()
    blocks_v = []
    readout = []
    for j, k in enumerate(order):
        writes = []
        for b in range(4):
            a = 4 * j + b
            bits = f"[{8 * b + 7}:{8 * b}]"
            writes.append(
                f"            if(op==8'h{128 + a:02x} || op==8'h9{b}) q{j}{bits}<=ui_in;"
            )
            readout.append(f"                8'h{a:02x}: uo_out=q{j}{bits};")
        blocks_v.append(f"""
    reg [31:0] q{j};
    wire [31:0] y{j};
    sv_{PROGRAMS[k]} lane_{j}(.a(operand),.b(q{j}),.cin(delayed_sum),.y(y{j}));
    always @(posedge clk) begin
        if(!rst_n) q{j}<=0;
        else if(capture && setting[{k}])
            q{j}<=setting[7] ? {{32{{delayed_copy}}}} : y{j};
        else if(write) begin
{chr(10).join(writes)}
        end
    end""")
    for key, rep in {
        "STAGES": [
            f"    (* keep = 1, dont_touch = 1 *) {base.DELAY} delay_{j:03d}(.A(tap[{j - 1}]),.X(tap[{j}]));"
            for j in range(1, 141)
        ],
        "CELLS": blocks_v,
        "READOUT": readout,
        "PROGRAMS": [
            s.replace("module top(", f"module sv_{m}(") for m, s in programs().items()
        ],
    }.items():
        require(text.count("// " + key) == 1, "changed template")
        text = text.replace("// " + key, "\n".join(rep))
    require(text.count("TAP_LIST") == 1, "tap template")
    return text.replace("TAP_LIST", ", ".join(f"tap[{k}]" for k in reversed(TAPS)))


def bench(mode):
    table = "\n".join(
        f"            {j}: pair = 64'h{a:08x}{q:08x};"
        for j, (a, q) in enumerate(stimuli())
    )
    source = (HERE / "test.sv").read_text()
    return source.replace("// PAIRS", table).replace(
        "// EXCHANGE", f"localparam integer SWAP = {int('flip' in mode)};"
    )


def files(mode):
    data = original.files("carryflip" if "flip" in mode else "carryline")
    fields = json.loads(data["src/config.json"])
    require(
        fields["PL_TARGET_DENSITY_PCT"] == 72
        and fields["CLOCK_PERIOD"] == 125
        and fields["CTS_DISTANCE_BETWEEN_BUFFERS"] == 45,
        "base parameters",
    )
    if not mode.endswith("72"):
        fields["PL_TARGET_DENSITY_PCT"] = 64
    label = "carryflip" if "flip" in mode else "carryline"
    info = (
        data["info.yaml"]
        .replace("Silicon Verdict " + label, "Silicon Verdict " + mode)
        .replace(
            "Paired carry inputs for four published 32-bit adders",
            "Four 32-bit carry programs with independent reference taps",
        )
    )
    data.update(
        {
            "src/project.v": rtl(mode),
            "src/config.json": json.dumps(fields, indent=2) + "\n",
            "docs/info.md": (HERE / "interface.md")
            .read_text()
            .replace("ORDERED_LANES", ", ".join(PROGRAMS[i] for i in methods(mode))),
            "info.yaml": info,
            "test/tb.sv": bench(mode),
            "test/xunit.py": data["test/xunit.py"]
            .replace(original.SIGNATURE, SIGNATURE)
            .replace("carryline", "carryspan"),
        }
    )
    require(
        SIGNATURE in data["test/xunit.py"]
        and "SV_CARRY_LOGIC" in data["test/Makefile"]
        and "8000000" in info
        and 'tiles: "1x2"' in info
        and f"Silicon Verdict {mode}" in info,
        "wrong export",
    )
    return data


def manifest():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed plan")
    require(original.manifest() == original.LOCK.read_bytes(), "changed upstream")
    return formatted(
        {
            "schema": "sv-carryspan-1",
            "approved": False,
            "physical": False,
            "questions": PLAN,
            "registration": PREVIOUS,
            "original": digest(original.manifest()),
            "taps": TAPS,
            "sources": {k: digest(v.encode()) for k, v in programs().items()},
            "stimuli": stimuli(),
            "top": TOP,
            "fork_stage": 112,
            "inputs": {
                m: {
                    "methods": [PROGRAMS[j] for j in methods(m)],
                    "files": {p: digest(v.encode()) for p, v in files(m).items()},
                }
                for m in MODES
            },
        }
    )


def write(mode, folder):
    require(manifest() == LOCK.read_bytes(), "source does not match registration")
    folder.mkdir(parents=True, exist_ok=False)
    for name, value in files(mode).items():
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("xb") as f:
            f.write(value.encode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode_arg = cli.add_mutually_exclusive_group()
    mode_arg.add_argument("--stage", choices=MODES)
    mode_arg.add_argument("--register", action="store_true", help=argparse.SUPPRESS)
    ops = cli.parse_args()
    current = manifest()
    if ops.register:
        with LOCK.open("xb") as handle:
            handle.write(current)
    require(LOCK.read_bytes() == current, "registration changed")
    if ops.stage:
        write(ops.stage, ROOT / "build" / "carryspan" / ops.stage)
    print("Verified isolated carry configurations", digest(current))
