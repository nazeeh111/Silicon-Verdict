"""Exercise the issued programs, all enable masks and both disabled-bank faults."""

import subprocess
from argparse import ArgumentParser
from pathlib import Path

from characterization.library import CMOS, FIVE

from . import design as d

CELLS = ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v")
FAULTS = (
    "bad_input",
    "bad_mask",
    "unarmed",
    "extra",
    "missing",
    "bad_read",
    "wrong_product",
    "wrong_filter",
)


def rejected(mode):
    opposite = int(mode == "swapped")
    return {
        "bad_input": "0 got bb expected ba",
        "bad_mask": "c got 08 expected 09",
        "unarmed": "f got a8 expected a0",
        "extra": "f got a7 expected a3",
        "missing": "f got a1 expected a3",
        "bad_read": "9 got 6e expected ee",
        "wrong_product": f"{opposite * 2} got bb expected ba",
        "wrong_filter": f"{8 + opposite} got 2e expected 6e",
    }


def check(mode, logs, n):
    d.require(
        n in (256, 65536) and set(logs) == set(FAULTS) | {"reference"}, "case inventory"
    )
    cert = {}
    nchecks = (n + 592) * 64
    ok = f"PASS trials={n + 592} checks={nchecks} guards=18"
    for flag, record in logs.items():
        text = record["log"]
        if flag == "reference":
            d.require(
                record["rc"] == 0
                and "FATAL" not in text
                and text.splitlines().count(ok) == 1,
                "failed positive control " + text[-240:],
            )
            cert[flag] = ok
        else:
            reason = "address " + rejected(mode)[flag]
            d.require(
                record["rc"] != 0
                and reason in text
                and "FATAL: tb.sv:" in text
                and "PASS" not in text,
                "negative control " + flag + " " + text[-240:],
            )
            cert[flag] = reason
    return cert


def exercise(mode, view, circuit, dest, n):
    files = [CMOS / "verilog" / cell for cell in CELLS]
    hashes = {p.name: d.digest(p.read_bytes()) for p in files}
    d.require(
        all(FIVE["files"]["verilog/" + k] == h for k, h in hashes.items()),
        "unrecognized model",
    )
    dest.mkdir(parents=True, exist_ok=False)
    d.write(dest / "tb.sv", d.bench(mode))
    d.write(dest / "chip.v", circuit)
    macros = [] if view == "source" else ["-DFUNCTIONAL", "-DSIM", "-DGL_TEST"]
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "logic.vvp",
            *macros,
            *files,
            "chip.v",
            "tb.sv",
        ],
        cwd=dest,
        check=True,
        timeout=400,
    )
    reports = {}
    for flag in (*FAULTS, "reference"):
        run = subprocess.run(
            [
                "vvp",
                "logic.vvp",
                "+n=" + str(n if flag == "reference" else 0),
                "+" + flag,
            ],
            cwd=dest,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=24000,
            check=False,
        )
        reports[flag] = {"log": run.stdout, "rc": run.returncode}
        d.write(dest / (flag + ".rpt"), run.stdout.encode())
        print(
            mode,
            view,
            flag,
            run.returncode,
            run.stdout.splitlines()[0][:120],
            flush=True,
        )
    score = {
        "mode": mode,
        "view": view,
        "input": d.digest(circuit),
        "bench": d.digest(d.bench(mode)),
        "n": n,
        "physical": False,
        "approved": False,
        "evidence": "functional_cell_simulation",
        "models": hashes,
        "logs": reports,
        "checked": check(mode, reports, n),
    }
    d.write(dest / "results.json", d.formatted(score))
    return score


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=d.MODES)
    p.add_argument("view", choices=("source", "mapped", "routed"))
    p.add_argument("dest", type=Path)
    p.add_argument("--net", type=Path)
    p.add_argument("--full", action="store_true")
    a = p.parse_args()
    d.check()
    d.require(
        (a.net is None) == (a.view == "source"), "circuit required for mapped or routed"
    )
    exercise(
        a.mode,
        a.view,
        d.rtl(a.mode) if a.net is None else a.net.read_bytes(),
        a.dest,
        65536 if a.full else 256,
    )
