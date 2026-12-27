"""Qualify an armed-clock recording, including both stopped read intervals.

The mixed-signal CSV is declared by an operator. Column order, time coverage,
clock uncertainty and every bus strobe are checked independently of the command
list. No function in this file drives equipment or certifies clock bandwidth.
"""

import csv
import io
import math
import re
from decimal import Context, Decimal, DecimalException, Inexact, localcontext
from itertools import groupby

from bench.model import require
from bench.trace import pair
from firmware import tile_capture

from . import read
from .protocol import PRELOADS, trial

CLOCK = ["time_ps", "clk_mv"]
BUS = ["ena", "rst_n", "op_hex", "data_hex", "sample", "out_hex"]
POWER = ["vdd_mv", "current_ua"]
HEX = re.compile(r"[0-9A-F]{2}")


class Analog:
    """CSV view for the shared scope reader, without writing a second copy."""

    def __init__(self, text):
        self.text = text

    def open(self, *, newline, encoding):
        require(newline == "" and encoding == "ascii", "scope stream")
        return io.StringIO(self.text, newline=newline)


def header(reference, energy):
    return (
        CLOCK + ([] if reference else BUS) + (POWER if energy and not reference else [])
    )


def scan(rows, cfg):
    """Each address has one strobe, except for two at the turnaround address."""
    expected = tile_capture.ORDER
    runs = [(cmd, len(list(group))) for cmd, group in groupby(expected)]
    observed = [
        (cmd, list(chunk)) for cmd, chunk in groupby(rows, key=lambda row: row[2])
    ]
    require(
        [cmd for cmd, _ in observed] == [cmd for cmd, _ in runs],
        "wrong scan address order",
    )
    c = cfg["calibration"]
    margin = Decimal(str(c["u_ps"]))
    low = Decimal(str(c["low_max_mv"])) - Decimal(str(c["u_clock_mv"]))
    reply = []
    for (_, count), (addr, block) in zip(runs, observed, strict=True):
        require(
            all(v <= low and data == 0 for _, v, _, data, _, _ in block),
            "clock or payload during stopped read",
        )
        strobe = [(t, value) for t, _, _, _, sample, value in block if sample]
        require(len(strobe) == count, f"missing or duplicate read at {addr:02X}")
        left, right = block[0][0], block[-1][0]
        require(
            strobe[0][0] - left - margin >= cfg["scan_settle_ps"]
            and right - strobe[-1][0] - margin >= cfg["scan_hold_ps"],
            "read strobe aperture",
        )
        if len(strobe) > 1:
            require(
                strobe[1][0] - strobe[0][0] - margin
                >= cfg["scan_hold_ps"] + cfg["scan_settle_ps"],
                "unseparated repeated read",
            )
        reply.extend(x for _, x in strobe)
    require(len(reply) == 54, "incomplete scan")
    return bytes(reply)


def qualify(data, cfg, event):
    """Read the complete device trace or one independent calibration generator pulse pair."""
    try:
        with localcontext(Context(prec=80)) as context:
            context.traps[Inexact] = True
            return parse(data, cfg, event)
    except (DecimalException, csv.Error, UnicodeError, OverflowError) as exc:
        raise ValueError("malformed scope sample") from exc


def parse(data, cfg, event):
    require(type(data) is bytes, "scope bytes")
    kind, _, _, _, request = event
    c = cfg["calibration"]
    reference = kind in ("before", "after")
    energy = c["energy"] is not None and not reference
    fields = header(reference, energy)
    text = data.decode("ascii")
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    require(next(reader, []) == fields, "scope columns")
    if reference:
        observed = pair(Analog(text), c)
        require(pair(Analog(text), c, request) == observed, "unqualified reference")
        return observed, b""
    waveform = io.StringIO(newline="")
    writer = csv.writer(waveform, lineterminator="\n")
    writer.writerow(CLOCK + (POWER if energy else []))
    rows = []
    for row in reader:
        require(
            len(row) == len(fields) and row[2:4] == ["1", "1"],
            "missing bus, reset or disabled",
        )
        require(
            all(HEX.fullmatch(row[k]) for k in (4, 5, 7)) and row[6] in ("0", "1"),
            "noncanonical logic",
        )
        t, v = Decimal(row[0]), Decimal(row[1])
        require(
            t.is_finite() and v.is_finite() and abs(t) <= 10**13,
            "unrepresentable sample",
        )
        if rows:
            require(0 < t - rows[-1][0] <= Decimal(str(c["max_sample_ps"])), "time gap")
        op, byte, value = (int(row[k], 16) for k in (4, 5, 7))
        rows.append((t, v, op, byte, row[6] == "1", value))
        writer.writerow(row[:2] + (row[8:] if energy else []))
    require(len(rows) >= 3, "empty scope")
    runs = [
        (key, list(chunk)) for key, chunk in groupby(rows, key=lambda r: r[2] == 193)
    ]
    require([key for key, _ in runs] == [False, True, False], "expected one C1 window")
    pre, firing, post = (block for _, block in runs)
    require(all(r[3] == 173 and not r[4] for r in firing), "token or sample under C1")
    raw = scan(pre, cfg) + scan(post, cfg)
    low = Decimal(str(c["low_max_mv"])) - Decimal(str(c["u_clock_mv"]))
    active = [t for t, y, *_ in firing if y > low]
    u = Decimal(str(c["u_ps"]))
    require(
        active
        and active[0] - firing[0][0] - u >= cfg["scan_settle_ps"]
        and firing[-1][0] - active[-1] - u >= cfg["scan_hold_ps"],
        "unsettled fire command",
    )
    if energy:
        # Keep the rail window wholly inside the firing command even allowing
        # crossing uncertainty. A window touching the read scans is confounded.
        plan = c["energy"]
        margin = u + 2 * Decimal(str(c["max_sample_ps"]))
        threshold = Decimal(str(c["threshold_mv"]))
        rising = next((r[0] for r in firing if r[1] > threshold), None)
        require(
            rising is not None
            and rising + Decimal(str(plan["start_ps"])) - margin >= firing[0][0]
            and rising + Decimal(str(plan["stop_ps"])) + margin <= firing[-1][0],
            "rail window crosses scans",
        )
    clock = pair(Analog(waveform.getvalue()), c, request, cfg if energy else None)
    require(math.isfinite(clock.upper_ps), "unbounded period")
    return clock, raw


def digital(raw, event, forecast):
    """Classify storage, witness bitmap and protocol errors separately."""
    kind, _, branch, _, _ = event
    require(kind in ("guard", "sample"), "not a device event")
    index, policy = trial(event)
    before, after = tile_capture.banks(raw)
    if policy == "original":
        preload, want = read.truth(index, "omitted"), read.truth(index, "complete")
    elif policy in PRELOADS:
        from .complement.capture import expected as complementary

        preload, want = complementary(index, policy)
    else:
        from .targets.stimulus import expected as registered_banks

        preload, want = registered_banks(index, policy)
    require(before == preload, "wrong preload")
    require(
        after[8:22] == want[8:22] and after[24:] == want[24:],
        "invalid capture or control bytes",
    )
    # For guards and inhibited transitions all bytes are controls. Active
    # bypass is a measured branch, never subtracted as an isolated adder.
    if kind == "guard" or branch.endswith("_held"):
        require(after == want, "failed guard or held control")
    observed = tile_capture.inspect(after)
    expected = tile_capture.inspect(want)
    masks = [x ^ y for x, y in zip(observed["lane"], expected["lane"], strict=True)]
    targets = []
    for lane, xor in zip(forecast["lanes"], masks, strict=True):
        bits = lane["target_bits"]
        targets.append(any(xor & (1 << j) for j in bits) if bits else None)
    return {
        "trial": index,
        "raw": raw.hex(),
        "word_xor": masks,
        "target_failed": targets,
        "reference": observed["reference"],
        "reference_xor": observed["reference"] ^ expected["reference"],
    }
