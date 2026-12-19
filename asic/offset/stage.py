"""Emit a closed, identifiable test macro in a new directory. No device actions."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

from asic.fourway import stage as bank

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIOR = "489237b5dd697adb664e134e93bf7c636e3a762a"
PLAN = "3662bc3d6827e67ef4f62302e6e3f65d3f044368bd26d0fe0aaa316ae7853244"
METHODS = ("direct", "signed", "binary", "skew")
MODES = ("offset", "offsetswap", "offsetwide", "offsetswapwide")
DELAY = "sg13cmos5l_dlygate4sd3_1"
TOP = "tt_um_silicon_verdict"
CASES = 256 + 128 + 2 * 33
SIGNATURE = f"PASS trials={CASES} checks={CASES * 29} guards=12"
LOCK = HERE / "projects.json"


def digest(data):
    return sha256(data).hexdigest()


def require(v, msg):
    if not v:
        raise ValueError(msg)


def positions(mode):
    require(mode in MODES, "unknown layout")
    return [k ^ int("swap" in mode) for k in (0, 1, 1, 0, 2, 3, 3, 2)]


def lane(i, k):
    return f"""
    reg [7:0] q{i};
    wire [7:0] y{i};
    sv_{METHODS[k]} lane_{i} (.a(a),.b(q{i}),.y(y{i}));
    always @(posedge clk) begin
        if (!rst_n) q{i} <= 8'h00;
        else if (sample && setting[{k}])
            q{i} <= setting[7] ? {{8{{tap[112]}}}} : y{i};
        else if (write_b && (addr == 4'hf || addr == 4'd{i}))
            q{i} <= ui_in;
    end
    assign result[{i}] = q{i};"""


def programs():
    rows = bank.candidates()
    out = []
    for name in METHODS:
        unit = bank.parent.emission("k21x25", name, "sv_" + name)
        text = unit.replace("module sv_" + name + "(", "module dut(")
        require(digest(text.encode()) == rows[name]["rtl_sha256"], "program mismatch")
        out.append(unit)
    return "\n".join(out)


def rtl(mode):
    source = (HERE / "top.v.in").read_text()
    cells = [
        f"    (* keep = 1, dont_touch = 1 *) {DELAY} delay_{i:03d} (.A(tap[{i - 1}]),.X(tap[{i}]));"
        for i in range(1, 126)
    ]
    for key, value in (
        ("// DELAY_CELLS", "\n".join(cells)),
        ("// LANES", "\n".join(lane(i, k) for i, k in enumerate(positions(mode)))),
        ("// FUNCTIONS", programs()),
    ):
        require(source.count(key) == 1, "source template")
        source = source.replace(key, value)
    require(
        source.count(DELAY + " ") == 125
        and source.count("always @(posedge clk)") == 10,
        "cell or clock count",
    )
    return source


def trials():
    rows = [bank.TARGET, *bank.draws()]
    require(len(rows) == 33, "operand register")
    return [(a & 254, b) for a, b in rows]


def tb(mode):
    template = (HERE / "tb.sv").read_text()
    cases = "\n".join(
        f"            {i}: pair = 16'h{a:02x}{q:02x};"
        for i, (a, q) in enumerate(trials())
    )
    # The testbench derives roles independently from the low address bits.
    require(
        template.count("// PAIRS") == 1 and template.count("// EXCHANGE") == 1,
        "test template",
    )
    return template.replace("// PAIRS", cases).replace(
        "// EXCHANGE", f"localparam integer SWAP = {int('swap' in mode)};"
    )


def files(mode):
    order = positions(mode)
    size = "1x2" if mode.endswith("wide") else "1x1"
    prior = bank.files("four")
    data = prior["info.yaml"]
    data = re.sub(r"(?m)^  title: .*$", f'  title: "Silicon Verdict {mode}"', data)
    data = re.sub(
        r"(?m)^  description: .*$",
        '  description: "Common data transition and calibrated paired filter captures"',
        data,
    )
    data = data.replace('tiles: "1x1"', f'tiles: "{size}"').replace(
        "clock_hz: 50000000", "clock_hz: 8000000"
    )
    config = json.loads(prior["src/config.json"])
    config["CLOCK_PERIOD"] = 125
    test = (
        (ROOT / "test/xunit.py")
        .read_text()
        .replace('name="sv1"', 'name="offset"')
        .replace("two_edge_readout", "delayed_data_readout")
        .replace("PASS trials=276 checks=15180", SIGNATURE)
    )
    makefile = (
        (ROOT / "test/Makefile")
        .read_text()
        .replace(
            "SOURCES = ../src/project.v", "SOURCES = -DSV_OFFSET_LOGIC ../src/project.v"
        )
    )
    require(
        SIGNATURE in test and "8000000" in data and "SV_OFFSET_LOGIC" in makefile,
        "test configuration",
    )
    return {
        "src/project.v": rtl(mode),
        "src/config.json": json.dumps(config, indent=2) + "\n",
        "info.yaml": data,
        "test/tb.sv": tb(mode),
        "test/xunit.py": test,
        "test/Makefile": makefile,
        "docs/info.md": (HERE / "operator.md")
        .read_text()
        .replace("ORDERED_LANES", ", ".join(METHODS[k].title() for k in order)),
        "LICENSE": prior["LICENSE"],
    }


def registration():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "amended plan")
    return {
        "schema": "sv-offset-1",
        "physical": False,
        "approved": False,
        "plan_commit": PRIOR,
        "plan_sha256": PLAN,
        "prior_methods": bank.candidates(),
        "transition_inputs": trials(),
        "expected": {
            "window_ns": [20, 100],
            "typical_minimum": "skew",
            "bypass_margin_fs": 50000,
            "endpoint": 7,
            "polarity": "rise",
            "delay_cells": 125,
            "common_stages": 112,
        },
        "layouts": {
            mode: {
                "methods": [METHODS[k] for k in positions(mode)],
                "files": {path: digest(s.encode()) for path, s in files(mode).items()},
            }
            for mode in MODES
        },
    }


def freeze():
    return (json.dumps(registration(), sort_keys=True, indent=2) + "\n").encode()


def stage(mode, root):
    require(LOCK.read_bytes() == freeze(), "project changed")
    root.mkdir(parents=True, exist_ok=False)
    for name, content in files(mode).items():
        dst = root / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        with dst.open("xb") as out:
            out.write(content.encode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--stage", choices=MODES)
    group.add_argument(
        "--write", action="store_true", help="create the first project registration"
    )
    choice = cli.parse_args()
    if choice.write:
        body = freeze()
        with LOCK.open("xb") as f:
            f.write(body)
    elif choice.stage:
        stage(choice.stage, ROOT / "build" / "offset" / choice.stage)
    require(LOCK.read_bytes() == freeze(), "registration mismatch")
    print(
        "Verified 4 projections and the common launch contract",
        digest(LOCK.read_bytes()),
    )
