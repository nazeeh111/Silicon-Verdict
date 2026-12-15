"""Fixed one-function bank. Emit a standalone TT project, never a submission."""

import argparse
import csv
from functools import lru_cache
from pathlib import Path

from asic.recurrence import stage as parent
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "build" / "fourway"
INPUTS = HERE / "inputs.json"
FREEZE = "8a6fff8776096b2bb221ad307db9731f94cc69a2"
PLAN = "5169a8be26380cd703ffc22e7d8d3c7e50be081c519dad46aa50fa2209716886"
PREVIOUS = {
    "fpga.csv": "06a3887db2894a808f2a0b5931741992686354cf347f8305e5b10074714be61b",
    "periods.csv": "084f050c6326cfb7a17d2437c289e733c520260c4400287d675c8ff472855784",
}
TASK = "k21x25"
METHODS = ("direct", "signed", "binary", "skew")
VARIANTS = {
    "four": (False, "1x1"),
    "exchange4": (True, "1x1"),
    "fourwide": (False, "1x2"),
    "exchange4wide": (True, "1x2"),
}
TOP = parent.TOP
TIME = ("ff", "tt", "ss")
TARGET = (205, 2)
STANDARD = 256
TRIALS = STANDARD + 4 + 33 * 16
CHECKS = TRIALS * 128


def positions(mode):
    exchange, _ = VARIANTS[mode]
    return {k: v ^ int(exchange) for k, v in enumerate((0, 1, 1, 0, 2, 3, 3, 2), 6)}


@lru_cache(maxsize=1)
def draws():
    def key(n):
        return digest(f"sv-four-way|{n}".encode("ascii"))

    return tuple((n % 256, n // 256) for n in sorted(range(65536), key=key)[:32])


def candidates():
    previous = {}
    for name, stamp in PREVIOUS.items():
        file = parent.FIXED / name
        require(digest(file.read_bytes()) == stamp, "changed prior")
        with file.open(newline="") as handle:
            trial = {
                v["method"]: v for v in csv.DictReader(handle) if v["task"] == TASK
            }
        require(trial.keys() == set(METHODS), "unmatched prior")
        previous[name] = trial
    out = {}
    for method in METHODS:
        f = previous["fpga.csv"][method]
        t = previous["periods.csv"][method]
        h = digest(parent.source(TASK, method).encode())
        require(
            f["rtl_sha256"] == h
            and t["fpga"] == f["route_ps"]
            and f["sat"] == "pass"
            and f["exhaustive"] == "65536"
            and t["cohort"] == "test"
            and t["eligible"] == "True",
            "program identity",
        )
        out[method] = {
            "rtl_sha256": h,
            "unit_ticks": int(f["ticks"]),
            "depth": int(f["depth"]),
            "fpga_ps": int(f["route_ps"]),
            "ideal_fs": int(t["ideal"]),
            "isolated_fs": int(t["routed"]),
        }
    return out


def rtl(mode):
    core, _, _ = parent.controller.verilog().partition("    reg [7:0] q0;")
    require("assign result[15]" in core and "assign uo_out" in core, "header")
    code = [core.replace("asic/accumulator/stage.py", "asic/fourway/stage.py")]
    roles = positions(mode)
    reference = {
        0: "ui_in",
        1: "ui_in ^ q1",
        2: "{q2[6:0],~q2[7]}",
        3: "{~q3[0],q3[7:1]}",
        4: "~q4",
        5: "~ui_in",
        14: "ui_in ^ q14",
    }
    for i in range(15):
        if i in roles:
            op = roles[i]
            drive = f"sv_{METHODS[op]} lane_{i} (ui_in, q{i}, y{i});"
            active = f"sample && addr[{op}]"
        else:
            drive = f"assign y{i} = {reference[i]};"
            active = "sample"
        code.append(f"""    reg [7:0] q{i};
    wire [7:0] y{i};
    {drive}
    always @(posedge clk) begin
        if (!rst_n) q{i} <= 8'd0;
        else if (ena) begin
            if ({active}) q{i} <= y{i};
            else if (write_b && (addr==4'd15 || addr==4'd{i})) q{i} <= ui_in;
        end
    end
    assign result[{i}] = q{i};""")
    code.append("endmodule")
    code.extend(parent.emission(TASK, m, "sv_" + m) for m in METHODS)
    code.append("`default_nettype wire\n")
    return "\n".join(code)


def bench(mode):
    raw = (HERE / "tb.sv").read_text()
    cases = "\n".join(
        f"      {j}: pair=16'h{b:02x}{a:02x};"
        for j, (a, b) in enumerate((TARGET, *draws()))
    )
    select = "\n".join(
        f"        {j}: on=mask[{op}];" for j, op in positions(mode).items()
    )
    require(
        raw.count("// ADDRESS_MAP") == raw.count("// REF_DRAW") == 1, "test template"
    )
    return raw.replace("// ADDRESS_MAP", select).replace("// REF_DRAW", cases)


def files(mode):
    assignment, size = VARIANTS[mode]
    project = parent.controller.project("area")
    project["src/project.v"] = rtl(mode)
    project["info.yaml"] = (
        project["info.yaml"]
        .replace("Silicon Verdict accumulator", "Silicon Verdict four-way " + mode)
        .replace(
            "One-shot arithmetic and DSP comparison with stopped-clock readback",
            "Four equivalent feedback filters with duplicated lanes and two pulse monitors",
        )
        .replace('tiles: "1x1"', f'tiles: "{size}"')
    )
    project["test/tb.sv"] = bench(mode)
    project["test/xunit.py"] = (
        project["test/xunit.py"]
        .replace("accumulator", "fourway")
        .replace("one_shot_readout", "read_all_four")
        .replace("trials=260 checks=8320", f"trials={TRIALS} checks={CHECKS}")
    )
    project["docs/info.md"] = (
        (HERE / "datasheet.md")
        .read_text()
        .replace("ASSIGNMENT", "exchanged" if assignment else "primary")
        .replace(
            "METHOD_ORDER",
            ", ".join(METHODS[i].title() for i in positions(mode).values()),
        )
    )
    require(
        f"trials={TRIALS} checks={CHECKS}" in project["test/xunit.py"]
        and f'tiles: "{size}"' in project["info.yaml"]
        and '"CTS_DISTANCE_BETWEEN_BUFFERS": 45' in project["src/config.json"],
        "changed stage",
    )
    return project


def registration():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed plan")
    programs = candidates()
    sample = draws()
    require(len(set(sample)) == 32, "incomplete sample")
    choices = {
        k: min(METHODS, key=lambda x: programs[x][k])
        for k in next(iter(programs.values()))
        if k != "rtl_sha256"
    }
    projects = {}
    for key, (flip, shape) in VARIANTS.items():
        projects[key] = {
            "exchange": flip,
            "tiles": shape,
            "methods": [METHODS[v] for v in positions(key).values()],
            "files": {n: digest(v.encode()) for n, v in files(key).items()},
        }
    return {
        "schema": "sv-four-way-1",
        "physical": False,
        "approved": False,
        "plan": PLAN,
        "plan_commit": FREEZE,
        "programs": programs,
        "prior": PREVIOUS,
        "prior_choices": choices,
        "sensitivity_fs": 25000,
        "target": list(TARGET),
        "draws": [list(k) for k in sample],
        "overlap": TARGET in sample,
        "forecast": {
            "worst": "binary",
            "pair_wins": ["signed", "binary"],
            "bit1": "skew",
            "full_byte": "binary",
        },
        "trials": TRIALS,
        "checks": CHECKS,
        "projects": projects,
    }


def stage(mode, dest=None):
    lock = formatted(registration())
    require(INPUTS.read_bytes() == lock, "different design")
    folder = dest if dest is not None else OUT / mode
    folder.mkdir(exist_ok=False, parents=True)
    for name, text in files(mode).items():
        path = folder / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(text.encode())
    return folder


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--stage", choices=VARIANTS)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    raw = formatted(registration())
    if a.record:
        with INPUTS.open("xb") as stream:
            stream.write(raw)
    require(raw == INPUTS.read_bytes(), "unknown inputs")
    print("INPUTS", digest(raw))
    if a.stage:
        print(stage(a.stage, a.out))
