"""Generate the registered version E projects in fresh, isolated directories."""

import argparse
import json
import re
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import stage as parent
from . import design

HERE = design.HERE
TOP = parent.TOP
STUDY = HERE / "layout.md"
LOCK = HERE / "projects.json"
CASES = 576
CHECKS = CASES * 29
SIGNATURE = f"PASS trials={CASES} checks={CHECKS} guards=18"
MODES = tuple(
    f"{base}-{v}"
    for base in ("carrytile", "carryfliptile")
    for v in ("tagged", "matched")
)
TARGET = 82
PROBES = """        // Every lane polarity, both branches and both launch modes,
        // separately on falling and rising launches.
        for(k=0;k<32;k=k+1)
            trial(32'hE8E8E8BC,32'hE8E8E8A3,k[4],{k[3:0],4'hf},0);
"""


def split(mode):
    require(mode in MODES, "unregistered physical layout")
    return mode.split("-")


def testbench(base, variant):
    body = parent.bench(base)
    body, n = re.subn(r"(8'h1a,8'h)d([01248])", r"\g<1>e\g<2>", body)
    require(n >= 8 and "8'h1a,8'hd" not in body, "version checks")
    if variant == "matched":
        body = parent.replace(body, "{32{advanced}}", "{32{advanced ^ ctrl[j+4]}}")
    return parent.replace(
        body,
        "        if(trials!=544 || checks!=15776 || guards!=18)",
        PROBES + f"        if(trials!={CASES} || checks!={CHECKS} || guards!=18)",
    )


def files(mode):
    base, variant = split(mode)
    old = parent.files(base)
    old_hashes = json.loads(parent.LOCK.read_bytes())["inputs"][base]["files"]
    require(
        {k: digest(v.encode()) for k, v in old.items()} == old_hashes, "changed parent"
    )
    new = dict(old)
    new["src/project.v"] = design.rtl(base, variant)
    new["src/config.json"] = parent.replace(
        old["src/config.json"],
        '"PL_TARGET_DENSITY_PCT": 76',
        f'"PL_TARGET_DENSITY_PCT": {TARGET}',
    )
    new["test/tb.sv"] = testbench(base, variant)
    new["test/xunit.py"] = parent.replace(
        old["test/xunit.py"], parent.SIGNATURE, SIGNATURE
    )
    new["info.yaml"] = parent.replace(
        old["info.yaml"], "Silicon Verdict " + base, "Silicon Verdict " + mode
    )
    guide = old["docs/info.md"]
    guide = guide.replace(
        "# One-tile comparison of two 32-bit carry paths",
        "# Version E. " + mode + " on one tile",
    )
    guide = re.sub(r"\bD([01248])\b", r"E\1", guide)
    if variant == "matched":
        guide = parent.replace(
            guide,
            "A bypass copies the carry to all result positions.",
            "The bypass broadcasts the carry with independently selected polarity in each lane.",
        )
        guide = parent.replace(
            guide,
            "Bits 4 and 5 are tags.",
            "Bits 4 and 5 invert the bypass in physical lanes 0 and 1 respectively. They never select arithmetic implementations.",
        )
    explanation = (
        "Expect FFFFFFFF in lane 0 and 00000000 in lane 1."
        if variant == "matched"
        else "Both lanes must return zero."
    )
    guide = parent.replace(
        guide,
        "## External hardware",
        "## Identify this control\n\n"
        "The E tag is shared by the two research variants. In simulation, use A and Q both zero, initial carry one and setting 9F. "
        "Send two C1 edges with data AD and stop the clock. "
        + explanation
        + " Address 19 must read 00 and address 1A must read E4. Check the exact project hash before interpreting any trace.\n\n## External hardware",
    )
    new["docs/info.md"] = guide
    return new


def manifest():
    mapped = json.loads((HERE / "records/maps/proof.json").read_bytes())
    inputs = {}
    for mode in MODES:
        base, variant = split(mode)
        items = files(mode)
        hashes = {n: digest(text.encode()) for n, text in items.items()}
        receipt = json.loads(
            (HERE / "records/maps" / base / (variant + ".json")).read_bytes()
        )
        require(
            hashes["src/project.v"] == receipt["source"]
            and mapped["rows"][base + "/" + variant]["receipt"]
            == digest(formatted(receipt)),
            "different mapped source",
        )
        inputs[mode] = {
            "methods": [parent.PROGRAMS[k] for k in parent.methods(base)],
            "target_density": TARGET,
            "files": hashes,
        }
    return formatted(
        {
            "schema": "sv-bypass-layout-1",
            "decision": "HOLD",
            "physical": False,
            "approved": False,
            "parent": design.FREEZE,
            "plan": digest(STUDY.read_bytes()),
            "inputs": inputs,
            "top": TOP,
            "cases": CASES,
            "checks": CHECKS,
            "guards": 18,
        }
    )


def write(mode, folder):
    require(manifest() == LOCK.read_bytes(), "project lock differs")
    require(folder.resolve() == folder.absolute(), "unsafe output")
    folder.mkdir(parents=True, exist_ok=False)
    for name, value in files(mode).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as w:
            w.write(value.encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    task = parser.add_mutually_exclusive_group()
    task.add_argument("--register", action="store_true")
    task.add_argument("--stage", choices=MODES)
    parser.add_argument("--out", type=Path, default=parent.ROOT / "build/bypass")
    opt = parser.parse_args()
    if opt.register:
        with LOCK.open("xb") as fp:
            fp.write(manifest())
    current = manifest()
    require(current == LOCK.read_bytes(), "changed version E projects")
    if opt.stage:
        write(opt.stage, opt.out / opt.stage)
    print(digest(current), len(MODES), "registered layouts, HOLD")
