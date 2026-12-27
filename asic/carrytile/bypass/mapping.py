"""Map all controls with the same recipe. Save small, verifiable netlists."""

import argparse
import json
import re
import subprocess
import tempfile
import zlib
from collections import Counter
from decimal import Decimal
from pathlib import Path

from asic.carryjoint.logic import map_file
from asic.offset.logic import MAP
from asic.offset.proof import LIB
from characterization.library import CMOS, FIVE
from manufacturing.records import digest, formatted, require

from . import design

TAG = "sg13cmos5l_"
LIBERTY = "34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad"


def area_map():
    """Read areas separately from the mapper's summary."""
    body = LIB.read_bytes()
    require(
        digest(body) == LIBERTY == FIVE["files"][str(LIB.relative_to(CMOS))],
        "wrong CMOS5L library",
    )
    areas = {}
    for part in body.decode().split("  cell (")[1:]:
        name = part.split(")", 1)[0]
        if not name.startswith(TAG):
            continue
        hit = re.findall(r"^\s*area\s*:\s*([0-9.]+)\s*;", part, re.MULTILINE)
        if hit:
            require(len(hit) == 1 and name not in areas, "duplicate cell area")
            areas[name] = Decimal(hit[0])
    require(len(areas) > 50, "empty library")
    return areas


def count_cells(net, areas):
    kinds = Counter(
        re.findall(r"^\s*(sg13cmos5l_\w+)\s+[^\s(]+\s*\(", net.decode(), re.MULTILINE)
    )
    require(kinds and kinds.keys() <= areas.keys(), "unpriced cell")
    total = sum(areas[k] * v for k, v in kinds.items())
    require(total > 0 and total.is_finite(), "invalid area")
    return kinds, total


def describe(mode, variant, net, banner, areas):
    kinds, area = count_cells(net, areas)
    require(isinstance(banner, str) and banner.startswith("Yosys "), "mapper identity")
    return {
        "schema": "sv-lane-bypass-map-1",
        "approved": False,
        "decision": "HOLD",
        "physical": False,
        "evidence": "mapped_cells_only",
        "experiment": design.FREEZE,
        "mode": mode,
        "variant": variant,
        "source": digest(design.rtl(mode, variant).encode()),
        "net": digest(net),
        "recipe": digest(MAP.encode()),
        "liberty": LIBERTY,
        "cell_count": sum(kinds.values()),
        "by_cell": dict(kinds),
        "area_um2": format(area, ".6f"),
        "yosys": banner,
    }


def reopen(folder, mode, variant, areas):
    stamp = (folder / (variant + ".json")).read_bytes()
    raw = (folder / (variant + ".v.z")).read_bytes()
    stream = zlib.decompressobj()
    net = stream.decompress(raw, 4_000_001)
    require(
        stream.eof and not stream.unused_data and len(net) <= 4_000_000, "mapped stream"
    )
    record = describe(mode, variant, net, json.loads(stamp).get("yosys"), areas)
    require(formatted(record) == stamp, "noncanonical receipt")
    return net, record


def run(folder, modes, variants, checked=False):
    areas = area_map()
    banner = (
        None if checked else subprocess.check_output(["yosys", "-V"], text=True).strip()
    )
    for mode in modes:
        target = folder / mode
        require(target.absolute() == target.resolve(), "output path")
        for variant in variants:
            dest = target / (variant + ".json")
            if not checked and not dest.exists():
                print("mapping", mode, variant, flush=True)
                source = design.rtl(mode, variant).encode()
                target.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(
                    dir=target, ignore_cleanup_errors=True
                ) as scratch:
                    work = Path(scratch)
                    design.write(work / "src", {"project.v": source})
                    reported = Decimal(map_file(work))
                    net = (work / "mapped.v").read_bytes()
                    require(
                        (work / "src/project.v").read_bytes() == source
                        and (work / "map.ys").read_text() == MAP
                        and digest((work / "typ.lib").read_bytes()) == LIBERTY,
                        "mapping inputs",
                    )
                    record = describe(mode, variant, net, banner, areas)
                    require(
                        reported == Decimal(record["area_um2"]),
                        "mapper and Liberty area differ",
                    )
                design.write(
                    target,
                    {
                        variant + ".v.z": zlib.compress(net, 9),
                        dest.name: formatted(record),
                    },
                )
            _, result = reopen(target, mode, variant, areas)
            require(checked or result["yosys"] == banner, "mixed mapper builds")
            print(
                "checked", mode, variant, result["area_um2"], result["net"], flush=True
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--mode", choices=design.MODES)
    cli.add_argument("--variant", choices=design.VARIANTS)
    cli.add_argument("--check", action="store_true")
    opt = cli.parse_args()
    run(
        opt.folder,
        [opt.mode] if opt.mode else design.MODES,
        [opt.variant] if opt.variant else design.VARIANTS,
        opt.check,
    )
