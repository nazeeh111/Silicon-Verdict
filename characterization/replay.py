"""Replay routing from compressed evidence, or rerun the C++ search."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from library import HERE, ROOT, verify
from macro import CHIP
from guard import strict, require_checks, fingerprint

RECORDS = HERE / "results"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_frozen(label, d):
    expected = strict((RECORDS / (label + ".json")).read_text())
    actual = strict((d / "integrity.json").read_text())
    require_checks(actual, fingerprint(d))
    for field in (
        "sha256",
        "probed",
        "expected_nets",
        "observed_clusters",
        "metal_checks",
        "screen_errors",
        "physical_instances",
        "shorts",
        "opens",
        "unmapped",
    ):
        if expected[field] != actual[field]:
            raise ValueError(f"{label} mismatch at {field}")
    for field in ("design.json", "tree.txt", "pins.json", "tracks.in", "placed.def"):
        if expected["inputs"][field] != digest(d / field):
            raise ValueError(f"changed {field}")
    print(label, "verified experimental stream", actual["sha256"], flush=True)


def routes(label, search):
    d = CHIP / label
    expected = strict((RECORDS / (label + ".json")).read_text())
    recorded = expected["inputs"]
    for f in ("design.json", "pins.json", "tracks.in", "placed.def"):
        if digest(d / f) != recorded[f]:
            raise ValueError(f"{label} {f} changed before route replay")
    tree = d / "tree.txt"
    if search:
        with (d / "tracks.in").open("rb") as src, tree.open("wb") as dest:
            subprocess.run(
                [str(CHIP.parent / "router")], cwd=d, stdin=src, stdout=dest, check=True
            )
    else:
        with gzip.open(RECORDS / (label + ".tree.gz"), "rb") as stream:
            raw = stream.read(12_000_000)
        if hashlib.sha256(raw).hexdigest() != recorded["tree.txt"]:
            raise ValueError("tree mismatch")
        tree.write_bytes(raw)
    if digest(tree) != recorded["tree.txt"]:
        raise ValueError(f"{label} routing differs")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reroute", action="store_true")
    p.add_argument(
        "--frozen", action="store_true", help="use the archived integrated cell netlist"
    )
    p.add_argument("--layout", choices=["paired", "swapped", "both"], default="both")
    p.add_argument(
        "--assembly-only",
        action="store_true",
        help="expect a freshly checked mapped chip from macro.py",
    )
    args = p.parse_args()
    if args.frozen and args.assembly_only:
        p.error("--frozen and --assembly-only select different netlist inputs")
    verify()

    def run(name, *flags):
        subprocess.run([sys.executable, str(HERE / name), *flags], check=True, cwd=ROOT)

    if not args.assembly_only:
        run("macro.py", *(["--frozen"] if args.frozen else []))
    certificate = json.loads((CHIP / "audit.json").read_text())
    if (
        certificate["source_sha256"] != digest(ROOT / "src/project.v")
        or certificate["netlist_sha256"] != digest(CHIP / "chip.v")
        or certificate["test_sha256"] != digest(ROOT / "test/tb.sv")
        or certificate["model_manifest_sha256"] != digest(HERE / "cmos5l.json")
    ):
        raise ValueError("integration receipt drift")
    run("layout.py")
    run("access.py")
    if args.reroute:
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-O3",
                str(HERE / "route.cpp"),
                "-o",
                str(CHIP.parent / "router"),
            ],
            check=True,
        )
    for label in ["paired", "swapped"] if args.layout == "both" else [args.layout]:
        d = CHIP / label
        routes(label, args.reroute)
        run("parasitics.py", label, "--rebuild")
        verify_frozen(label, d)
        if strict((d / "parasitics.json").read_text()) != strict(
            (RECORDS / (label + "-rc.json")).read_text()
        ):
            raise ValueError("parasitic summary mismatch")
        expected = strict((RECORDS / "spef.json").read_text())
        if digest(d / "study.spef") != expected[label]:
            raise ValueError("parasitic network mismatch")
        if (d / "lanes.csv").read_bytes() != (
            RECORDS / (label + "-lanes.csv")
        ).read_bytes():
            raise ValueError("routed timing mismatch")


if __name__ == "__main__":
    main()
