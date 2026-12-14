"""Bind each original routed, powered netlist to the separate delivery gate graph."""

import argparse
import json
import re
import subprocess
from collections import Counter

from manufacturing.records import REPOSITORY, REV, TOP, digest, formatted, require, tree

from .schematic import BASE, CDL, DEFAULT, HERE, INSTANCE, SPICE, library, netlist, stage

CURRENT = HERE.parents[1]
MODELS = (
    "sv1",
    "counter_two",
    "dual",
    "toggle_area",
    "toggle_delay",
    "practice",
    "plain",
    "ring",
    "phase_two",
    "phase_four_area",
    "phase_four",
)
PNL = f"final/pnl/{TOP}.pnl.v"
GDS = f"submission/{TOP}.gds"
GATES = f"submission/{TOP}.v"


def binding(label):
    require(label in MODELS, "unexpected model")
    if label == "practice":
        folder = CURRENT / "benchmark" / "rehearsal"
        source = json.loads((folder / "physical.json").read_bytes())["evidence"]
        p = folder / "implementation.json"
    elif label.startswith("toggle_"):
        source = None
        p = CURRENT / "characterization" / "toggle" / label[7:] / "implementation.json"
    else:
        source = None
        p = (
            CURRENT
            / "manufacturing"
            / "comparison"
            / (("reference" if label == "sv1" else label) + ".json")
        )
    rec = json.loads(p.read_bytes())
    require(
        rec["physical"] is rec["submission_allowed"] is False
        and rec["evidence"] == "asic_implementation"
        and rec["process"]["PDK_VERSION"] == REV
        and rec["process"]["PDK"] == "ihp-sg13cmos5l",
        "wrong source or process",
    )
    require(
        bool(rec.get("electrical_exceptions")) == (label == "phase_four"),
        "electrical screen",
    )
    return (source or rec["tree"]), rec


def compare_logic(pnl, gates, cells):
    powered, _, _ = netlist(pnl, cells)
    names = set()
    text = gates.decode()
    for typ, instance, body in re.findall(
        rf"^ (sg13cmos5l_\w+) ({INSTANCE})\s*\(([^;]*)\);", text, re.MULTILINE
    ):
        instance = instance.removeprefix("\\")
        require(
            instance not in names and instance in powered, "unknown or repeated gate"
        )
        names.add(instance)
        pairs = re.findall(r"\.(\w+)\(([^()]*)\)", body)
        endpoints = {key: wire.strip().removeprefix("\\") for key, wire in pairs}
        require(len(endpoints) == len(pairs), "repeated terminal")
        kind, nets = powered[instance]
        subset = {
            k: v
            for k, v in nets.items()
            if k not in ("VDD", "VSS") and not v.startswith("__floating_")
        }
        require(
            typ == kind and endpoints == subset, "delivery gate differs " + instance
        )
    require(
        names == powered.keys() and len(names) == text.count("sg13cmos5l_"),
        "incomplete gate graph",
    )
    suffix = r"^ assign [^;]+;$"
    assigns = re.findall(suffix, text, re.MULTILINE)
    require(
        len(assigns) == 16
        and sorted(assigns) == sorted(re.findall(suffix, pnl.decode(), re.MULTILINE)),
        "output aliases changed",
    )
    return len(names)


def original(label, fetch):
    key, rec = binding(label)
    if fetch:
        files = tree(key, True)

        def read(name):
            return files[name]
    else:

        def read(name):
            return subprocess.check_output(["git", "show", key + ":" + name])

    manifest = read("manifest.json")
    meta = json.loads(manifest)
    require(
        meta["html_url"] == rec["run"]
        and meta["conclusion"] == "success"
        and rec["run"].startswith(REPOSITORY + "/actions/runs/"),
        "source run mismatch",
    )
    payload = {k: read(k) for k in (PNL, GDS, GATES)}
    require(
        all(meta["files"][k] == digest(data) for k, data in payload.items()),
        "source digest",
    )
    require(
        meta["files"][GDS] == rec["gds_sha256"]
        and meta["files"][GATES] == rec.get("netlist", rec.get("netlist_sha256")),
        "different product",
    )
    return payload


def acquire():
    """Only two checked library views are necessary for a schematic rebuild."""
    from characterization.library import CMOS, FIVE, check_files

    require(FIVE["commit"] == REV, "different PDK")
    check_files(
        dict(
            FIVE,
            files={
                "cdl/sg13cmos5l_stdcell.cdl": CDL,
                "spice/sg13cmos5l_stdcell.spice": SPICE,
            },
        ),
        True,
        CMOS,
    )


def prepare(label, lib=DEFAULT, fetch=False):
    files = original(label, fetch)
    raw = lib.read_bytes()
    cdl = (lib.parents[1] / "cdl/sg13cmos5l_stdcell.cdl").read_bytes()
    n = compare_logic(files[PNL], files[GATES], library(raw))
    data = stage(files[PNL], files[GDS], raw, cdl, BASE / label)
    require(n == data["instances"], "gate count drift")
    print(
        label,
        "compared gate instances",
        n,
        "placed device calls",
        Counter(data["devices_with_multiplicity"]).total(),
        "inventory",
        digest(formatted(data)),
        flush=True,
    )
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    opt = p.parse_args()
    if opt.fetch:
        acquire()
    for v in MODELS:
        prepare(v, fetch=opt.fetch)
