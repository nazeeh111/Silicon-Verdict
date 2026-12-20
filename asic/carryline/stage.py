"""Build the registered portfolio without inferring any uncommitted programs."""

import argparse
import json
import re
import zlib
from hashlib import sha256
from pathlib import Path

from asic.offset import stage as base
from benchmark.trace import blocks, crosscheck

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UPSTREAM = ROOT / "benchmark/trace"
PLAN = "9b337be2785b84b2b3552b80b349a9ffabcfea3f0c1373500c1dd9ad6f4712d1"
PREVIOUS = "ab9001b99c9b680696d64b33abb3487a2d34b0e3"
LOCK = HERE / "registered.json"
PROGRAMS = ("default", "neural", "skip8", "stagger")
MODES = ("carryline", "carryflip", "carrysquare", "carryflipsquare")
CASES = 68 * 2 + 128
SIGNATURE = f"PASS trials={CASES} checks={CASES * 77} guards=12"
TOP = base.TOP
digest = base.digest
require = base.require


def shape(mode):
    require(mode in MODES, "unknown design")
    return "2x2" if mode.endswith("square") else "1x2"


def methods(mode):
    shape(mode)
    return [k ^ int("flip" in mode) for k in (0, 1, 1, 0, 2, 3, 3, 2)]


def programs():
    lock = json.loads((UPSTREAM / "roster.json").read_bytes())["tasks"]["cin-32"]
    raw = zlib.decompress((UPSTREAM / "inputs.json.z").read_bytes())
    require(digest(raw) == crosscheck.INPUT_HASH, "prior evidence")
    observed = json.loads(raw)["cin-32"]["results"]
    out = {}
    for m in PROGRAMS:
        spec = lock["decisions"][m]
        task = spec["task"]
        require(
            spec["alias"] == m
            and task["width"] == 32
            and task["operation"] == "cin"
            and task["method"] == m,
            "aliased or different candidate",
        )
        text = blocks.rtl(32, "cin", task["graph"])
        require(
            digest(text.encode()) == task["sha256"] == observed[m]["source"],
            "not the published source",
        )
        out[m] = text
    require(
        len(set(out.values())) == 4
        and digest(out["neural"].encode())
        == "cffca0d2b54965dd6b67af9dc637c5d796f8c79bd3dd450a68b5cc4efef100f2",
        "different source",
    )
    return out


def stimuli():
    values = [
        sha256(f"sv-carry-line-v1/{i}".encode("ascii")).digest() for i in range(32)
    ]
    reference = [
        (int.from_bytes(s[:4], "big"), int.from_bytes(s[4:8], "big")) for s in values
    ]

    def pair(a):
        return (a, 0xFFFFFFFF ^ a)

    return (
        reference
        + [pair(a) for a, _ in reference]
        + [pair(v) for v in (0, 0xFFFFFFFF, 0xAAAAAAAA, 0x55555555)]
    )


def rtl(mode):
    text = (HERE / "core.v.in").read_text()
    blocks_v = []
    readout = []
    for j, k in enumerate(methods(mode)):
        writes = []
        for b in range(4):
            a = 4 * j + b
            bits = f"[{8 * b + 7}:{8 * b}]"
            writes.append(
                f"            if(op==8'h{128 + a:02x} || op==8'ha{b}) q{j}{bits}<=ui_in;"
            )
            readout.append(f"                8'h{a:02x}: uo_out=q{j}{bits};")
        blocks_v.append(f"""
    reg [31:0] q{j};
    wire [31:0] y{j};
    sv_{PROGRAMS[k]} lane_{j}(.a(operand),.b(q{j}),.cin(branch),.y(y{j}));
    always @(posedge clk) begin
        if(!rst_n) q{j}<=0;
        else if(capture && setting[{k}])
            q{j}<=setting[7] ? {{32{{branch}}}} : y{j};
        else if(write) begin
{chr(10).join(writes)}
        end
    end""")
    for key, rep in {
        "STAGES": [
            f"    (* keep = 1, dont_touch = 1 *) {base.DELAY} delay_{j:03d}(.A(tap[{j - 1}]),.X(tap[{j}]));"
            for j in range(1, 126)
        ],
        "CELLS": blocks_v,
        "READOUT": readout,
        "PROGRAMS": [
            s.replace("module top(", f"module sv_{m}(") for m, s in programs().items()
        ],
    }.items():
        require(text.count("// " + key) == 1, "changed template")
        text = text.replace("// " + key, "\n".join(rep))
    return text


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
    data = base.files("offsetwide")
    info = data["info.yaml"]
    info = re.sub(r"(?m)^  title: .*$", f'  title: "Silicon Verdict {mode}"', info)
    info = re.sub(
        r"(?m)^  description: .*$",
        '  description: "Paired carry inputs for four published 32-bit adders"',
        info,
    )
    info = info.replace('tiles: "1x2"', f'tiles: "{shape(mode)}"')
    data.update(
        {
            "info.yaml": info,
            "src/project.v": rtl(mode),
            "test/tb.sv": bench(mode),
            "test/Makefile": data["test/Makefile"].replace(
                "SV_OFFSET_LOGIC", "SV_CARRY_LOGIC"
            ),
            "test/xunit.py": data["test/xunit.py"]
            .replace(base.SIGNATURE, SIGNATURE)
            .replace("offset", "carryline"),
            "docs/info.md": (HERE / "interface.md")
            .read_text()
            .replace("ORDERED_LANES", ", ".join(PROGRAMS[v] for v in methods(mode))),
        }
    )
    require(
        SIGNATURE in data["test/xunit.py"]
        and "SV_CARRY_LOGIC" in data["test/Makefile"]
        and "clock_hz: 8000000" in info
        and f'tiles: "{shape(mode)}"' in info,
        "wrong contract",
    )
    return data


def manifest():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed questions")
    choices = programs()
    drawings = {key: digest(val.encode()) for key, val in choices.items()}
    return (
        json.dumps(
            {
                "schema": "sv-carry-line-1",
                "device": False,
                "approved": False,
                "questions": PLAN,
                "plan_revision": PREVIOUS,
                "prior": crosscheck.INPUT_HASH,
                "sources": drawings,
                "panels": stimuli(),
                "forecasts": {
                    "winner": "skip8",
                    "slower": "neural",
                    "faster": "skip8",
                    "bit": 31,
                    "polarity": "rise",
                    "band_ns": [20, 100],
                    "tap_failures_below": 7,
                    "area_factor": 0.8,
                },
                "layouts": {
                    mode: {
                        "methods": [PROGRAMS[k] for k in methods(mode)],
                        "shape": shape(mode),
                        "files": {
                            n: digest(x.encode()) for n, x in files(mode).items()
                        },
                    }
                    for mode in MODES
                },
            },
            sort_keys=True,
            indent=2,
        )
        + "\n"
    ).encode()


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
        write(ops.stage, ROOT / "build" / "carryline" / ops.stage)
    print(
        "Verified four carry programs and four physical configurations", digest(current)
    )
