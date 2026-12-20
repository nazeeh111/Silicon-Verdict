"""Run unmodified hierarchical LVS and block DRC on authenticated feedback macros."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from manufacturing.devices import drc, run
from manufacturing.devices import schematic as sc
from manufacturing.devices.sources import GATES, GDS, PNL, compare_logic
from manufacturing.records import REV, digest, formatted, require

from .evidence import inputs, record
from .policies import STRATEGY
from .stage import BASE, OUT


def sources(mode):
    if mode.startswith(("carry", "offset")):
        from asic.carryline import devices as lines
        require(mode in lines.LAYOUTS, "unknown data-line macro")
        return lines.RECORDS, lines.record, lines.inputs
    if mode in ("four", "exchange4", "fourwide", "exchange4wide"):
        from asic.fourway import delivery
        return delivery.DEVICES, delivery.record, delivery.inputs
    if mode in ("mixed", "swapped"):
        from asic.mixed import delivery
        return delivery.DEVICES, delivery.record, delivery.inputs
    if mode in ("mask", "maskwide"):
        from asic.product import delivery
        return delivery.DEVICES, delivery.record, delivery.inputs
    if mode in ("base", "exchange"):
        from asic.deployment import delivery
        return delivery.DEVICES, delivery.record, delivery.inputs
    if mode == "two":
        # Use the DSP source lock, leaving the checker and device deck identical.
        from asic.recurrence import evidence
        return evidence.BASE / "silicon-checks", evidence.record, evidence.inputs
    return BASE / "silicon-checks", record, inputs


def view(mode, fetch=False, initial=False):
    root, design, archives = sources(mode)
    source = design(mode, fetch)[0]
    _, _, objects, _ = archives(mode)
    p = objects[PNL]
    g = objects[GDS]
    path = root / (mode + ".json")
    if initial:
        spice = sc.DEFAULT
        cdl = spice.parents[1] / "cdl/sg13cmos5l_stdcell.cdl"
        cells = sc.schematic_library(spice.read_bytes(), cdl.read_bytes())
        instances, _, opens = sc.netlist(p, cells)
        count = compare_logic(p, objects[GATES], cells)
        require(count == len(instances), "missing placed gates")
        from collections import Counter

        total = Counter()
        for kind, _ in instances.values():
            total.update(cells[kind][1])
        info = {
            "gds": digest(g),
            "pnl": digest(p),
            "gates": digest(objects[GATES]),
            "instances": count,
            "devices": dict(total),
            "opens": sorted(opens),
            "run": source["run"],
            "physical": False,
        }
        root.mkdir(exist_ok=True)
        with path.open("xb") as out:
            out.write(formatted(info))
    data = json.loads(path.read_bytes())
    require(
        (digest(g), digest(p), digest(objects[GATES]), source["run"])
        == (data["gds"], data["pnl"], data["gates"], data["run"]),
        "GDS or schematic mismatch",
    )
    return data, source, objects


def build(mode, pdk, fetch, skip_tools):
    panel, source, files = view(mode, fetch)
    if skip_tools:
        spice = sc.DEFAULT
    else:
        deck, spice = run.setup(pdk)
        subprocess.run(["git", "-C", pdk, "diff", "--exit-code", "HEAD"], check=True)
    root = OUT / mode / "device-check"
    root.mkdir(parents=True, exist_ok=True)
    cdl = spice.parents[1] / "cdl/sg13cmos5l_stdcell.cdl"
    cells = sc.schematic_library(spice.read_bytes(), cdl.read_bytes())
    n = compare_logic(files[PNL], files[GATES], cells)
    require(n == panel["instances"], "delivery-side coverage")
    label = "accumulator_" + mode
    working = sc.BASE / label
    info = sc.stage(
        files[PNL],
        files[GDS],
        spice.read_bytes(),
        cdl.read_bytes(),
        working,
        expected_counts=panel["devices"],
    )
    require(
        info["floating_outputs"] == panel["opens"] and info["instances"] == n,
        "pin inventory",
    )
    print(
        "Agrees with authenticated product",
        label,
        n,
        info["devices_with_multiplicity"],
        flush=True,
    )
    if skip_tools:
        return
    run.one(label, info, deck, "deep")
    for k in ("inventory", "deep"):
        shutil.copyfile(working / (k + ".json"), root / (k + ".json"))
    result = drc.record(label, pdk, False, delivered=(source, files[GDS]))
    print("DRC", result["markers"], result["violations"], flush=True)
    (root / "drc.json").write_bytes(formatted(result))
    audit(mode, root)


def audit(mode, folder=None):
    root = sources(mode)[0]
    panel = json.loads((root / (mode + ".json")).read_bytes())
    if folder is None:
        folder = root / mode
        receipt = json.loads((folder / "manifest.json").read_bytes())
        require(
            receipt["path"] == ".github/workflows/accumulator-devices.yml"
            and receipt["conclusion"] == "success"
            and receipt["files"]
            == {
                "audit/" + k + ".json": digest((folder / (k + ".json")).read_bytes())
                for k in ("inventory", "deep", "drc")
            },
            "different physical check workflow",
        )
    inv = (folder / "inventory.json").read_bytes()
    stock = json.loads(inv)
    comp = json.loads((folder / "deep.json").read_bytes())
    rules = json.loads((folder / "drc.json").read_bytes())
    require(
        panel["gds"] == stock["gds_sha256"] == rules["gds"]
        and panel["pnl"] == stock["pnl_sha256"]
        and stock["devices_with_multiplicity"] == panel["devices"]
        and stock["instances"] == panel["instances"]
        and stock["floating_outputs"] == panel["opens"]
        and stock["revision"] == REV
        and stock["physical"] is stock["authorization"] is False,
        "different inventory",
    )
    require(
        comp["inventory_sha256"] == digest(inv)
        and comp["mode"] == "deep"
        and comp["pdk"] == REV
        and comp["tool"] == run.TOOL
        and comp["deck"] == run.DECK
        and comp["authorized"] is comp["physical"] is False
        and set(comp["results"]) == set(sc.FAULTS)
        and all(x["match"] is (k == "reference") for k, x in comp["results"].items()),
        "LVS controls",
    )
    require(
        rules["design"] == "accumulator_" + mode
        and rules["run"] == panel["run"]
        and rules["tool"] == run.TOOL
        and rules["runner"] == drc.RUNNER
        and rules["main_deck"] == drc.MAIN
        and rules["physical"] is rules["authorized"] is False
        and rules["decision"] == "HOLD"
        and rules["revision"] == REV
        and rules["markers"]
        == sum(sum(v.values()) for v in rules["violations"].values())
        and rules["markers_present"] is (rules["markers"] > 0)
        and rules["runner_exit"] == int(rules["markers"] > 0),
        "block DRC tally",
    )
    print(
        mode,
        sum(panel["devices"][k] for k in ("sg13_lv_nmos", "sg13_lv_pmos")),
        "transistors including multiplicity.",
        panel["devices"].get("dantenna", 0) + panel["devices"].get("dpantenna", 0),
        "antenna diodes.",
        "Hierarchical match, both mutations rejected.",
        rules["markers"],
        "DRC markers. HOLD.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=[*STRATEGY, "two", "base", "exchange", "mask", "maskwide", "mixed", "swapped", "four", "exchange4", "fourwide", "exchange4wide", "carryspan", "carryflipspan", "carryjoint", "carryflipjoint", "carryjoint60", "carryflipjoint60", "carryspace", "carryflipspace", "carrysquare", "carryflipsquare", "carryseven", "carryflipseven", "offset", "offsetwide", "offsetswapwide", "carrytile", "carryfliptile", "carryrace", "carryfliprace", "carrybase", "carryflipbase"])
    group = p.add_mutually_exclusive_group()
    group.add_argument("--pin", action="store_true")
    group.add_argument("--pdk", type=Path)
    group.add_argument("--schematic", action="store_true")
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    if args.pin:
        view(args.mode, args.fetch, True)
    elif args.pdk or args.schematic:
        build(
            args.mode,
            args.pdk.resolve() if args.pdk else None,
            args.fetch,
            args.schematic,
        )
    else:
        audit(args.mode)
