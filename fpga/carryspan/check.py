"""Recover and independently verify functional images and decoded serial records."""

import argparse
import json
from pathlib import Path

from asic.recurrence import archives
from firmware import carryspan as wire
from manufacturing.records import digest, formatted, require

from . import build

PREFIX = "audit/offset-reports/"
ROOT = build.HERE / "records"
JOB = "span-board"
ARCHIVE = "886cbdb496c9873d0cb33f2d04e59dd72629f05c"
RUN = "50599404244"
SOURCE = "be33466ecfef45a76919cabb448beb9c74b06bae"
PINS = {
    "carryspan": "dc762efe697b73d962163bdc95e7dd8dfbbdc3f6e378b92f11a0e168ea68d727",
    "carryflipspan": "c28628a23534e8c4d232de5698c66ecef99a4c9e1ae2924ee28bbc8b52b7b9ee",
}


def audit(mode, files, committed=True):
    report = json.loads(files["summary.json"])
    require(
        set(files) == set(build.ARTIFACTS)
        and report["schema"] == "sv-carryspan-image-1"
        and report["layout"] == mode
        and report["evidence"] == "fpga_simulation"
        and type(report["timing_measurements"]) is int
        and report["timing_measurements"] == 0
        and set(report) - ({"annotation"} if not committed else set())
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
        }
        and report["approved"] is report["device_tested"] is False,
        "device claim or different image",
    )
    require(
        report["files"]
        == {k: digest(v) for k, v in files.items() if k != "summary.json"}
        and report["sources"] == {k: digest(v) for k, v in build.sources(mode).items()},
        "generated source or record changed",
    )
    if committed:
        require(
            digest(files["controller.bin"]) == PINS[mode], "published bitstream changed"
        )
    require(
        report["route"] == build.timing(json.loads(files["route.json"]))
        and report["top"]["pads"] == build.PINS
        and report["top"]["synchronizers"] == 2
        and report["top"]["clock"] == "CLK"
        and 206 <= report["top"]["registers"] <= report["route"]["cells"]
        and report["seed"] == 17,
        "clock, board or seed",
    )
    sessions, pins = build.requests(mode)
    read = json.loads(files["frames.json"])
    require(
        len(sessions) == report["frames"] == 544
        and len(read["decoded"]) == report["pin_replies_each"] == 10
        and report["session_controls"] == 9
        and report["pin_controls_each"] == 5,
        "missing control",
    )
    require(
        set(read) == {"sessions", "logic", "decoded"}
        and read["sessions"] == build.responses(mode, sessions)
        and read["logic"]
        == read["decoded"]
        == build.responses(mode, [*pins, pins[-1]]),
        "different serial output",
    )
    wire.verify_run(mode, sessions, [bytes.fromhex(row[1]) for row in read["sessions"]])
    for a, b in read["decoded"]:
        wire.verify(mode, bytes.fromhex(a), bytes.fromhex(b))
    return report


def check(record=False, raw=False, fetch=False, local=None):
    if record:
        receipt, artifacts = archives.seal(RUN, ARCHIVE, JOB)
    else:
        receipt = json.loads((ROOT / (JOB + ".json")).read_bytes())
        artifacts = archives.raw(receipt, JOB, fetch) if raw or fetch else None
    index = archives.check(receipt, JOB)
    keys = {mode + "/" + name for mode in wire.LAYOUTS for name in build.ARTIFACTS}
    require(
        receipt["pin"]["commit"] == ARCHIVE
        and receipt["pin"]["run"] == RUN
        and index["head_sha"] == SOURCE
        and set(index["files"]) == {PREFIX + k for k in keys},
        "different FPGA experiment",
    )
    material = {
        k: (artifacts[PREFIX + k] if record else (ROOT / k).read_bytes()) for k in keys
    }
    for name, blob in material.items():
        require(digest(blob) == index["files"][PREFIX + name], "record hash " + name)
    for mode in wire.LAYOUTS:
        files = {k: material[mode + "/" + k] for k in build.ARTIFACTS}
        report = audit(mode, files)
        print(mode, report["route"], PINS[mode])
        if local:
            current = {k: (local / mode / k).read_bytes() for k in build.ARTIFACTS}
            other = audit(mode, current, False)
            require(
                current["frames.json"] == files["frames.json"]
                and other["top"] == report["top"],
                "host-dependent interface",
            )
            print(
                "Local image",
                other["files"]["controller.bin"],
                "same image",
                current["controller.bin"] == files["controller.bin"],
                "same frames True",
            )
    if record:
        require(not ROOT.exists(), "records exist")
        for name, body in sorted(
            {**material, JOB + ".json": formatted(receipt)}.items()
        ):
            path = ROOT / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(body)
    print("Two complete simulations. No physical board results.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    opt = cli.add_mutually_exclusive_group()
    opt.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    opt.add_argument("--raw", action="store_true")
    opt.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--local", type=Path, help="compare another build's offset-reports directory"
    )
    args = cli.parse_args()
    check(args.record, args.raw, args.fetch, args.local)
