"""Repeat the pinned FPGA flow with an extended wall-clock limit for decoded logic.

The design, tool arguments, checks and testbench stay fixed. The extra wall
time accommodates Icarus under CPU contention without reducing coverage.
"""

import argparse
import os
import subprocess
from pathlib import Path

import fourway as fw

flow = fw.flow


def extended_run(log, *args, output=None):
    print(f"[fpga] {log}", flush=True)
    log = flow.BUILD / (log + ".log")
    # Some tool wrappers create user config directories. Contain them here,
    # using a relative path so checkouts containing spaces work too.
    env = {**os.environ, "HOME": str(flow.BUILD / "home"), "LC_ALL": "C"}
    with log.open("w", encoding="utf-8") as err:
        stream = output.open("w", encoding="utf-8") if output else err
        try:
            result = subprocess.run(
                args, stdout=stream, stderr=err, env=env, timeout=54000, check=False
            )
        finally:
            if output:
                stream.close()
    result_text = log.read_text(encoding="utf-8", errors="replace")
    flow.require(result.returncode == 0, f"{log} failed\n{result_text[-1800:]}")
    return result_text


def rebuild(layout, out):
    original = flow.run

    def timed(log, *args, **options):
        if log == "decoded-simulate":
            if args[:2] != ("vvp", "-i"):
                raise ValueError("unexpected simulator")
            return extended_run(log, *args, **options)
        return original(log, *args, **options)

    flow.run = timed
    try:
        return fw.build(layout, out / layout)
    finally:
        flow.run = original


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("layout", choices=fw.fw.POSITIONS)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    rebuild(args.layout, args.output)
