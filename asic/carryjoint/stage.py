"""Stage a new repeated carry instrument from the two frozen parents."""

import argparse
import json
from pathlib import Path

from asic.carryline import repair
from asic.carryline import stage as wide
from asic.carryspan import stage as slim
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
ROOT = wide.ROOT
TOP = wide.TOP
TAPS = slim.TAPS
PLAN = "e20ea4c950d3c8520471574c08367acb9c4e73385aa40fb92a61ff2cd7890bdd"
REVISION = "37265484c038fd4146eafdba704b3af2861a9f0b"
MODES = ("carryjoint", "carryflipjoint", "carryjoint60", "carryflipjoint60")
LOCK = HERE / "registered.json"
CASES = 544
CHECKS = CASES * 77
SIGNATURE = f"PASS trials={CASES} checks={CHECKS} guards=12"


def parent(mode):
    require(mode in MODES, "unknown design")
    return "carryflipspace" if "flip" in mode else "carryspace"


def change(text, a, b, count=1):
    require(text.count(a) == count, "missing template " + a)
    return text.replace(a, b)


def rtl(mode):
    # Keep all eight storage banks and the byte addresses of the 2x2 parent.
    source = repair.files(parent(mode))["src/project.v"]
    # Take the isolated fork and the 140-stage delay cells from the 1x2 parent.
    compact = slim.rtl("carryspan")
    begin = source.index("    wire [125:0] tap;")
    fork = compact.index("    wire [140:0] tap;")
    end = "    always @(posedge clk) begin"
    result = (
        source[:begin]
        + compact[fork : compact.index(end, fork)]
        + source[source.index(end, begin) :]
    )
    result = change(result, ".cin(branch)", ".cin(delayed_sum)", 8)
    result = change(result, "{32{branch}}", "{32{delayed_copy}}", 8)
    result = change(
        result,
        "captured<=tap[125:110];",
        "captured<={" + ", ".join(f"tap[{i}]" for i in reversed(TAPS)) + "};",
    )
    require(
        result.count(wide.base.DELAY + " delay_") == 140
        and result.count("carry_branch(") == 1
        and result.count("lane_") == 8,
        "source inventory",
    )
    return result


def bench(mode):
    base = (wide.HERE / "test.sv").read_text()
    table = "\n".join(
        f"            {j}: pair = 64'h{a:08x}{q:08x};"
        for j, (a, q) in enumerate(slim.stimuli())
    )
    base = change(base, "// PAIRS", table)
    base = change(
        base, "// EXCHANGE", f"localparam integer SWAP = {int('flip' in mode)};"
    )
    base = change(base, "k<68", "k<104")
    start = base.index("            trial(p[63:32]")
    end = base.index("        end", start)
    calls = "".join(
        f"            trial(p[63:32],p[31:0],{c},8'h{control:02x},0);\n"
        for control in (15, 143)
        for c in (0, 1)
    )
    base = base[:start] + calls + base[end:]
    return change(
        base, "trials!=264 || checks!=20328", f"trials!={CASES} || checks!={CHECKS}"
    )


def files(mode):
    key = parent(mode)
    src = repair.files(key)
    conf = json.loads(src["src/config.json"])
    require(
        conf["PL_TARGET_DENSITY_PCT"] == 64
        and conf["CLOCK_PERIOD"] == 125
        and "MAX_FANOUT_CONSTRAINT" not in conf,
        "physical controls",
    )
    if mode.endswith("60"):
        conf["PL_TARGET_DENSITY_PCT"] = 60
        src["src/config.json"] = json.dumps(conf, indent=2) + "\n"
    original = repair.TRIALS[key][0]
    info = change(
        src["info.yaml"], "Silicon Verdict " + original, "Silicon Verdict " + mode
    )
    src["info.yaml"] = change(
        info,
        "Paired carry inputs for four published 32-bit adders",
        "Repeated 32-bit adders with isolated bypass and calibration",
    )
    src["src/project.v"] = rtl(mode)
    src["test/tb.sv"] = bench(mode)
    src["test/xunit.py"] = change(src["test/xunit.py"], wide.SIGNATURE, SIGNATURE)
    src["docs/info.md"] = (
        (HERE / "interface.md")
        .read_text()
        .replace(
            "ORDERED_LANES", ", ".join(wide.PROGRAMS[i] for i in wide.methods(original))
        )
    )
    require(
        'tiles: "2x2"' in info
        and "clock_hz: 8000000" in info
        and SIGNATURE in src["test/xunit.py"],
        "TT fields",
    )
    return src


def manifest():
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN
        and repair.snapshot() == repair.LOCK.read_bytes()
        and slim.manifest() == slim.LOCK.read_bytes(),
        "study or parent changed",
    )
    designs = {}
    for mode in MODES:
        documents = files(mode)
        original = repair.TRIALS[parent(mode)][0]
        designs[mode] = {
            "parent": parent(mode),
            "methods": [wide.PROGRAMS[k] for k in wide.methods(original)],
            "target_density": 60 if mode.endswith("60") else 64,
            "files": {n: digest(b.encode()) for n, b in documents.items()},
        }
    return formatted(
        {
            "schema": "sv-carryjoint-1",
            "physical": False,
            "approved": False,
            "plan": PLAN,
            "plan_revision": REVISION,
            "wide": digest(repair.LOCK.read_bytes()),
            "small": digest(slim.LOCK.read_bytes()),
            "taps": TAPS,
            "stimuli": slim.stimuli(),
            "designs": designs,
        }
    )


def write(mode, folder):
    require(manifest() == LOCK.read_bytes(), "changed layout input")
    folder.mkdir(parents=True, exist_ok=False)
    for name, data in files(mode).items():
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("xb") as f:
            f.write(data.encode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--stage", choices=MODES)
    group.add_argument("--register", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    payload = manifest()
    if args.register:
        with LOCK.open("xb") as f:
            f.write(payload)
    require(payload == LOCK.read_bytes(), "registration")
    if args.stage:
        write(args.stage, ROOT / "build/carryjoint" / args.stage)
    print("Verified repeated isolated carry", digest(payload))
