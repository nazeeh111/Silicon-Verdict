"""Replay the archived UP5K bytes and, on request, run their decoded circuits."""

import argparse
import json
import os
import subprocess
import tempfile
import zlib
from pathlib import Path

from asic.carrytile.bypass.design import write
from fpga import serial_image as device
from manufacturing.records import digest, formatted, require

from . import build

HOST = "host-check"
MODES = ("carrytile-8", "carryfliptile-8", HOST)
HERE = build.RECORDS
IMAGES = {
    "carrytile-8": "11b50d25a1a55fb6abe37ddd5235c0158b6c2daf7bb14b35ccaa6dccb4ee7d88",
    "carryfliptile-8": "1390e2d8ec5316ea20fae97df5585f93d44a138d47af6496d136e678a29d199a",
    HOST: "caca9b648f5a903d6a1b77af1def3d75fe229bd5caa6f6cf3034873fb57a7a5a",
}


def read(part, limit):
    decoder = zlib.decompressobj()
    data = decoder.decompress(part.read_bytes(), limit + 1)
    require(
        0 < len(data) <= limit and decoder.eof and not decoder.unused_data,
        "compressed data",
    )
    return data


def record(name):
    require(name in MODES, "unknown board model")
    folder = HERE / name
    mode = MODES[0] if name == HOST else name
    files = build.recover(HERE / mode)
    build.verify(mode, files)
    source = json.loads(files["summary.json"])
    trials = json.loads(files["frames.json"])
    image = read(folder / "controller.bin.z", 104090)
    require(
        len(image) == 104090 and digest(image) == IMAGES[name],
        "different controller image",
    )
    report = read(folder / "route.json.z", 256000)
    summary = json.loads((folder / "summary.json").read_bytes())
    require(
        summary["route"] == device.timing(json.loads(report))
        and summary["files"]["route.json"] == digest(report)
        and summary["files"]["controller.bin"] == digest(image)
        and summary["top"] == source["top"]
        and summary["top"]["registers"] == 516
        and summary["sources"] == source["sources"]
        and summary["seed"] == 17
        and summary["evidence"] == "fpga_simulation"
        and summary["timing_measurements"] == 0
        and summary["device_tested"] is summary["approved"] is False,
        "image, serial controller or device scope",
    )
    if name == HOST:
        require(
            summary["schema"] == "sv-encoded-host-1"
            and summary["decision"] == "HOLD"
            and summary["reference"] == digest(files["summary.json"])
            and summary["session_digest"] == digest(formatted(trials["sessions"]))
            and summary["logic_digest"] == digest(formatted(trials["logic"]))
            and summary["decoded_log_archived"] is False,
            "host association",
        )
    return mode, image, trials


def run(name):
    mode, image, frames = record(name)
    label = "sv_encoded_board"
    code = build.sources(mode)
    _, pinlist = build.requests(mode)
    frame_bytes = "".join(
        a + " " + b + "\n" for a, b in build.responses(mode, pinlist)
    ).encode()
    with tempfile.TemporaryDirectory(prefix="sv-recheck-") as tmp:
        root = Path(tmp).resolve()
        write(
            root,
            {
                "controller.bin": image,
                "offset.pcf": code["offset.pcf"],
                "pins_tb.sv": code["pins_tb.sv"],
                "pins.txt": frame_bytes,
            },
        )
        home = root / "home"
        home.mkdir()

        def invoke(*argv):
            task = subprocess.run(
                argv,
                cwd=root,
                env={**os.environ, "HOME": str(home), "LC_ALL": "C"},
                check=False,
                capture_output=True,
                timeout=7200,
            )
            require(
                task.returncode == 0,
                argv[0]
                + " "
                + (task.stderr + task.stdout)[-320:].decode(errors="replace"),
            )
            return task.stdout

        invoke("iceunpack", "controller.bin", "layout.asc")
        invoke("icepack", "layout.asc", "check.bin")
        require((root / "check.bin").read_bytes() == image, "image round trip")
        verilog = invoke(
            "icebox_vlog",
            "-s",
            "-d",
            "sg48",
            "-p",
            "offset.pcf",
            "-n",
            label,
            "layout.asc",
        )
        write(root, {"post.v": device.header(verilog.decode(), label).encode()})
        invoke(
            "iverilog",
            "-g2012",
            "-s",
            "tb_encoded_pins",
            "-o",
            "verify.vvp",
            "post.v",
            "pins_tb.sv",
        )
        response = invoke("vvp", "verify.vvp").decode()
        checked = device.parsed(response, frames["logic"], "PASS pins=10 controls=5")
        require(checked == frames["decoded"], "unexpected pin observations")
        require((root / "controller.bin").read_bytes() == image, "altered input")
    print(
        name,
        "simulated decoded pins",
        len(checked),
        digest(formatted(checked)),
        flush=True,
    )


def compare_fresh(root):
    for mode in MODES[:2]:
        saved = build.recover(HERE / mode)
        fresh = build.recover(root / mode)
        build.verify(mode, fresh)
        require(
            fresh["frames.json"] == saved["frames.json"], "different serial results"
        )
        identity = digest(fresh["controller.bin"])
        old = digest(saved["controller.bin"])
        print(
            mode,
            "same pin and session frames",
            "image matches" if old == identity else "different image",
            identity,
            flush=True,
        )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--simulate",
        action="store_true",
        help="decode archived images and exercise pins in Icarus",
    )
    cli.add_argument("--only", choices=MODES)
    cli.add_argument(
        "--compare",
        type=Path,
        help="compare sessions and pin probes with a fresh build",
    )
    args = cli.parse_args()
    if args.compare:
        compare_fresh(args.compare)
    for name in [args.only] if args.only else MODES:
        if args.simulate:
            run(name)
        else:
            _, image, frames = record(name)
            print(
                name,
                len(image),
                "bytes",
                len(frames["sessions"]),
                "session comparisons. No device.",
            )


if __name__ == "__main__":
    main()
