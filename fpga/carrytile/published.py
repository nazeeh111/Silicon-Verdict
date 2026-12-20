"""Replay the six frozen Linux images without the build toolchain or network.

This entry point verifies the archived bytes and regenerates their expected banks.
The full repository checker additionally regenerates RTL and assembler inputs.
"""

import gzip
import json
from pathlib import Path

from firmware import tile_link as wire
from manufacturing.records import digest, formatted, require

ROOT = Path(__file__).resolve().parent / "records"
ASIC = ROOT.parents[2] / "asic" / "carrytile" / "records"
PREFIX = "audit/offset-reports/"
MEMBERS = ("controller.bin", "frames.json", "route.json", "summary.json")
PINS = {
    "carrytile": {
        "run": "50684775064",
        "commit": "d0836e2190d58ed6d1ac3ee642b051b23ca5e378",
        "source": "eb45f984fe9fb418554125aece76f423502a76b0",
        "manifest_sha256": "7486b384f478b588c91c4b59a74e5ffab5936e4402c5e8a45f586478e3be674b",
        "count": 8,
        "size": 69971,
    },
    "carryrace": {
        "run": "50684781700",
        "commit": "f0fcab49aa468cec0bab8542a5fc4e5f5a9baa34",
        "source": "eb45f984fe9fb418554125aece76f423502a76b0",
        "manifest_sha256": "4760a3a300e4cfc89776941f667e99c59d0c712449646b41612b92163d654687",
        "count": 8,
        "size": 75328,
    },
    "carrybase": {
        "run": "50684787010",
        "commit": "d47c0a56d58fc23059c746d0814d2ebd38961c10",
        "source": "e283b672f5c604c65c13ab01ef42de33814439ca",
        "manifest_sha256": "663d2f521b31401e2283c845902046ea45a2ec27114c00a0f9ef2d301262a492",
        "count": 8,
        "size": 75330,
    },
}
ASIC_MANIFESTS = {
    "direct": {
        "carrytile": "2f4eb0b15a02d54b0795272289594ca27d97821a220bbaa730045f477a950e2f",
        "carryrace": "62573352d0d916ad8ba400073b94d069c5482251f5fca5cb19bf9938fae48df6",
        "carrybase": "8e87c52dc4c85235ed09d5e8bd38a23a1e67eaedccbed473b80f90cf5338a0d1",
    },
    "pins": {
        "carrytile": "96e70a1afdf1d97fa166e21f7c512c77cda027051b75817f0d1c6339a74824c1",
        "carryrace": "d2c3c7ff2e227ec48b773a064a0ac36547ae9d05adbc724163489eb6ee059189",
        "carrybase": "527fae641509e816fb306df7bfce4e44a98bf440b87603705b3424b11900cb50",
    },
}


def image_receipt(mode):
    require(mode in wire.LAYOUTS, "unknown board image")
    pair = mode.replace("flip", "")
    pin = PINS[pair]
    proof = json.loads((ROOT / f"{pair}-archive.json").read_bytes())
    header = proof["manifest"]
    keys = {
        PREFIX + name + "/" + item
        for name in wire.LAYOUTS
        if name.replace("flip", "") == pair
        for item in MEMBERS
    }
    require(
        proof["physical"] is proof["approved"] is False
        and proof["pin"] == {k: pin[k] for k in ("run", "commit", "manifest_sha256")}
        and digest(formatted(header)) == pin["manifest_sha256"]
        and header["head_sha"] == pin["source"]
        and header["conclusion"] == "success"
        and header["html_url"].endswith("/actions/runs/" + pin["run"])
        and set(header["files"]) == keys
        and len(keys) == pin["count"] == 8,
        "image archive identity",
    )
    return {k: header["files"][PREFIX + mode + "/" + k] for k in MEMBERS}


def material(mode):
    pins = image_receipt(mode)
    files = {}
    for name, stamp in pins.items():
        path = ROOT / mode / name
        data = (
            gzip.decompress(path.with_suffix(".json.gz").read_bytes())
            if name in ("frames.json", "route.json")
            else path.read_bytes()
        )
        require(digest(data) == stamp, "archived image bytes " + name)
        files[name] = data
    return files


def asic_record(mode, kind):
    pair = mode.replace("flip", "")
    folder = ASIC / kind / pair
    receipt = json.loads((folder / "manifest.json").read_bytes())
    header = receipt["manifest"]
    require(
        receipt["physical"] is receipt["approved"] is False
        and digest(formatted(header))
        == receipt["pin"]["manifest_sha256"]
        == ASIC_MANIFESTS[kind][pair],
        "routed record identity",
    )
    name = mode + ("-ports.json" if kind == "direct" else "-banks.json")
    raw = gzip.decompress((folder / (name + ".gz")).read_bytes())
    require(
        digest(raw) == header["files"]["audit/carryline-reports/" + name],
        "routed bytes",
    )
    doc = json.loads(raw)
    require(
        doc["mode"] == mode and doc["physical"] is doc["approved"] is False,
        "unsupported comparison",
    )
    return doc


def check_banks(mode, frames):
    """Recalculate 19-byte responses and compare with two earlier ASIC simulations."""
    sessions = frames["sessions"]
    tx = [bytes.fromhex(req) for req, _ in sessions]
    rx = [bytes.fromhex(reply) for _, reply in sessions]
    decoded = wire.verify_run(mode, tx, rx)
    require(
        [r["sequence"] for r in decoded] == list(range(len(tx)))
        and tx[:792] == list(wire.matched(mode))
        and frames["logic"]
        == frames["decoded"]
        == [sessions[j] for j in (252, 253, 261, 263, 525, 789, 792, -62, -15, -15)],
        "trial order or UART disagreement",
    )
    direct = asic_record(mode, "direct")["banks"]
    scheduled = asic_record(mode, "pins")["replies"]
    require(
        len(direct) == 792
        and scheduled["routed"] == scheduled["alias"]
        and [r["bank"] for r in decoded[:-64]]
        == direct + [v for _, v in scheduled["routed"]],
        "different ASIC and FPGA banks",
    )


def audit(mode, files):
    """Keep the plan bound to a published image, including its complete route report."""
    require(
        {k: digest(b) for k, b in files.items()} == image_receipt(mode),
        "image substitution",
    )
    summary = json.loads(files["summary.json"])
    frames = json.loads(files["frames.json"])
    require(
        summary["schema"] == "sv-carrytile-image-1"
        and summary["layout"] == mode
        and summary["device_tested"] is summary["approved"] is False
        and summary["timing_measurements"] == 0
        and summary["evidence"] == "fpga_simulation"
        and summary["files"]
        == {k: digest(v) for k, v in files.items() if k != "summary.json"}
        and summary["frames"] == len(frames["sessions"]),
        "unsupported image summary",
    )
    route = json.loads(files["route.json"])
    (clk,) = route["fmax"].values()
    lc = route["utilization"]["ICESTORM_LC"]
    require(
        clk["constraint"] == 12
        and 12 <= clk["achieved"] < 500
        and 0 < lc["used"] <= lc["available"] == 5280
        and summary["route"]
        == {
            "cells": lc["used"],
            "clock_estimate_mhz": clk["achieved"],
            "clock_mhz": 12,
        },
        "clock or utilization mismatch",
    )
    check_banks(mode, frames)
    return summary


def verify_all():
    scores = []
    for mode in wire.LAYOUTS:
        files = material(mode)
        summary = audit(mode, files)
        tx = [
            bytes.fromhex(req)
            for req, _ in json.loads(files["frames.json"])["sessions"]
        ]
        scores.append(
            {
                "layout": mode,
                "sessions": len(tx),
                "crosschecked": len(tx) - 64,
                "image": summary["files"]["controller.bin"],
                "estimated_mhz": summary["route"]["clock_estimate_mhz"],
                "registers": summary["top"]["registers"],
                "cells": summary["route"]["cells"],
                "cycles": sum(
                    3 + len(wire.bus(mode, packet)) // 2 + len(wire.READS)
                    for packet in tx
                ),
            }
        )
    report = {
        "schema": "sv-carrytile-fpga-1",
        "decision": "HOLD",
        "approved": False,
        "physical": False,
        "board_measurements": 0,
        "models": scores,
    }
    require((ROOT / "summary.json").read_bytes() == formatted(report), "session census")
    return report


if __name__ == "__main__":
    from . import acquire

    acquire.main(standalone=True)
