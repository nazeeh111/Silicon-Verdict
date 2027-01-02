"""Isolated ngspice runs with a second, independent integration of the raw trace."""

import itertools
import os
import re
import shutil
import subprocess
from array import array
from bisect import bisect_right
from math import fsum, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from .inputs import check, digest

METHODS = {
    "base": ("trap", "1e-4", "3"),
    "resolved": ("trap", "2e-5", "1.5"),
    "fine": ("gear", "1e-5", "0.75"),
    "tight": ("trap", "2e-6", "0.375"),
}


def executable():
    if shutil.which("ngspice"):
        return ["ngspice"]
    check(shutil.which("stackplus-native"), "Install ngspice")
    return ["stackplus-native", "ngspice"]


def solve(deck, *, timeout=540):
    """Only built-in BSIM devices, with no user initialization or plugins."""
    with TemporaryDirectory(prefix="svp-") as tmp:
        here = Path(tmp)
        (here / "spinit").write_text("* built-in devices only\n")
        (here / "run.cir").write_text(deck)
        env = dict(os.environ, LC_ALL="C", SPICE_LIB_DIR=tmp, SPICE_SCRIPTS=tmp)
        run = subprocess.run(
            executable() + ["-n", "-b", "run.cir"],
            cwd=here,
            check=False,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
        )
        log = run.stdout
        errors = re.findall(
            r"^.*(?:warning|error|abort|singular|failed|fatal|interrupted).*$",
            log,
            flags=re.IGNORECASE | re.MULTILINE,
        )
        if run.returncode or errors or "SV_COMPLETE" not in log:
            raise ValueError(("Simulation rejected", errors[:8], log[:510], log[-510:]))
        version = re.findall(r"ngspice-(\d+(?:\.\d+)?) done", log)
        check(len(version) == 1, "Missing ngspice version")
        raw = (here / "run.raw").read_bytes()
        check(len(raw) < 48_000_000, "Unexpected raw data size")
        return log, raw, version[0]


def trace(raw, signals, log):
    head, binary = raw.split(b"Binary:\n", 1)
    header = head.decode("ascii")
    check(
        "Plotname: Transient Analysis" in header and "Flags: real" in header, "Raw type"
    )
    count = int(re.search(r"No. Points:\s+(\d+)", header)[1])
    labels = ["time", *signals]
    width = len(labels)
    check(
        re.findall(r"No\. of Data Rows\s*:\s*(\d+)", log) == [str(count)], "Step count"
    )
    names = [
        line.split()[1]
        for line in header.split("Variables:\n")[1].splitlines()
        if line.strip()
    ]
    check(
        names == labels and len(binary) == count * width * 8,
        ("Signal order or size", names[:10], len(binary)),
    )
    values = array("d")
    values.frombytes(binary)
    check(all(map(isfinite, values)), "Nonfinite waveform")
    cols = {sig: values[j::width] for j, sig in enumerate(labels)}
    times = cols["time"]
    check(
        times[0] == 0 and all(a < b for a, b in itertools.pairwise(times)), "Time axis"
    )
    return cols, digest(binary)


def at(times, values, t):
    j = bisect_right(times, t)
    if j and times[j - 1] == t:
        return values[j - 1]
    check(0 < j < len(times), "Interpolation outside trace")
    f = (t - times[j - 1]) / (times[j] - times[j - 1])
    return values[j - 1] + f * (values[j] - values[j - 1])


def integral(times, values, a, b):
    """Exact integral of the piecewise linear interpolation on [a,b]."""
    check(a < b and len(times) == len(values), "Integral dimensions")
    lo = bisect_right(times, a)
    hi = bisect_right(times, b)
    if lo == hi:
        return (b - a) * (at(times, values, a) + at(times, values, b)) / 2
    left = (times[lo] - a) * (at(times, values, a) + values[lo])
    right = (b - times[hi - 1]) * (at(times, values, b) + values[hi - 1])
    return (
        left
        + right
        + fsum(
            (times[i] - times[i - 1]) * (values[i - 1] + values[i])
            for i in range(lo + 1, hi)
        )
    ) / 2


def run_card(method, signals, meters, *, stop="6000", bounds=(500, 5900), temp=25):
    scheme, rel, delta = METHODS[method]
    lines = [
        f".temp {temp}",
        f".option reltol={rel} vntol=1e-7 abstol=1e-14 method={scheme} maxord=2",
        ".control",
        "set noaskquit",
        "set filetype=binary",
        "set numdgt=13",
        f"tran {delta}p {stop}p 0 {delta}p",
    ]
    for tag in meters:
        lines.append(
            f"meas tran q_{tag} integ i(v{tag}) from={bounds[0]}p to={bounds[1]}p"
        )
    return "\n".join(
        lines
        + [
            "write run.raw " + " ".join(signals),
            "echo SV_COMPLETE",
            "quit",
            ".endc",
            ".end",
            "",
        ]
    )


def verify_meter(log, tag, energy_fj, vdd, tolerance=0.000003, *, minimum=0.0004):
    values = re.findall(rf"^q_{tag}\s*=\s*([-+.0-9eE]+)", log, re.MULTILINE)
    check(len(values) == 1, "Missing meter " + tag)
    measured = -float(values[0]) * vdd * 1e15
    check(
        abs(energy_fj - measured) < max(minimum, tolerance * abs(energy_fj)),
        ("Integration discrepancy", tag, measured, energy_fj),
    )
    return measured
