"""Evaluate an assumed clock generator and digitizer without accessing instruments."""

import argparse
import re
from fractions import Fraction

from manufacturing.records import formatted, require

from . import band, check, screen
from .bounds import PS, Reader, enumerate_spans, witness


def exact(text, scale):
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,8})?", text):
        raise argparse.ArgumentTypeError("enter a finite unsigned decimal")
    number = Fraction(text) * scale
    if number.denominator != 1:
        raise argparse.ArgumentTypeError("not representable in MSa/s or half-fs")
    return int(number)


def plan(reader, radius, retune, ppm=0):
    require(
        type(radius) is int
        and radius > 0
        and reader.u > 0
        and reader.jitter < 100 * PS
        and type(retune) is bool,
        "positive uncertainty and radius, jitter below 100 ps",
    )
    clocks = screen.limits()["both"]
    step = PS if retune else 0
    candidates = {k: v.candidates(radius, step) for k, v in clocks.items()}
    settings = screen.outcome(candidates, radius, reader)
    windows = screen.index(clocks)
    for task, item in windows.items():
        second = check.intersection(
            item,
            reader.rate,
            radius,
            step,
            reader.first + reader.second,
            reader.jitter,
            reader.u,
        )
        require(second == settings.get(task), "different instrument assignment")
    robust = band.choose(candidates, reader, radius, ppm)
    if ppm == 0:
        require(robust == settings, "zero-band mismatch")
    require(robust.keys() <= settings.keys(), "interval beats single-rate feasibility")
    results = {}
    for task, interval in clocks.items():
        period = robust.get(task)
        if period is None:
            results[task] = {
                "status": "unavailable" if not candidates[task] else "reader_budget",
                "clock_candidates": len(candidates[task]),
            }
            continue
        worst = band.cost(period, reader, ppm)
        require(worst <= radius, "clock band budget")
        gaps = enumerate_spans(reader, period)
        require(
            (min(gaps), max(gaps)) == reader.spans(period)
            and reader.fits(period, radius)
            and interval.capacity(period) > radius,
            "invalid instrument point",
        )
        for k in (min(gaps), max(gaps)):
            witness(reader, k, period)
        results[task] = {
            "status": "conditional",
            "period_ps": period / PS,
            "same_as_reference": period == interval.original,
            "clock_candidates": len(candidates[task]),
            "residual_digital_margin_ps": (interval.capacity(period) - radius) / PS,
            "nominal_attained_sample_offsets": [min(gaps), max(gaps)],
            "required_radius_ps_exact": str(worst / PS),
            "nominal_radius_ps_exact": str(reader.ps(period)),
            "fractional_setpoint": bool(period % PS),
        }
    return {
        "evidence": "sampling_assumptions_only",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "timing_source_sha256": screen.transfer.HASH,
        "rate_msa": reader.rate,
        "max_spans": [reader.first, reader.second],
        "u_ps": reader.u / PS,
        "jitter_ps": reader.jitter / PS,
        "tolerance_ps": radius / PS,
        "setpoints": "integer_ps" if retune else "original",
        "matched_of_six": len(robust),
        "rate_error_ppm": ppm,
        "nominal_count": len(settings),
        "cases": results,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--rate-gsa",
        required=True,
        type=lambda x: exact(x, 1000),
        help="uniform samples in GSa/s",
    )
    cli.add_argument(
        "--u-ps",
        required=True,
        type=lambda x: exact(x, PS),
        help="reader period expansion (ps)",
    )
    cli.add_argument(
        "--jitter-ps",
        required=True,
        type=lambda x: exact(x, PS),
        help="maximum pre-expansion separation error (ps)",
    )
    cli.add_argument(
        "--tolerance-ps",
        required=True,
        type=lambda x: exact(x, PS),
        help="total budget for the period bracket (ps)",
    )
    cli.add_argument(
        "--spans",
        choices=("11", "12", "21", "22"),
        default="22",
        help="intervals per rising edge, including uncertainty",
    )
    cli.add_argument(
        "--integer-grid",
        action="store_true",
        help="explore new independent whole-ps setpoints",
    )
    cli.add_argument(
        "--rate-ppm",
        type=int,
        default=0,
        help="allow any constant sample rate within this many parts per million",
    )
    opts = cli.parse_args()
    try:
        reader = Reader(opts.rate_gsa, *map(int, opts.spans), opts.jitter_ps, opts.u_ps)
        report = plan(reader, opts.tolerance_ps, opts.integer_grid, opts.rate_ppm)
    except ValueError as err:
        cli.error(str(err))
    print(formatted(report).decode(), end="")
    return 0 if report["matched_of_six"] == 6 else 2


if __name__ == "__main__":
    raise SystemExit(main())
