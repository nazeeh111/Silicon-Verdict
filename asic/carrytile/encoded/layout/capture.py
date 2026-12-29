"""Acquire full directional OpenSTA reports, bound to the six locked layouts."""

import argparse
import json
import lzma
import re
import struct
import subprocess
import tempfile
from pathlib import Path

from asic.carryspan import timing
from characterization.toggle.run import library
from manufacturing.records import digest, formatted, require

from ...bypass import direction_audit as audit
from ...bypass import directional as e
from ...bypass import routed
from ...bypass.design import write
from .. import libraries
from . import delivery, forecast, inventory, stage

VIEWS = (
    ("base", 0),
    *(("arithmetic", k) for k in range(16)),
    *(("bypass", k) for k in range(4)),
)
CONTROL = {
    "reg_max.json",
    "reg_min.json",
    "rest.json",
    "echo.json",
    "annotation.rpt",
    "limits.rpt",
    "pulse.rpt",
    "setup.rpt",
    "fanout.rpt",
}
PLAIN = {f"lane_{l}_{d}.json" for l in range(2) for d in e.SIGNS} | {
    f"taps_{d}.json" for d in e.SIGNS
}
MAX_UNIQUE = 192 * 1024 * 1024


def program(census, view, mask):
    require((view, mask) in VIEWS and type(mask) is int, "unknown selector")
    if view != "arithmetic":
        return routed.program(census, view, setting=mask)
    # The old script fixes physical controls 4 and 5 at the two low mask
    # bits. A set upper mask bit clears control 2 or 3 to decode that lane.
    text = e.script(census, view, mask=mask & 3)
    for lane in range(2):
        name = timing.names([census["state"][100 + lane]], "/Q")
        clause = "set_case_analysis 1 " + name
        require(text.splitlines().count(clause) == 1, "missing complement control")
        if mask & (4 << lane):
            text = text.replace(clause, "set_case_analysis 0 " + name)
    return text


def outputs(view):
    return {"base": CONTROL, "arithmetic": e.expected(), "bypass": PLAIN}[view]


def name(view, mask):
    return f"{view}-{mask}"


def commands(doc):
    return {
        name(v, k): digest(program(doc["registers"], v, k).encode("utf-8"))
        for v, k in VIEWS
    }


def encode(sources):
    # Sort by digest so lookup order cannot influence the packet.
    compressor = lzma.LZMACompressor(format=lzma.FORMAT_XZ, preset=3)
    pieces = []
    require(sum(map(len, sources.values())) <= MAX_UNIQUE, "unexpected report volume")
    for key, body in sorted(sources.items()):
        require(key == digest(body) and len(body) <= e.LIMIT, "raw reply binding")
        pieces.append(compressor.compress(struct.pack(">I", len(body))))
        pieces.append(compressor.compress(body))
    pieces.append(compressor.flush())
    return b"".join(pieces)


def decode(table, blob):
    require(set(table) == {name(v, k) for v, k in VIEWS}, "missing view")
    hashes = set()
    for view, mask in VIEWS:
        row = table[name(view, mask)]
        require(set(row) == outputs(view), "incomplete report inventory")
        hashes.update(row.values())
    require(
        0 < len(blob) < MAX_UNIQUE
        and all(re.fullmatch("[0-9a-f]{64}", key) for key in hashes),
        "damaged report index",
    )
    reader = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=64 << 20)
    payload = blob
    used = 0
    files = {}
    for key in sorted(hashes):
        require(not reader.eof, "truncated archive")
        prefix = reader.decompress(payload, max_length=4)
        payload = b""
        require(len(prefix) == 4, "missing record length")
        size = struct.unpack(">I", prefix)[0]
        used += size
        require(size <= e.LIMIT and used <= MAX_UNIQUE, "oversized archive")
        require(not reader.eof or size == 0, "missing last report")
        data = reader.decompress(b"", max_length=size) if size else b""
        require(len(data) == size and digest(data) == key, "corrupt report")
        files[key] = data
    if not reader.eof:
        require(reader.decompress(b"", max_length=1) == b"", "extra report")
    require(reader.eof and not reader.unused_data, "trailing XZ data")
    return {
        (v, k): {p: files[h] for p, h in table[name(v, k)].items()} for v, k in VIEWS
    }


def receipt(mode, corner, doc, tool, table, blob):
    require(
        mode == doc["run_data"]["mode"]
        and corner in forecast.CORNERS
        and tool == audit.TOOL,
        "unrecognized STA build or input",
    )
    return {
        "schema": "sv-f-paths-1",
        "mode": mode,
        "corner": corner,
        "run": doc["run_data"]["run"],
        "evidence": "extracted_static_timing",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "delivery_sha256": digest(formatted(doc)),
        "freeze": delivery.FREEZE,
        "tool": tool,
        "argv": ["-no_init", "-no_splash", "-exit", "check.tcl"],
        "library_sha256": e.lib_hash(corner),
        "program_sha256": commands(doc),
        "reports": table,
        "archive_sha256": digest(blob),
    }


def read(mode, corner, doc, folder):
    key = mode + "-" + corner
    raw = (folder / (key + ".json")).read_bytes()
    blob = (folder / (key + ".xz")).read_bytes()
    data = json.loads(raw)
    require(
        raw
        == formatted(receipt(mode, corner, doc, data["tool"], data["reports"], blob)),
        "capture manifest",
    )
    return decode(data["reports"], blob)


def gather(sta, group, corner):
    """Run all original stable selectors in separate OpenSTA processes."""
    sources = {}
    table = {}
    for view, mask in VIEWS:
        with tempfile.TemporaryDirectory(prefix="sv-sta-") as tmp:

            def query(census, kind, m=mask):
                return program(census, kind, m)

            data = timing.invocation(
                sta, group, Path(tmp) / "work", corner, view, query=query, count=142
            )
        require(set(data) == outputs(view), "STA output inventory")
        keys = {}
        for path, raw in data.items():
            h = digest(raw)
            require(sources.setdefault(h, raw) == raw, "conflicting reply")
            keys[path] = h
        table[name(view, mask)] = keys
    return sources, table


def run(sta, group, mode, corner, folder, tool):
    doc = group[0]
    sources, table = gather(sta, group, corner)
    blob = encode(sources)
    meta = receipt(mode, corner, doc, tool, table, blob)
    key = mode + "-" + corner
    write(folder, {key + ".json": formatted(meta), key + ".xz": blob})
    require(
        digest(sta.read_bytes()) == tool["sha256"]
        and digest(library(corner).read_bytes()) == e.lib_hash(corner),
        "tool or process changed",
    )
    reports = read(mode, corner, doc, folder)
    require(
        all(
            {p: digest(raw) for p, raw in rows.items()} == table[name(*selector)]
            for selector, rows in reports.items()
        ),
        "stored replies",
    )
    print(
        mode,
        corner,
        len(reports),
        "views",
        sum(map(len, table.values())),
        "requests",
        len(sources),
        "unique reports",
        len(blob),
        "bytes",
        digest(blob),
        flush=True,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sta", type=Path, required=True)
    cli.add_argument("--libraries", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--only", choices=stage.MODES)
    args = cli.parse_args()
    require(
        args.out.resolve() == args.out.absolute() and not args.out.exists(),
        "use new output path",
    )
    sta = args.sta.resolve(strict=True)
    tool = {
        "version": subprocess.check_output(
            [sta, "-version"], text=True, timeout=45
        ).strip(),
        "sha256": digest(sta.read_bytes()),
    }
    require(tool == audit.TOOL, "use the frozen, transition-instrumented OpenSTA")
    print(tool, flush=True)
    inventory.verify()
    libraries.prepare(args.libraries)
    for mode in (args.only,) if args.only else stage.MODES:
        group = delivery.package(mode, prove=True)
        for t in forecast.CORNERS:
            run(sta, group, mode, t, args.out, tool)


if __name__ == "__main__":
    main()
