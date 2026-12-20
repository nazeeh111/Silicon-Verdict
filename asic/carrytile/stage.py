"""A pair of private words per Tiny Tapeout tile on the isolated timing bus."""

import argparse
import json
from pathlib import Path

from asic.carryline.stage import PROGRAMS, ROOT, TOP, digest, programs, require
from asic.carryspan import stage as span
from manufacturing.records import formatted

HERE = Path(__file__).resolve().parent
PLAN = "ab91f1ed671ea5f2b023761fb6032eb6e16897c7f45c411de6c887953fea0953"
PREVIOUS = "3695163559b899dbd83d15b49314aa8edc56f119"
LOCK = HERE / "registered.json"
ORDERS = {
    "carrytile": [0, 1],
    "carryfliptile": [1, 0],
    "carryrace": [1, 2],
    "carryfliprace": [2, 1],
    "carrybase": [0, 2],
    "carryflipbase": [2, 0],
}
MODES = tuple(ORDERS)
TAPS = span.TAPS
CASES = span.CASES
CHECKS = CASES * 29
SIGNATURE = f"PASS trials={CASES} checks={CHECKS} guards=18"


def methods(mode):
    require(mode in ORDERS, "mode")
    return list(ORDERS[mode])


def rtl(mode):
    return span.render(methods(mode))


def replace(body, old, new, count=1):
    require(body.count(old) == count, "unexpected source shape " + old)
    return body.replace(old, new)


def bench(mode):
    # The interpreter uses integer arithmetic and independently computed byte addresses.
    a, b = methods(mode)
    body = span.bench("carryspan")
    body = replace(body, "    localparam integer SWAP = 0;\n", "")
    body = replace(body, "SWAP ? 3-lane : lane", f"lane ? {b} : {a}")
    body = replace(body, "q[0:3]", "q[0:1]")
    body = replace(body, "j<4", "j<2", 3)
    body = replace(
        body,
        "guard(12,1); guard(8'h19,8'hff);",
        """guard(4,1); guard(8'h19,8'hff);
        // Absent private addresses retain the write command side effects but have no data.
        pulse(8'hc0,8'h0f); pulse(8'h88,8'haf);
        guard(8'h1a,8'hd0); guard(8,0);
        pulse(8'h8f,8'h71); guard(15,0); guard(0,1); guard(4,1);
        pulse(8'hc0,8'h0f); pulse(8'hc1,0); pulse(8'h8b,0); guard(8'h1a,8'hd8);""",
    )
    return replace(
        body, "checks!=24480 || guards!=12", f"checks!={CHECKS} || guards!=18"
    )


def files(mode):
    data = span.files("carryspan")
    fields = json.loads(data["src/config.json"])
    require(
        fields["PL_TARGET_DENSITY_PCT"] == 64 and fields["CLOCK_PERIOD"] == 125,
        "settings",
    )
    fields["PL_TARGET_DENSITY_PCT"] = 76
    info = replace(data["info.yaml"], 'tiles: "1x2"', 'tiles: "1x1"')
    info = replace(info, "Silicon Verdict carryspan", "Silicon Verdict " + mode)
    info = replace(
        info,
        "Four 32-bit carry programs with independent reference taps",
        "Two 32-bit carry programs with independent reference taps",
    )
    table = replace(
        (HERE / "interface.md").read_text(),
        "ORDERED_LANES",
        ", ".join(PROGRAMS[i] for i in methods(mode)),
    )
    data.update(
        {
            "src/project.v": rtl(mode),
            "src/config.json": json.dumps(fields, indent=2) + "\n",
            "docs/info.md": table,
            "info.yaml": info,
            "test/tb.sv": bench(mode),
            "test/xunit.py": replace(
                data["test/xunit.py"], span.SIGNATURE, SIGNATURE
            ).replace("carryspan", "carrytile"),
        }
    )
    return data


def manifest():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed plan")
    parent = span.manifest()
    require(parent == span.LOCK.read_bytes(), "changed upstream")
    return formatted(
        {
            "schema": "sv-carrytile-1",
            "approved": False,
            "physical": False,
            "questions": PLAN,
            "registration": PREVIOUS,
            "parent": digest(parent),
            "taps": TAPS,
            "sources": {k: digest(v.encode()) for k, v in programs().items()},
            "stimuli": span.stimuli(),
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
        with p.open("xb") as handle:
            handle.write(value.encode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    arg = cli.add_mutually_exclusive_group()
    arg.add_argument("--stage", choices=MODES)
    arg.add_argument("--register", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    current = manifest()
    if args.register:
        with LOCK.open("xb") as handle:
            handle.write(current)
    require(LOCK.read_bytes() == current, "registration changed")
    if args.stage:
        write(args.stage, ROOT / "build" / "carrytile" / args.stage)
    print("Verified one-tile carry configurations", digest(current))
