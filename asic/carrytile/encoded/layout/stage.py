"""Stage only locked F projects and exercise the two-edge and overrun protocols."""

import argparse
import json
import re
from itertools import product
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ... import stage as old
from ...bypass import project as e
from .. import identity, mapping
from .. import visibility as v
from ..design import MODES as ORDERS
from ..design import WIDTHS

HERE = Path(__file__).resolve().parent
PLAN = HERE / "plan.md"
LOCK = HERE / "projects.json"
TOP = old.TOP
MODES = tuple(f"{m}-f{w}" for m, w in product(ORDERS, WIDTHS))
EXTRA = 512
BATCH = 2 + (v.N + 3 * 66) * 4
CASES = e.CASES + EXTRA + BATCH
CHECKS = e.CHECKS + EXTRA * 29 + BATCH * 108
SIGNATURE = f"PASS trials={CASES} checks={CHECKS} guards=18"


def split(label):
    require(label in MODES, "unsupported F layout")
    base, width = label.rsplit("-f", 1)
    return base, int(width)


def vectors(base, width):
    # Embed only raw stimuli. The Verilog testbench computes all response bytes.
    stream = [(identity.A, identity.Q, identity.Q, 0, i) for i in identity.SLOTS]
    for _, _, row in v.cases(base, width):
        for arm in (0, 128, 64, 192):
            stream.append((row.a, *row.loaded, row.carry, row.control | arm))
    require(len(stream) == BATCH, "shot count")
    return stream


def bench(base, width):
    body = e.testbench(base, "matched")
    body, n = re.subn(r"(8'h1a,8'h)e([01248])", r"\g<1>f\g<2>", body)
    require(n >= 8 and "8'h1a,8'he" not in body, "version checks")
    body = old.replace(
        body,
        "full={1'b0,a}+{1'b0,q[j]}+advanced;",
        "full={1'b0,a}+{1'b0,decode(q[j],ctrl[2+j])}+advanced;",
    )
    procedures = (HERE / "stopped.sv").read_text("ascii")
    mask = f"32'h{(1 << width) - 1:08x}"
    procedures = old.replace(procedures, "LOW_BITS", mask)
    body = old.replace(
        body, "    task automatic trial(", procedures + "\n    task automatic trial("
    )
    words = []
    for a, q0, q1, c, ctrl in vectors(base, width):
        words.append(
            f"        stopped(32'h{a:08x},32'h{q0:08x},32'h{q1:08x},1'b{c},8'h{ctrl:02x});"
        )
    old_test = f"        if(trials!={e.CASES} || checks!={e.CHECKS} || guards!=18)"
    extra = """        // All settings at each starting carry, including independent loads.
        for(k=0;k<512;k=k+1)
            trial(32'hadac0179^(k*17),32'h7fd9bb28+(k*997),k[8],k[7:0],k[8]^k[4]);
        // Fixed stopped-bank probes. The second read must not use an extra edge.
"""
    return old.replace(
        body,
        old_test,
        extra
        + "\n".join(words)
        + f"\n        if(trials!={CASES} || checks!={CHECKS} || guards!=18)",
    )


def instructions(text, label):
    base, width = split(label)
    raw = old.replace(
        text, "# Version E. " + base + "-matched", "# Version F. " + label
    )
    raw = old.replace(raw, "A plus its stored Q", "A plus the decoded Q")
    raw = old.replace(
        raw,
        "Bits 0 to 3 enable Direct, Neural, Skip 8 and Stagger in that order even after exchanging the lanes. The two absent methods have no lane.",
        "Bits 0 and 1 enable Direct and Neural by method. Low bits 2 and 3 enable decoding in physical lanes 0 and 1 respectively when clear.",
    )
    raw = re.sub(r"\bE([01248])\b", r"F\1", raw)
    start, end = (
        raw.index("## Identify this control"),
        raw.index("## External hardware"),
    )
    word = identity.signatures(1)[mapping.name(base, width)]
    return (
        raw[:start]
        + f"""## Identify this control

This isolated layout protects the low {width} positions per word. With decoding enabled, the adder uses the stored word XOR {(1 << width) - 1:08X}. Raw reads and disabled lanes expose storage directly. A successful capture writes an unencoded result. Reset and reload each transaction.

For the first diagnostic take A = {identity.A:08X} and load {identity.Q:08X} in both lanes with carry zero. Use setting 01 twice. Require status F1, then two C1 edges with data AD and a stopped scan. Expect {word & 0xFFFFFFFF:08X} and {word >> 32:08X} in physical word order, status F4, count 00 and token AD. Repeat from reset with 02 and the reciprocal lane enabled. The F status alone cannot identify the protection width, physical assignment or a correct clock.

"""
        + raw[end:]
    )


def files(label):
    base, width = split(label)
    parent = base + "-matched"
    source = e.files(parent)
    expected = json.loads(e.LOCK.read_bytes())["inputs"][parent]["files"]
    require(
        {k: digest(vv.encode()) for k, vv in source.items()} == expected,
        "different E parent",
    )
    source["src/project.v"] = mapping.source(base, width).decode("ascii")
    source["test/tb.sv"] = bench(base, width)
    source["test/xunit.py"] = old.replace(
        source["test/xunit.py"], e.SIGNATURE, SIGNATURE
    )
    source["info.yaml"] = old.replace(
        source["info.yaml"], "Silicon Verdict " + parent, "Silicon Verdict " + label
    )
    source["docs/info.md"] = instructions(source["docs/info.md"], label)
    require(
        'tiles: "1x1"' in source["info.yaml"]
        and f'top_module: "{TOP}"' in source["info.yaml"],
        "tile",
    )
    opts = json.loads(source["src/config.json"])
    require(
        opts["CLOCK_PERIOD"] == 125 and opts["PL_TARGET_DENSITY_PCT"] == 82,
        "physical controls",
    )
    return {name: value.encode() for name, value in source.items()}


def hashes(label):
    return {name: digest(body) for name, body in files(label).items()}


def manifest():
    inputs = {}
    for mode in MODES:
        base, width = split(mode)
        net, record = mapping.recover(mapping.RECORDS, base, width)
        filesums = hashes(mode)
        require(
            filesums["src/project.v"] == record["source"]
            and digest(net) == record["net"],
            "registered source",
        )
        inputs[mode] = {
            "files": filesums,
            "width": width,
            "methods": [old.PROGRAMS[i] for i in old.methods(base)],
            "pre_route_network": record["net"],
        }
    return formatted(
        {
            "schema": "sv-f-layout-1",
            "decision": "HOLD",
            "physical": False,
            "approved": False,
            "top": TOP,
            "plan": digest(PLAN.read_bytes()),
            "forecast": digest((HERE / "forecast.json").read_bytes()),
            "project_parent": mapping.REGISTRATION,
            "flow": "3.1.0rc1",
            "PDK": "ihp-sg13cmos5l",
            "pdk_revision": "e73adb4045731ddec21634146d536380057f6a26",
            "density": 82,
            "clock_ns": 125,
            "signature": SIGNATURE,
            "inputs": inputs,
        }
    )


def stage(mode, folder):
    current = manifest()
    require(current == LOCK.read_bytes(), "locked layout or prediction changed")
    raw = files(mode)
    require(
        folder.absolute() == folder.resolve() and not folder.is_symlink(),
        "new real output path",
    )
    folder.mkdir(parents=True, exist_ok=False)
    for name, body in raw.items():
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as f:
            f.write(body)
    require(
        {
            str(x.relative_to(folder)): digest(x.read_bytes())
            for x in folder.rglob("*")
            if x.is_file()
        }
        == json.loads(current)["inputs"][mode]["files"],
        "staged bytes",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--register", action="store_true")
    action.add_argument("--stage", choices=MODES)
    parser.add_argument("--out", type=Path, default=old.ROOT / "build/encoded-layout")
    opt = parser.parse_args()
    if opt.register:
        current = manifest()
        with LOCK.open("xb") as stream:
            stream.write(current)
    if opt.stage:
        stage(opt.stage, opt.out / opt.stage)
    else:
        require(LOCK.read_bytes() == manifest(), "different registration")
    print(digest(LOCK.read_bytes()), len(MODES), "F projects, HOLD")
