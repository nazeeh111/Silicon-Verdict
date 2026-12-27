"""Repeat the released simulations and export lossless replies for independent replay.

The carrier, mapped circuit and FPGA models have separate inventories. A clean
runner generates the bytes. The receiving side can check them again in a
temporary folder without programming a device or opening a serial port.
"""

import argparse
import json
import tempfile
import zlib
from pathlib import Path
from types import SimpleNamespace

from asic.carrytile.bypass import design, simulate
from characterization.library import verify
from fpga.carrytile import joint_read, joint_sim
from manufacturing.records import digest, formatted, require

from .complement import check_event, event_simultaneous, routes

GROUPS = (*routes.GROUPS, "matched", "fpga")
MAPS = design.HERE / "records/maps"


def inventory(group):
    if group in routes.GROUPS:
        return routes.GROUPS[group], (
            "record.json",
            "normal.bin.z",
            "faults.bin.z",
            "pins.hex.z",
        )
    if group == "matched":
        return design.MODES, ("rtl.json", "rtl.z", "mapped.json", "mapped.z")
    require(group == "fpga", "simulation group")
    return joint_read.BANKS, (
        "forecast.json",
        "session.json",
        "session.z",
        "pins.json",
        "pins.z",
    )


def pairs(group, mode):
    modes, names = inventory(group)
    require(mode in modes, "simulation mode")
    for local in names:
        # Keep the zlib payload unchanged. The evidence archive admits
        # .bin for binary files and .json for receipts.
        disk = mode + "-" + (local + ".bin" if local.endswith(".z") else local)
        yield local, disk


def inspect(group, mode, root):
    if group in routes.GROUPS:
        check_event.run(group + "/" + mode, root)
        return root / group / mode
    if group == "matched":
        simulate.run(root, MAPS, [mode], True)
    else:
        for phase in ("session", "pins"):
            joint_read.compare(root / mode, mode, phase)
    return root / mode


def generate(group, mode, root, fetch):
    if group in routes.GROUPS:
        args = SimpleNamespace(
            out=root,
            layout=group + "/" + mode,
            fetch=fetch,
            row=None,
            transfer_root=None,
        )
        event_simultaneous.run(args)
    elif group == "matched":
        simulate.run(root, MAPS, [mode], False)
    else:
        joint_sim.run(mode, root, ["session", "pins"])


def overview(group, files):
    method = {
        "six": "post_route_functional",
        "transfer": "post_route_functional",
        "matched": "rtl_and_mapped_functional",
        "fpga": "fpga_simulation",
    }[group]
    modes = inventory(group)[0]
    expected = {n for m in modes for _, n in pairs(group, m)}
    require(set(files) == expected, "missing or additional response files")
    count = 0
    for mode in modes:
        for n, f in pairs(group, mode):
            if n.endswith(".json"):
                data = json.loads(files[f])
                require(
                    data["physical"] is data["approved"] is False
                    and data["decision"] == "HOLD",
                    "classification",
                )
            else:
                inflater = zlib.decompressobj()
                observed = inflater.decompress(files[f], 8_000_000)
                require(
                    observed and inflater.eof and not inflater.unused_data,
                    "damaged reply stream",
                )
                if n != "pins.hex.z":
                    count += len(observed)
    if group == "matched":
        require(count == 2 * 4536 * 432, "quartet count")
    if group == "fpga":
        require(count == 6 * (13648 + 20) * 39, "FPGA response count")
    return {
        "schema": "sv-public-functional-1",
        "group": group,
        "evidence": method,
        "response_bytes": count,
        "files": {k: digest(v) for k, v in files.items()},
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def replay(group, files):
    archive = dict(files)
    report = archive.pop("summary.json")
    summary = overview(group, archive)
    require(report == formatted(summary), "receipt differs")
    for mode in inventory(group)[0]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            record = root / group / mode if group in routes.GROUPS else root / mode
            design.write(
                record, {local: archive[disk] for local, disk in pairs(group, mode)}
            )
            inspect(group, mode, root)
    return summary


def run(group, out, fetch=False, check=False):
    if group == "matched":
        verify(fetch)
    if check:
        require(out.is_dir() and not out.is_symlink(), "response directory")
        files = {f.name: f.read_bytes() for f in out.iterdir()}
    else:
        require(not out.exists(), "use --check for an existing result")
        files = {}
        for mode in inventory(group)[0]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve() / "trial"
                generate(group, mode, root, fetch)
                record = inspect(group, mode, root)
                for local, disk in pairs(group, mode):
                    files[disk] = (record / local).read_bytes()
        files["summary.json"] = formatted(overview(group, files))
        design.write(out, files)
        require(
            files == {f.name: f.read_bytes() for f in out.iterdir()}, "archive readback"
        )
    summary = replay(group, files)
    print(
        group, summary["response_bytes"], "simulated response bytes. HOLD.", flush=True
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=GROUPS)
    parser.add_argument("out", type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    run(args.group, args.out, args.fetch, args.check)
