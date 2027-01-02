"""Check the ngspice adapter on a passive step and an isolated inverter."""

import argparse
import math

from .inputs import DEFAULT, check, inputs
from .models import library
from .spice import at, integral, run_card, solve, trace, verify_meter


def exercise(body, tag):
    sigs = ["v(a)", "v(z)", "i(vdd)"]
    log, raw, version = solve(
        "Calibration "
        + tag
        + "\n"
        + body
        + run_card("fine", sigs, ["dd"], stop=1800, bounds=(100, 1700))
    )
    d, _ = trace(raw, sigs, log)
    t = d["time"]
    value = -1.8e15 * integral(t, d["i(vdd)"], 1e-10, 1.7e-9)
    measured = verify_meter(log, "dd", value, 1.8)
    print(
        tag,
        version,
        len(t),
        "rows, charge",
        round(value / 1.8, 6),
        round(measured / 1.8, 6),
        "fC",
    )
    return t, d["v(z)"], value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", action="store_true")
    opt = p.parse_args()
    t, v, _ = exercise(
        "vdd a 0 pulse(0 1.8 250p 1p 1p 1000p 3n)\nr1 a z 1k\nc1 z 0 100f\n", "rc"
    )
    half = (251 + 100 * math.log(200 * (-math.expm1(-0.01)))) * 1e-12
    check(abs(at(t, v, half) - 0.9) < 0.0001, "100 ps RC ramp response")
    files = inputs(DEFAULT)
    values = []
    for full in [False, True] if opt.full else [False]:
        body = library(files, {"inv_1"}, full) + (
            "vdd p 0 1.8\nvin a 0 pulse(0 1.8 200p 80p 80p 800p 3n)\n"
            "xi a 0 0 p p z sky130_fd_sc_hd__inv_1\ncl z 0 8f\n"
        )
        t, v, energy = exercise(body, "inv-" + ("full" if full else "filtered"))
        check(
            23 < energy < 36
            and v[0] > 1.79
            and at(t, v, 700e-12) < 0.01
            and v[-1] > 1.79,
            "Inverter logic or energy",
        )
        values.append(energy)
    check(
        max(values) - min(values) < 0.00001, "Device bin filter changed inverter energy"
    )


if __name__ == "__main__":
    main()
