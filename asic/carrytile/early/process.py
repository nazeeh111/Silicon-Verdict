"""Validate unmodified and detached-fill layouts under the existing 27a protocol."""

import argparse
import json
import lzma
import struct
from pathlib import Path
from types import SimpleNamespace

from manufacturing import dsp_pex
from manufacturing.devices.sources import GATES, GDS, PNL
from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from ..density78 import carrier
from ..encoded.layout import device
from . import delivery as d
from . import forecast, stage

PLAN = stage.HERE / "process.md"
TARGET = 82


def project(mode, fetch=False):
    stage.split(mode)
    require(not fetch, "use only the original direct-tap delivery")
    d.verify()
    note = d.STORE / mode / "delivery.json"
    raw = note.read_bytes()
    doc = json.loads(raw)
    files, meta, h = d.capture(mode)
    require(
        doc["files"] == {k: digest(v) for k, v in files.items()}
        and raw == formatted(doc)
        and doc["run_data"] == meta
        and h == doc["archive_sha256"]
        and doc["physical"] is doc["approved"] is False
        and doc["decision"] == "HOLD"
        and doc["registers"]["direct_bypass_stage"] == stage.split(mode)[1]
        and doc["gds_sha256"] == digest(files[GDS])
        and doc["net_sha256"] == digest(files[GATES])
        and doc["files"][PNL] == digest(files[PNL]),
        "source or process delivery",
    )
    return ({**doc, "pin": meta}, files[GATES], files[d.SDC], files[d.SPEF]), files


def context():
    return SimpleNamespace(
        stage=SimpleNamespace(
            TARGET=TARGET, PLAN=digest(PLAN.read_bytes()), MODES=tuple(forecast.MODES)
        ),
        LOCK=digest(d.INDEX.read_bytes()),
        inspect=project,
    )


def compact(parts):
    # Keep repeated device and node text in one common history window.
    require(
        set(parts) == set(device.NAMES) and sum(map(len, parts.values())) <= device.MAX,
        "input inventory",
    )
    filters = [{"id": lzma.FILTER_LZMA2, "preset": 4, "dict_size": 32 << 20}]
    coder = lzma.LZMACompressor(format=lzma.FORMAT_XZ, filters=filters)
    chunks = []
    for key in device.NAMES:
        raw = parts[key]
        chunks.append(coder.compress(struct.pack(">I", len(raw))))
        chunks.append(coder.compress(raw))
    data = b"".join(chunks) + coder.flush()
    require(device.recover(data) == parts, "lossless compression")
    return data


def run(mode):
    carrier.perform(mode, False, pair=context())
    folder = carrier.transfer.REPORTS
    files = {key: (folder / (key + ".json")).read_bytes() for key in device.NAMES}
    parts = {
        key: dsp_pex.unpack(json.loads(raw)).encode("ascii")
        if key in device.NETS
        else raw
        for key, raw in files.items()
    }
    doc, _ = device.validate_project(mode, parts, context(), full=True)
    packet = compact(parts)
    stamp = {
        "mode": mode,
        "physical": False,
        "measurements": 0,
        "decision": "HOLD",
        "approved": False,
        "schema": "sv-direct-device-summary-1",
        "members": {k: digest(v) for k, v in files.items()},
        "networks": {k: digest(v) for k, v in parts.items()},
        "packet": digest(packet),
    }
    out = Path("build/ui/direct-process")
    write(out, {mode + ".xz": packet, mode + ".json": formatted(stamp)})
    require(
        device.recover((out / (mode + ".xz")).read_bytes()) == parts,
        "saved packet mismatch",
    )
    for k, row in doc["layouts"].items():
        print(
            mode,
            k,
            "markers",
            row["drc"]["markers"],
            "devices",
            {kind: item["match"] for kind, item in row["devices"].items()},
            flush=True,
        )
    print(
        mode,
        "verified network bytes",
        sum(map(len, parts.values())),
        "to",
        len(packet),
        stamp["packet"],
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=forecast.MODES)
    cli.add_argument("--run", action="store_true")
    opt = cli.parse_args()
    if opt.run:
        run(opt.mode)
    else:
        group, files = project(opt.mode)
        print(
            opt.mode,
            group[0]["pin"]["run"],
            digest(files[GDS]),
            digest(files[PNL]),
            "HOLD",
        )
