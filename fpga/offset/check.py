"""Recover and independently verify functional images and decoded serial records."""

import argparse
import json
from pathlib import Path

from asic.recurrence import archives
from firmware import offset as wire
from manufacturing.records import digest, formatted, require

from . import build

PREFIX = "audit/offset-reports/"
ROOT = build.HERE / "records"
JOB = "offset-board"
ARCHIVE = "23f20f45b3ba3d2dc8de20fef1a7136a736e829f"
RUN = "50561781413"
SOURCE = "779415312f8b1d1b564b47a59f952bba3e5ef043"
PINS = {
    "offsetwide": "af46de83efbcb29c0055f4c8f9412b920da7d2d20c4001f1718888b4e4b36232",
    "offsetswapwide": "45f5bdddd00b0de3a61f3972c7c01cbce76a0645888f7023d1f1891a1ed2f057",
}


def audit(mode, files, committed=True):
    report = json.loads(files["summary.json"])
    require(
        set(files) == set(build.ARTIFACTS)
        and report["schema"] == "sv-offset-image-1"
        and report["layout"] == mode
        and report["evidence"] == "fpga_simulation"
        and report["timing_measurements"] == 0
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
        and report["seed"] == 17,
        "clock, board or seed",
    )
    sessions, pins = build.requests(mode)
    read = json.loads(files["frames.json"])
    require(
        len(sessions) == report["frames"] == 194
        and len(read["decoded"]) == report["pin_replies_each"] == 10
        and report["session_controls"] == 8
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
                current["frames.json"] == files["frames.json"], "host-dependent replies"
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
