#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check that a correct serial checksum cannot mask a wrong captured result."""
import os
from pathlib import Path

import build
import demo


def main():
    os.chdir(build.ROOT)
    rtl, hashes = build.sources()
    # Isolate the simulation and its logs from all build and evidence files.
    build.BUILD = build.BUILD / "fault-test"
    (build.BUILD / "home").mkdir(parents=True, exist_ok=True)
    original = Path("fpga/bridge.v")
    mutant = build.BUILD / "wrong_lane8.v"
    source = original.read_text()
    point = "sample <= result;"
    build.require(source.count(point) == 1, "fault injection point changed")
    mutant.write_text(source.replace(point, "sample <= result ^ ((lane == 8) ? 8'h01 : 8'h00);"))
    try:
        build.simulate("mutated", [mutant if p == original else p for p in rtl], trace=True)
    except SystemExit as error:
        # A timeout, missing tool or different failure is never a pass.
        if not str(error).startswith("frame 4 failed "):
            raise
    else:
        raise SystemExit("host accepted incorrect lane 8")

    log = (build.BUILD / "mutated-sim.log").read_text()
    frames = [line.split() for line in log.splitlines() if line.startswith("FRAME ")]
    build.require(len(frames) == len(build.VECTORS), "incomplete fault simulation")
    for tag, (_, raw, reply) in enumerate(frames, 4):
        mode, vector = build.VECTORS[tag - 4]
        sent = bytes.fromhex(raw)
        build.require(sent == demo.request(tag, mode, vector), "wrong test packet")
        result = demo.evaluate(sent, bytes.fromhex(reply))
        build.require(result["status"] == "mismatch" and result["mismatch_lanes"] == [8],
                      f"incorrect fault localization in frame {tag}")
    build.require(build.sources()[1] == hashes, "source drift during fault test")
    print(f"Rejected {len(frames)} valid-CRC replies with a fault on lane 8")


if __name__ == "__main__":
    main()
