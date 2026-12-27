"""Query both arithmetic end transitions on four fixed E layouts.

Use only the three design files saved from each public main build, together
with an installed OpenSTA and pinned standard-cell libraries. No fetch.
Preserve each distinct JSON byte stream once per corner, with a digest
map for reading back every requested report, including an empty group.
"""

import argparse
import functools
import json
import lzma
import re
import struct
import subprocess
import tempfile
from pathlib import Path

from asic.carryspan import timing
from characterization.library import FIVE
from characterization.toggle.run import library
from manufacturing.records import digest, formatted, require

from . import design, project, review, routed

HOME = review.HOME / "directions"
PLAN = "b8c9b45939a16d4ecc1d9f943f84ac17e65fcfeeb823d927cfe099ca81df7302"
PIN = "133c8425bd6ede216c2803023e68fa4d97a85108"
LAYOUTS = project.MODES
CORNERS = review.LABELS
MASKS = (0, 1, 2, 3)
SIGNS = review.SIGNS
LIMIT = 32 * 1024 * 1024


def xz(raw, limit):
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=64 << 20)
    value = dec.decompress(raw, max_length=limit + 1)
    require(
        dec.eof and not dec.unused_data and 0 < len(value) <= limit,
        "truncated, excessive or trailing XZ data",
    )
    return value


def package(mode, path=HOME / "inputs"):
    require(
        mode in LAYOUTS
        and digest((design.HERE / "directions.md").read_bytes()) == PLAN,
        "unknown layout or modified study",
    )
    doc = review.delivered(mode)
    net = xz((path / (mode + ".v.xz")).read_bytes(), 300000)
    sdc = (path / "clock.sdc").read_bytes()
    spef = xz((path / (mode + ".spef.xz")).read_bytes(), 2000000)
    require(
        digest(net) == doc["net_sha256"]
        and digest(sdc) == doc["sdc_sha256"]
        and digest(spef) == doc["spef_sha256"]
        and doc["target_density"] == 82
        and sdc.count(b"create_clock ") == 1
        and b"-period 125.0000" in sdc
        and b"set_clock_uncertainty 0.2500" in sdc,
        "different design or constraints",
    )
    return doc, net, sdc, spef


def script(census, view, *, mask):
    """Use the previous control query unchanged, except for the fixed bits.

    Retain the original unsplit reports in addition to the four launch/arrival
    direction combinations. All data results target D pins, never clock pins.
    """
    require(
        type(mask) is int and mask in MASKS and view == "arithmetic",
        "unsupported control",
    )
    template = routed.program(census, view, setting=0)
    for k in (0, 1):
        old = "set_case_analysis 0 " + timing.names([census["state"][102 + k]], "/Q")
        require(template.splitlines().count(old) == 1, "selector assignment")
        if mask >> k & 1:
            template = template.replace(old, old.replace(" 0 ", " 1 ", 1))
    lines = []
    for line in template.splitlines():
        lines.append(line)
        if re.search(r" > lane_[01]_(rise|fall)\.json$", line):
            require(
                line.count(" -to ") == 1 and " -path_delay max " in line, "held command"
            )
            for end in SIGNS:
                lines.append(
                    line.replace(" -to ", f" -{end}_to ").replace(
                        ".json", f"_{end}.json"
                    )
                )
    require(len(lines) == len(template.splitlines()) + 8, "wrong query count")
    return "\n".join(lines) + "\n"


def expected():
    return {
        f"lane_{lane}_{c}{ending}.json"
        for lane in (0, 1)
        for c in SIGNS
        for ending in ("", "_rise", "_fall")
    } | {f"taps_{c}.json" for c in SIGNS}


def lib_hash(corner):
    require(corner in CORNERS, "unsupported corner")
    return FIVE["files"]["lib/" + library(corner).name]


def libraries(install=None):
    for corner in CORNERS:
        file = library(corner)
        if install is not None:
            # Require the exact bytes already in the project runner's cache.
            hits = [
                f
                for f in install.rglob(file.name)
                if f.is_file() and digest(f.read_bytes()) == lib_hash(corner)
            ]
            require(hits, "pinned cell library absent " + file.name)
            design.write(file.parent, {file.name: hits[0].read_bytes()})
        require(digest(file.read_bytes()) == lib_hash(corner), "wrong cell library")


def encode(payloads):
    """Length-prefix original JSON reports. Store only byte-identical repeats together."""
    require(set(payloads) == set(MASKS), "mask inventory")
    sources, inventory = {}, {}
    for mask in MASKS:
        require(expected() == set(payloads[mask]), "wrong reports")
        for name in sorted(expected()):
            raw = payloads[mask][name]
            require(0 < len(raw) <= LIMIT, "report size")
            key = digest(raw)
            require(sources.setdefault(key, raw) == raw, "conflicting streams")
            inventory[f"{mask}/{name}"] = key
    stream = lzma.LZMACompressor(preset=3)
    encoded = []
    for raw in sources.values():
        encoded.append(stream.compress(struct.pack(">I", len(raw))))
        encoded.append(stream.compress(raw))
    encoded.append(stream.flush())
    return inventory, b"".join(encoded)


def decode(inventory, blob):
    allowed = {f"{n}/{f}" for n in MASKS for f in expected()}
    require(set(inventory) == allowed, "missing query")
    source = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=64 << 20)
    loaded = {}
    pending = blob
    for name in sorted(allowed):
        key = inventory[name]
        if key in loaded:
            continue
        require(not source.eof, "short series")
        field = source.decompress(pending, max_length=4)
        pending = b""
        require(len(field) == 4 and not source.eof, "truncated field")
        count = struct.unpack(">I", field)[0]
        require(0 < count <= LIMIT, "wrong block length")
        raw = source.decompress(b"", max_length=count)
        require(len(raw) == count and digest(raw) == key, "changed report")
        loaded[key] = raw
    if not source.eof:
        require(source.decompress(b"", max_length=1) == b"", "extra report")
    require(source.eof and not source.unused_data, "truncated or extra data")
    return {
        n: {f: loaded[inventory[f"{n}/{f}"]] for f in sorted(expected())} for n in MASKS
    }


def manifest(doc, corner, tool, inventory, blob):
    require(
        set(tool) == {"version", "sha256"}
        and re.fullmatch(r"[a-f0-9]{64}", tool["sha256"])
        and 0 < len(tool["version"]) < 150
        and tool["version"].isprintable(),
        "OpenSTA identity",
    )
    return {
        "schema": "sv-carry-end-directions-1",
        "plan": PIN,
        "plan_sha256": PLAN,
        "mode": doc["mode"],
        "corner": corner,
        "library_sha256": lib_hash(corner),
        "inputs": {key: doc[key + "_sha256"] for key in ["net", "spef", "sdc", "gds"]},
        "tool": tool,
        "arguments": ["-no_init", "-no_splash", "-exit", "check.tcl"],
        "commands": {
            str(n): script(doc["registers"], "arithmetic", mask=n) for n in MASKS
        },
        "reports": inventory,
        "xz_sha256": digest(blob),
        "evidence": "extracted_timing_model",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def names(mode, corner):
    require(mode in LAYOUTS and corner in CORNERS, "unknown design")
    return f"{mode}-{corner}.json", f"{mode}-{corner}.xz"


def collect(sta, root, mode, corner, tool):
    pair = package(mode)
    doc = pair[0]
    files = {}
    for mask in MASKS:
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            query = functools.partial(script, mask=mask)
            files[mask] = timing.invocation(
                sta,
                pair,
                Path(tmp) / "timing",
                corner,
                "arithmetic",
                query=query,
                count=142,
            )
            require(set(files[mask]) == expected(), "incomplete timing reports")
    table, blob = encode(files)
    receipt, archive = names(mode, corner)
    report = manifest(doc, corner, tool, table, blob)
    design.write(root, {receipt: formatted(report), archive: blob})
    require(decode(table, blob) == files, "lossless capture")
    print(
        mode,
        corner,
        len(table),
        len(set(table.values())),
        len(blob),
        digest(blob),
        flush=True,
    )


def read(root, mode, corner):
    receipt, archive = names(mode, corner)
    metadata = (root / receipt).read_bytes()
    blob = (root / archive).read_bytes()
    report = json.loads(metadata)
    require(
        metadata
        == formatted(
            manifest(
                review.delivered(mode), corner, report["tool"], report["reports"], blob
            )
        ),
        "capture metadata",
    )
    return report["tool"], decode(report["reports"], blob)


def run(sta, root, install=None):
    require(
        not root.exists() and root.absolute() == root.resolve(), "fresh path required"
    )
    sta = sta.resolve(strict=True)
    tool = {
        "sha256": digest(sta.read_bytes()),
        "version": subprocess.check_output([sta, "-version"], text=True).strip(),
    }
    print("OpenSTA", tool, flush=True)
    libraries(install)
    root.mkdir(parents=True)
    for mode in LAYOUTS:
        for corner in CORNERS:
            collect(sta, root, mode, corner, tool)
            require(
                digest(sta.read_bytes()) == tool["sha256"]
                and digest(library(corner).read_bytes()) == lib_hash(corner),
                "tool or library changed",
            )
    print("Captured all views. Pending comparison with control. HOLD.", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sta", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument(
        "--libraries", type=Path, help="Use a local pinned PDK in a clean checkout."
    )
    args = cli.parse_args()
    run(args.sta, args.out, args.libraries)
