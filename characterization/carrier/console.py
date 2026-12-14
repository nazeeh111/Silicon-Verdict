"""Record a single interleaved ngspice log, with immediate diagnostic output."""

import os
import re
import subprocess
from pathlib import Path

from asic.accumulator.study import pack, unpack
from characterization.transient import simulator as sim
from manufacturing.records import digest, require

SPEC = Path(__file__).with_suffix(".md")
PIN = "3fa3c0643042ec03752c6857dc9e1d2f6911b58b1500a4c80d46d142e366624d"
WRAPPER = ("stdbuf", "-oL", "-e0")


def policy():
    require(digest(SPEC.read_bytes()) == PIN, "changed console policy")
    return {"policy": PIN, "prefix": list(WRAPPER)}


def replay(report):
    text = unpack(report["console_log"])
    require(type(text) is str and text, "missing console")
    require(sim.startup(text) == report.get("solver_messages"), "changed diagnostic")
    rows = re.findall(r"No. of Data Rows *: *([0-9]+)", text)
    require(rows == [str(report["rows"])], "transient row count")
    return text


def simulate(tag, deck, columns, timeout):
    """Mirror the frozen transient runner's I/O-model branch with an explicit wrapper."""
    policy()
    dst = sim.BASE / "jobs" / tag
    dst.mkdir(exist_ok=False, parents=True)
    (dst / "models").symlink_to(sim.TECH / "ngspice/models", target_is_directory=True)
    modules = ("psp103", "psp103_nqs", "r3_cmc", "mosvar")
    (dst / ".spiceinit").write_text(
        "setcs sourcepath = ( $sourcepath ./models )\n"
        + "".join(f"osdi '{sim.BIN}/{k}.osdi'\n" for k in modules)
    )
    (dst / "test.cir").write_text(deck)
    p = subprocess.run(
        [*WRAPPER, sim.EXE, "-b", "test.cir"],
        check=False,
        env=dict(os.environ, HOME=str(dst), LC_ALL="C"),
        cwd=dst,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        text=True,
    )
    (dst / "log").write_text(p.stdout)
    initial = sim.startup(p.stdout)
    require(
        p.returncode == 0
        and "SV_TRANSIENT_COMPLETE" in p.stdout
        and (dst / "raw.dat").is_file(),
        "simulator execution",
    )
    raw = (dst / "raw.dat").read_text()
    data = sim.parse(raw, columns)
    report = {
        "input_sha256": digest(deck.encode()),
        "columns": columns,
        "trace": pack(raw),
        "rows": len(data),
        "console_log": pack(p.stdout),
    }
    if initial:
        report["solver_messages"] = initial
    require(replay(report) == p.stdout, "altered console log")
    return data, report
