"""Recover the two recorded clock channels without substituting the setpoint."""

import argparse
import itertools
import json
from decimal import Decimal
from fractions import Fraction as Q
from pathlib import Path

from asic.recurrence import archives
from characterization.transient import integrity, simulator
from characterization.transport import decks as d
from characterization.transport import run
from manufacturing.records import digest, formatted, require

from . import phase

ROOT = phase.HERE / "records"
EVIDENCE = "uniform_sampling_of_simulations"


def compact(raw, cols, rail):
    # Use the printed solver decimals. Drop unobserved signals but do not round
    # the retained voltages, resample the time base or move either threshold.
    offsets = [cols.index(k) + 1 for k in rail]
    require(len(set(cols)) == len(cols), "duplicate signals")
    result = []
    for line in raw.splitlines():
        names = line.split()
        require(len(names) == 1 + len(cols), "ragged transient")
        t = Decimal(names[0])
        if t >= Decimal("3.5493e-8"):
            result.append([names[0], *(names[j] for j in offsets)])
    return result


def read_signal(rows, key):
    require(key in phase.RAILS, "channel")
    index = list(phase.RAILS).index(key) + 1
    points = [
        (Q(row[0]) * 10**12, Q(row[index]) * 100000 / phase.RAILS[key]) for row in rows
    ]
    require(
        points[0][0] <= phase.START
        and all(0 < b[0] - a[0] < 7 for a, b in itertools.pairwise(points)),
        "sampling window or solver step",
    )
    return phase.clip(points, Q(phase.START))


def target(channel, level, command):
    require(channel in phase.RAILS and level in d.POINTS, "sampling endpoint")
    return command if channel == "pad" or level == "d" else d.TARGET // 1000


def analyze_trace(rows, key, binary64=False):
    points = read_signal(rows, key)
    try:
        signal = phase.Signal.read(
            points, csv_mv=phase.RAILS[key] if binary64 else None
        )
    except phase.ShapeError as exc:
        return {"rejected": str(exc)}
    return {"signal": signal.record()}


def origin(mode, trial, level):
    folder = d.BASE / "records" / mode / trial / level
    part, record = archives.read(
        d.STAGE, [run.FILE], root=folder, prefix=integrity.PREFIX
    )
    data = part[run.FILE]
    files = integrity.bind(record)
    require(
        all(
            data[k] == v
            for k, v in (
                ("mode", mode),
                ("trial", trial),
                ("level", level),
                ("schedule", d.LOCK),
            )
        ),
        "wrong acquisition",
    )
    return record, data, files


def generate(mode, trial, level, fetch=False, replay=False, binary64=False):
    record, original, hashes = origin(mode, trial, level)
    entries = archives.raw(record, d.STAGE, fetch)
    reports = {}
    plan = d.read()["jobs"]
    for q in d.SETTINGS:
        key = d.slug(mode, trial, level, q)
        item = original["results"][q]
        body = entries.pop(integrity.PREFIX + key + ".json")
        require(
            hashes[key + ".json"] == digest(body) == item["raw_sha256"]
            and item["source"] == plan[key],
            "trace identity",
        )
        raw = json.loads(body)
        cols = raw["columns"]
        require(digest(formatted(cols)) == plan[key]["columns"], "signal order")
        stream = simulator.unpack(raw["trace"])
        rows = compact(stream, cols, phase.RAILS)
        del stream, raw, body
        require(
            abs(Q(rows[-1][0]) * 10**12 - plan[key]["end_ps"]) < Q(1, 100),
            "truncated trace",
        )
        signals = {}
        for channel in phase.RAILS:
            node = analyze_trace(rows, channel, binary64)
            if "signal" in node:
                signal = phase.Signal.restore(node["signal"])
                edges = item["nets"][channel]["rises_fs"][-2:]
                require(
                    len(edges) == 2
                    and all(
                        abs(signal.roots[50][2 * j] * 1000 - fs) <= 1
                        for j, fs in enumerate(edges)
                    ),
                    "different launch or capture",
                )
                if replay:
                    from .reader import cross_check

                    cross_check(
                        signal,
                        read_signal(rows, channel),
                        phase.RAILS[channel],
                        target(channel, level, plan[key]["period_ps"]),
                    )
            signals[channel] = node
        reports[q] = {
            "waveform": item["raw_sha256"],
            "slice": digest(formatted(rows)),
            "rows": len(rows),
            "channels": signals,
        }
        print(
            key,
            len(rows),
            [k for k, v in signals.items() if "rejected" in v],
            flush=True,
        )
    return {
        "schema": "sv-clock-sampling-mv-1" if binary64 else "sv-clock-sampling-1",
        "evidence": EVIDENCE,
        "approved": False,
        "physical": False,
        "plan": phase.PLAN,
        "transfer": d.LOCK,
        "mode": mode,
        "trial": trial,
        "level": level,
        "receipt": digest(formatted(record)),
        "records": reports,
    }


def path(mode, trial, level, root=ROOT):
    return root / f"{mode}-{trial}-{level}.json"


def compare(
    mode,
    trial,
    level,
    fetch=False,
    record=False,
    replay=False,
    root=ROOT,
    binary64=False,
):
    phase.verify_plan()
    body = formatted(generate(mode, trial, level, fetch, replay, binary64))
    if binary64:
        root = root / "binary64"
    output = path(mode, trial, level, root)
    if record:
        from . import audit

        require(audit.PIN is None and replay, "new records require CSV replay")
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream:
            stream.write(body)
    require(body == output.read_bytes(), "changed crossings")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("layout", choices=d.PROGRAMS)
    cli.add_argument("--trial", choices=d.TRIALS)
    cli.add_argument("--level", choices=d.POINTS)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--binary64", action="store_true", help="account for rounding in the CSV reader"
    )
    cli.add_argument(
        "--replay",
        action="store_true",
        help="cross-check CSV samples with the bench reader",
    )
    cli.add_argument("--directory", type=Path, default=ROOT)
    a = cli.parse_args()
    for t in (a.trial,) if a.trial else d.TRIALS:
        for letter in (a.level,) if a.level else d.POINTS:
            compare(
                a.layout,
                t,
                letter,
                a.fetch,
                a.record,
                a.replay,
                a.directory,
                a.binary64,
            )
