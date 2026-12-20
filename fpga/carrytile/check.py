"""Recover every two-lane image and cross-check its independently decoded frames."""

import argparse
import gzip
import json
from pathlib import Path

from asic.carryjoint.trials import put
from asic.carrytile import audit as circuits
from asic.recurrence import archives
from firmware import tile_link as wire
from fpga import serial_image as flow
from manufacturing.records import digest, formatted, require

from . import build

ROOT = build.HERE / "records"
PREFIX = "audit/offset-reports/"
JOB = "tile-board"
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


def prepare(pair, *, capture=False, fetch=False, raw=False):
    spec = PINS[pair]
    filename = ROOT / (pair + "-archive.json")
    if capture:
        proof, data = archives.seal(spec["run"], spec["commit"], JOB)
    else:
        proof = json.loads(filename.read_bytes())
        data = archives.raw(proof, JOB, fetch) if fetch or raw else {}
    header = archives.check(proof, JOB)
    keys = {m + "/" + n for m in circuits.PAIRS[pair] for n in flow.ARTIFACTS}
    require(
        proof["pin"] == {k: spec[k] for k in ("commit", "run", "manifest_sha256")}
        and digest(formatted(header)) == spec["manifest_sha256"]
        and header["head_sha"] == spec["source"]
        and set(header["files"]) == {PREFIX + k for k in keys}
        and len(keys) == spec["count"] == 8,
        "unexpected board archive",
    )
    put(filename, formatted(proof), capture)
    if capture:
        for key in sorted(keys):
            f = ROOT / key
            b = data[PREFIX + key]
            if f.name in ("frames.json", "route.json"):
                f = f.with_suffix(".json.gz")
                if f.exists():
                    require(
                        gzip.decompress(f.read_bytes()) == b, "previous record differs"
                    )
                    continue
                b = gzip.compress(b, compresslevel=9, mtime=0)
            put(f, b, True)
    return header


def material(mode, header=None):
    pair = mode.replace("flip", "")
    require(
        mode in wire.LAYOUTS and mode in circuits.PAIRS[pair], "unknown board image"
    )
    if header is None:
        header = prepare(pair)
    data = {}
    for name in flow.ARTIFACTS:
        key = mode + "/" + name
        p = ROOT / key
        data[name] = (
            gzip.decompress(p.with_suffix(".json.gz").read_bytes())
            if name in ("frames.json", "route.json")
            else p.read_bytes()
        )
        require(
            digest(data[name]) == header["files"][PREFIX + key],
            "different image bytes " + key,
        )
    return data


def audit(mode, files):
    doc = json.loads(files["summary.json"])
    require(
        set(files) == set(flow.ARTIFACTS)
        and set(doc)
        == {
            "schema",
            "layout",
            "evidence",
            "timing_measurements",
            "approved",
            "device_tested",
            "route",
            "top",
            "sources",
            "frames",
            "seed",
            "files",
            "session_controls",
            "pin_replies_each",
            "pin_controls_each",
        },
        "unrecognized record",
    )
    require(
        doc["schema"] == "sv-carrytile-image-1"
        and doc["layout"] == mode
        and doc["evidence"] == "fpga_simulation"
        and doc["approved"] is doc["device_tested"] is False
        and type(doc["timing_measurements"]) is int
        and doc["timing_measurements"] == 0,
        "unsupported hardware assertion",
    )
    require(
        doc["files"] == {k: digest(v) for k, v in files.items() if k != "summary.json"}
        and doc["sources"] == {k: digest(v) for k, v in build.sources(mode).items()},
        "image or source change",
    )
    require(
        doc["seed"] == flow.SEED
        and doc["route"] == flow.timing(json.loads(files["route.json"]))
        and doc["top"]["clock"] == "CLK"
        and doc["top"]["pads"] == flow.PINS
        and doc["top"]["synchronizers"] == 2
        and 142 <= doc["top"]["registers"] <= doc["route"]["cells"],
        "route or interface",
    )
    expect, pins = build.requests(mode)
    observed = json.loads(files["frames.json"])
    require(
        doc["frames"] == len(expect)
        and (doc["session_controls"], doc["pin_replies_each"], doc["pin_controls_each"])
        == (9, 10, 5)
        and set(observed) == {"sessions", "logic", "decoded"}
        and observed["sessions"] == build.responses(mode, expect)
        and observed["decoded"]
        == observed["logic"]
        == build.responses(mode, [*pins, pins[-1]]),
        "frame comparison",
    )
    wire.verify_run(mode, expect, [bytes.fromhex(rx) for _, rx in observed["sessions"]])
    build.crosscheck(mode, observed["sessions"])
    return doc


def other_host(linux):
    """Compare one local rebuild without exposing the local tool installation path."""
    root = ROOT / "macos-arm64"
    saved = (root / "summary.json").read_bytes()
    chip = (root / "controller.bin").read_bytes()
    route = gzip.decompress((root / "route.public.json.gz").read_bytes())
    require(
        digest(saved)
        == "7300d168c2b6714e725dde61444bfa3b57335f22d8a5f6cfc251bf8e7b3034c7"
        and digest(route)
        == "3c28495ea05cd196672a0e9dccbf30c400f320228b8b264c978c12c123f1fd7a"
        and route.count(b"OSS_CAD_SUITE/share/yosys/") == 25
        and b"/Users/" not in route,
        "unrecognized comparison data",
    )
    record = json.loads(saved)
    report = json.loads(route)
    source = json.loads(linux["summary.json"])
    for key in source.keys() - {"files", "route"}:
        require(record[key] == source[key], "host changed " + key)
    require(
        record.keys() == source.keys()
        and record["files"]["controller.bin"] == digest(chip)
        and record["files"]["frames.json"] == digest(linux["frames.json"])
        and record["files"]["route.json"]
        == "3ffbab5cd7a2a5654932b1f4c660b2f14993bc69e11fc4e5e79687d2c83e9ddd"
        and report["utilization"] == json.loads(linux["route.json"])["utilization"]
        and flow.timing(report) == record["route"],
        "host comparison changed",
    )
    different = sum(a != b for a, b in zip(chip, linux["controller.bin"], strict=True))
    require(different == 13809 and len(chip) == 104090, "changed bitstream difference")
    print(
        "carrytile, Darwin arm64 vs Linux x86-64, identical frames and resources,",
        different,
        "different bytes,",
        record["route"]["clock_estimate_mhz"],
        "vs",
        source["route"]["clock_estimate_mhz"],
        "MHz estimates",
    )


def check(pair, local=None, **options):
    header = prepare(pair, **options)
    scores = []
    for m in circuits.PAIRS[pair]:
        obs = material(m, header)
        doc = audit(m, obs)
        if m == "carrytile":
            other_host(obs)
        if local is not None:
            current = {n: (local / m / n).read_bytes() for n in flow.ARTIFACTS}
            other = audit(m, current)
            require(
                obs["frames.json"] == current["frames.json"]
                and doc["top"] == other["top"],
                "changed pin protocol",
            )
            print(
                m,
                "same bitstream",
                obs["controller.bin"] == current["controller.bin"],
                "same frames True",
            )
        cmd, _ = build.requests(m)
        scores.append(
            {
                "layout": m,
                "sessions": len(cmd),
                "crosschecked": len(cmd) - 64,
                "cycles": sum(1 for _ in build.expected_clocks(m, cmd)),
                "image": doc["files"]["controller.bin"],
                "estimated_mhz": doc["route"]["clock_estimate_mhz"],
                "cells": doc["route"]["cells"],
                "registers": doc["top"]["registers"],
            }
        )
        print(scores[-1], flush=True)
    return scores


def run(pair=None, **options):
    scores = []
    for name in (pair,) if pair else circuits.PAIRS:
        scores.extend(check(name, **options))
    if pair is None:
        require(
            sum(r["sessions"] for r in scores) == 6146
            and sum(r["crosschecked"] for r in scores) == 5762
            and len({r["image"] for r in scores}) == 6,
            "incomplete board population",
        )
        result = {
            "schema": "sv-carrytile-fpga-1",
            "physical": False,
            "approved": False,
            "board_measurements": 0,
            "decision": "HOLD",
            "models": scores,
        }
        put(ROOT / "summary.json", formatted(result), options.get("capture", False))
        return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pair", choices=circuits.PAIRS)
    opt = cli.add_mutually_exclusive_group()
    opt.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    opt.add_argument("--raw", action="store_true")
    opt.add_argument("--fetch", action="store_true")
    cli.add_argument("--local", type=Path)
    run(**vars(cli.parse_args()))
