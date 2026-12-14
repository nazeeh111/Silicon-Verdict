"""Check the exact calibration macro with hierarchical LVS, full public rules and an M2 fill bound."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .calibration import REPORTS, WORK, inspect
from .density import compute
from .devices import audit, drc, run, schematic
from .devices.sources import GATES, GDS, PNL, acquire, compare_logic
from .records import REV, digest, formatted, require

LABEL = "practice_calibration"
SOURCE = REPORTS / "devices"
FILES = ("inventory", "deep", "drc", "bound")


def measure(payload, *, label=LABEL, work=WORK):
    work.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=work, ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        shape, rect = compute.project(label, payload, folder)
        exe = compute.compile_grid(folder)
        result = compute.apply(exe, shape["width_nm"], shape["height_nm"], rect)
    require(result["drawn_nm2"] == shape["metals_nm2"]["M2"], "metal count changed")
    return dict(
        gds=digest(payload),
        design=label,
        reader=run.TOOL,
        plan=digest((compute.HERE / "plan.md").read_bytes()),
        physical=False,
        approved=False,
        **shape,
        **result,
    )


def check(source, inv, report, rules, bound, *, label=LABEL):
    result = audit.validate_comparison(source, inv, report)
    require(
        rules["run"] == source["run"]
        and rules["design"] == bound["design"] == label
        and source["gds_sha256"] == rules["gds"] == bound["gds"]
        and rules["authorized"]
        is rules["physical"]
        is bound["physical"]
        is bound["approved"]
        is False
        and rules["revision"] == REV
        and rules["tool"] == bound["reader"] == run.TOOL
        and rules["runner"] == drc.RUNNER
        and rules["main_deck"] == drc.MAIN
        and rules["decision"] == "HOLD"
        and "diagnostic_only" not in rules
        and rules["protocol"] == digest((schematic.HERE / "drc-plan.md").read_bytes())
        and rules["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
        and rules["markers"]
        == sum(sum(v.values()) for v in rules["violations"].values())
        and rules["markers_present"] is (rules["markers"] > 0)
        and rules["runner_exit"] == int(rules["markers"] > 0),
        "block rule review",
    )
    area = bound["width_nm"] * bound["height_nm"]
    upper = bound["drawn_nm2"] + min(bound["rows_nm2"], bound["columns_nm2"])
    require(
        bound["plan"] == digest((compute.HERE / "plan.md").read_bytes())
        and bound["drawn_nm2"] == bound["metals_nm2"]["M2"]
        and 0 < upper <= area
        and bound["upper_nm2"] == upper
        and bound["decision"]
        == ("insufficient" if upper * 100 < area * 35 else "inconclusive"),
        "different density model",
    )
    print(
        result["placed"],
        "placed device calls, both schematic faults localized,",
        rules["markers"],
        "rule markers. HOLD.",
    )
    return result


def validate(*, raw=False, fetch=False):
    from .calibration import PUBLIC
    from .records import tree

    manifest = (REPORTS / "devices-receipt.json").read_bytes()
    require(
        digest(manifest)
        == "ae0cc07e1e0e1d533c234b20718108c0d34de87d5f2f500534d96034ffb54e0d",
        "different device receipt",
    )
    files = {name: (SOURCE / (name + ".json")).read_bytes() for name in FILES}
    doc = json.loads(manifest)
    require(
        doc["path"] == ".github/workflows/calibration-devices.yml"
        and doc["conclusion"] == "success"
        and doc["files"]
        == {
            "audit/" + name + ".json": digest(payload)
            for name, payload in files.items()
        },
        "different device records",
    )
    if raw or fetch:
        originals = tree("0fcb78110c66e42701ef879254f6b97b463da558", fetch)
        require(
            originals["manifest.json"] == manifest
            and all(
                originals["audit/" + name + ".json"] == payload
                for name, payload in files.items()
            ),
            "wrong device archive",
        )
    return check(
        json.loads(PUBLIC.read_bytes()), *(json.loads(files[v]) for v in FILES)
    )


def build(fetch=False, pdk=None):
    source, files, _ = inspect(fetch)
    return build_single(LABEL, source, files, WORK, SOURCE, pdk, fetch)


def build_single(label, source, files, work, reference, pdk, fetch):
    """Apply the original full-device tests to a separately bound stream."""
    if pdk:
        deck, spice = run.setup(pdk)
        subprocess.run(["git", "-C", pdk, "diff", "--exit-code", "HEAD"], check=True)
    else:
        if fetch:
            acquire()
        spice = schematic.DEFAULT
    cdl = spice.parents[1] / "cdl/sg13cmos5l_stdcell.cdl"
    cells = schematic.schematic_library(spice.read_bytes(), cdl.read_bytes())
    count = compare_logic(files[PNL], files[GATES], cells)
    directory = schematic.BASE / label
    inv = schematic.stage(
        files[PNL], files[GDS], spice.read_bytes(), cdl.read_bytes(), directory
    )
    require(
        count == inv["instances"] and source["gds_sha256"] == inv["gds_sha256"],
        "netlist coverage",
    )
    print(count, "placements", inv["devices_with_multiplicity"], flush=True)
    results = {"inventory": inv, "bound": measure(files[GDS], label=label, work=work)}
    print("Rectangular M2 fill limit", results["bound"]["decision"], flush=True)
    if pdk:
        run.one(label, inv, deck, "deep")
        results["deep"] = json.loads((directory / "deep.json").read_bytes())
        top = drc.OUT / label
        top.mkdir(parents=True, exist_ok=False)
        rules = drc.run_deck(label, pdk, top, source["run"], files[GDS])
        results["drc"] = rules
        print("Reported violations", rules["violations"])
        check(source, inv, results["deep"], rules, results["bound"], label=label)
    destination = work / "devices"
    destination.mkdir(parents=True, exist_ok=True)
    for name, doc in results.items():
        path = name + ".json"
        payload = formatted(doc)
        expected = reference / path
        if expected.is_file():
            require(payload == expected.read_bytes(), "different " + path)
        (destination / path).write_bytes(payload)
        print(path, digest(payload))
    return destination


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--pdk", type=Path, help="pinned PDK checkout for full KLayout invocation"
    )
    cli.add_argument(
        "--check",
        action="store_true",
        help="validate the four original records offline",
    )
    args = cli.parse_args()
    if args.check:
        require(args.pdk is None, "use --pdk separately from --check")
        validate(fetch=args.fetch)
    else:
        build(args.fetch, args.pdk.resolve() if args.pdk else None)
