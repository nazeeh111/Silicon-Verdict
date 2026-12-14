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


def measure(payload):
    WORK.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=WORK, ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        shape, rect = compute.project(LABEL, payload, folder)
        exe = compute.compile_grid(folder)
        result = compute.apply(exe, shape["width_nm"], shape["height_nm"], rect)
    require(result["drawn_nm2"] == shape["metals_nm2"]["M2"], "metal count changed")
    return dict(
        gds=digest(payload),
        design=LABEL,
        reader=run.TOOL,
        plan=digest((compute.HERE / "plan.md").read_bytes()),
        physical=False,
        approved=False,
        **shape,
        **result,
    )


def check(source, inv, report, rules, bound):
    result = audit.validate_comparison(source, inv, report)
    require(
        rules["run"] == source["run"]
        and rules["design"] == bound["design"] == LABEL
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


def build(fetch=False, pdk=None):
    source, files, _ = inspect(fetch)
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
    directory = schematic.BASE / LABEL
    inv = schematic.stage(
        files[PNL], files[GDS], spice.read_bytes(), cdl.read_bytes(), directory
    )
    require(
        count == inv["instances"] and source["gds_sha256"] == inv["gds_sha256"],
        "netlist coverage",
    )
    print(count, "placements", inv["devices_with_multiplicity"], flush=True)
    results = {"inventory": inv, "bound": measure(files[GDS])}
    print("Rectangular M2 fill limit", results["bound"]["decision"], flush=True)
    if pdk:
        run.one(LABEL, inv, deck, "deep")
        results["deep"] = json.loads((directory / "deep.json").read_bytes())
        top = drc.OUT / LABEL
        top.mkdir(parents=True, exist_ok=False)
        rules = drc.run_deck(LABEL, pdk, top, source["run"], files[GDS])
        results["drc"] = rules
        print("Reported violations", rules["violations"])
        check(source, inv, results["deep"], rules, results["bound"])
    destination = WORK / "devices"
    destination.mkdir(parents=True, exist_ok=True)
    for name, doc in results.items():
        path = name + ".json"
        payload = formatted(doc)
        expected = SOURCE / path
        if expected.is_file():
            require(payload == expected.read_bytes(), "different " + path)
        (destination / path).write_bytes(payload)
        print(path, digest(payload))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--pdk", type=Path, help="pinned PDK checkout for full KLayout invocation"
    )
    args = cli.parse_args()
    build(args.fetch, args.pdk.resolve() if args.pdk else None)
