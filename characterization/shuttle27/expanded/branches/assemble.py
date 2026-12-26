"""Construct candidate panels using the pinned designs, controls and TT templates."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import native, panel
from ..relocation import capacity, carrier
from . import menu, menu_check, place

SCHEDULE = "f31c4723a7ecf97e63355a87b9d1ca3261c84aa9d8c5ab780c30c7b356d04d52"


def selected():
    data = menu.checked()
    require(digest(menu.FILE.read_bytes()) == SCHEDULE, "different contingencies")
    return data


def control_inputs(addresses):
    selection = tuple(zip(addresses, capacity.SIZES, strict=True))
    return {
        "tt_defs.vh": panel.local_defs(),
        "tt_user_module.v": panel.local_slots(selection),
        "modules.yaml": native.modules(selection),
        "probe.svh": panel.probes(addresses),
    }


def validate_source(tt, free):
    platform = native.sources(tt)
    require(
        native.check_shapes(tt, platform) == 4
        and native.compare(platform.placer, tt.ModuleSlot, free) == 11200
        and native.enumerate_mirrors(platform.placer, tt.ModuleSlot, free)
        == (38000, 712800),
        "upstream and local inventories differ",
    )


def realize(tt, root, addresses, free, files):
    config = (panel.s.CACHE / "mux/cfg" / panel.s.CFG).resolve()
    reported = tt.TinyTapeout(
        str(config), str((root / "modules.yaml").resolve())
    ).placer
    footprint = place.grid.GRID - reported.pgrid_free - place.grid.SYSTEM
    require(
        len(reported.lgrid) == len(reported.pgrid) == 10
        and footprint <= free
        and len(footprint) == 14,
        "occupied",
    )
    expected = menu.coverage(addresses, free)
    require(
        expected == {place.grid.address(p) for p in footprint}, "different set of sites"
    )
    for a, w in zip(addresses, capacity.SIZES, strict=True):
        module = reported.lgrid[divmod(a, 32)]
        require(
            module.name == f"trial{a}"
            and (module.width, module.height) == (w, w)
            and module.pg_vdd_module == f"tt_pg_1v5_ll_{w}",
            "upstream moved a module",
        )
    panel.upstream(root, files)
    return {
        "sites": sorted(expected),
        "roles": list(addresses),
        "original": {
            k: digest((root / ("native-" + k)).read_bytes())
            for k in ("tt_defs.vh", "tt_user_module.v")
        },
        "local": {
            k: digest(files[k])
            for k in ("tt_defs.vh", "tt_user_module.v", "probe.svh", "modules.yaml")
        },
    }


def write(root, files):
    root.mkdir(parents=True, exist_ok=False)
    for k, data in files.items():
        with (root / k).open("xb") as fp:
            fp.write(data)


def prepared(root, fetch=False):
    """Rebuild the ten fallbacks and the preferred selector configuration."""
    table = selected()
    menu_check.verify(table)
    free = place.free_grid()
    tt = native.tool(fetch)
    validate_source(tt, free)
    root.mkdir(parents=True, exist_ok=False)
    native_checks = []
    for j, addresses in enumerate([table["preferred"], *table["disjoint"]]):
        folder = root / f"candidate-{j:02d}"
        files = control_inputs(addresses)
        write(folder, files)
        native_checks.append(realize(tt, folder, addresses, free, files))
        print("Verified", j, addresses, flush=True)
    return {
        **place.HOLD,
        "placement": menu.PROOF,
        "menu": SCHEDULE,
        "templates": native_checks,
    }


def macros(addresses, fetch=False):
    """Rename only the isolated design hierarchy of the changed pairs."""
    data, rows, _ = carrier.circuits(fetch)
    modified = []
    for name, target, old in zip(panel.MODES, addresses, rows, strict=True):
        require(old["name"] == name, "role order")
        if old["address"] != target:
            start = f"trial{old['address']}".encode()
            end = f"trial{target}".encode()
            for prefix in ("gate-", "rtl-"):
                key = prefix + name + ".v"
                base = data[key]
                require(start in base and end not in base, "ambiguous hierarchy")
                changed = base.replace(start, end)
                require(changed.replace(end, start) == base, "irreversible name change")
                data[key] = changed
            modified.append(name)
    require(modified == list(panel.MODES[4:]), "unexpected modified modules")
    return data, rows


def build(root, fetch=False, upstream=False):
    panel.s.restore(fetch)
    addresses = selected()["preferred"]
    free = place.free_grid()
    area = menu.coverage(addresses, free)
    files, rows = macros(addresses, fetch)
    wiring = control_inputs(addresses)
    files.update(wiring)
    files["rom.vmem"] = "".join(f"{j ^ 165:02x}\n" for j in range(256)).encode("ascii")
    files["testbench.sv"] = carrier.bench()
    tests, reference, preloads = carrier.expectations()
    files.update(tests)
    write(root, files)
    if upstream:
        native_info = realize(native.tool(), root, addresses, free, wiring)
    else:
        native_info = None
    record = {
        **place.HOLD,
        "commit": menu.REGISTERED,
        "protocol": menu.PLAN,
        "placement": menu.PROOF,
        "templates": panel.s.PIN,
        "addresses": addresses,
        "sites": sorted(area),
        "modules": [
            {**old, "address": a} for a, old in zip(addresses, rows, strict=True)
        ],
        "files": {k: digest(v) for k, v in files.items()},
        "reference": digest(reference),
        "preload": digest(preloads),
    }
    manifest = formatted(record)
    with (root / "assembly.json").open("xb") as fp:
        fp.write(manifest)
    print("Assembly", digest(manifest), len(reference), len(preloads), flush=True)
    return record, native_info, reference, preloads


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("folder", type=Path)
    args.add_argument("--menu", action="store_true")
    args.add_argument("--fetch", action="store_true")
    args.add_argument("--native", action="store_true")
    opts = args.parse_args()
    if opts.menu:
        record = prepared(opts.folder, opts.fetch)
        with (opts.folder / "placement.json").open("xb") as out:
            out.write(formatted(record))
        print("TTPlacement", json.dumps(record, sort_keys=True, separators=(",", ":")))
    else:
        build(opts.folder, opts.fetch, opts.native)
