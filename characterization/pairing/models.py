"""Lossless geometry filter for the pinned SKY130 1.8 V libraries."""
import re
from decimal import Decimal as D
from .inputs import check

DEVICES = ("nfet_01v8", "pfet_01v8_hvt")


def inventory(schematics):
    sizes = {dev: set() for dev in DEVICES}
    for row in schematics.splitlines():
        if not row or row[0] != "X":
            continue
        m = re.fullmatch(r"X[0-9]+(?: \S+){4} sky130_fd_pr__(\w+) w=(\S+)u l=(\S+)u", row)
        check(m, "Unsupported geometry in " + row)
        sizes[m[1]].add((D(m[3]) * D("1e-12"), D(m[2]) * D("1e-12")))
    check(all(sizes.values()), "Missing devices")
    return sizes


def filter_bins(model, sizes):
    # Closed intervals deliberately retain both neighbours at an exact boundary.
    # ngspice chooses the bin. No device expression is changed.
    prefix, *bins = re.split(r"(?m)(?=^\.model )", model)
    check(len(bins) >= 50, "Unrecognized device library")
    bins[-1], suffix = bins[-1].split(".ends ")
    result = [prefix]
    covered = set()
    for block in bins:
        limits = re.search(r"lmin = (\S+) lmax = (\S+) wmin = (\S+) wmax = (\S+)", block)
        check(limits and block.startswith(".model "), "Missing geometry limits")
        lo, hi, left, right = map(D, limits.groups())
        matching = {(l, w) for l, w in sizes if lo <= l <= hi and left <= w <= right}
        if matching:
            result.append(block)
            covered.update(matching)
    check(covered == sizes, "No device bins for " + str(sizes - covered))
    return "".join(result) + ".ends " + suffix


def library(files, cells, full=False, corner="tt"):
    schematics = "\n".join(files[f"sky130_fd_sc_hd__{name}.spice"] for name in sorted(cells))
    sizes = inventory(schematics)
    header = files["all.spice"].split("* include all individual diode models")[0]
    header = header.replace('.include "parameters/lod.spice"', files["lod.spice"])
    check(".include" not in header and ".option scale=1.0u" in header, "PDK preamble")
    lines = [header]
    for dev in DEVICES:
        stem = "sky130_fd_pr__" + dev + "__"
        lines.append(files[stem + "mismatch.corner.spice"])
        filename = stem + corner + ".pm3.spice"
        model = files[filename]
        if not full:
            model = filter_bins(model, sizes[dev])
        config = files[stem + corner + ".corner.spice"]
        directive = f'.include "{filename}"'
        check(config.count(directive) == 1, "Device corner entry")
        lines.append(config.replace(directive, model))
    combined = "\n".join(lines + [schematics, ""])
    check(not re.search(r"(?im)^\s*\.(include|lib|control|end)\b", combined), "Unexpected directive")
    return combined
