"""Decode complete digital traces, validating every changed level and frame."""

import argparse
import json
import sys
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent))
import snapshot_audit as check

from manufacturing.records import digest, formatted, require

CLOCK = 18000
RATES = [(1875000, 6001), (1780380, 17641), (1975860, 1801)]
OUTSIDE = [(1780020, 17641), (1976220, 1801)]
TRACE = BASE / "raw"
BINDING = "a3d75e918777281947723cc7cf9ec415660082c84e566cb2daafe61dbb134797"


def limits():
    lower = max(Fraction(53 + 104 * j, j + 1) for j in range(10))
    upper = min(Fraction(52 + 104 * j, j) for j in range(1, 10))
    require((lower, upper) == (Fraction(989, 10), Fraction(988, 9)), "receiver bound")
    return lower, upper


def timing(width, phase):
    require(
        type(width) is type(phase) is int
        and 0 < phase < CLOCK
        and all((j * width - phase) % CLOCK for j in range(81)),
        "input changed on sample clock",
    )
    start = phase
    samples = []
    for word in range(8):
        first = word * 10 * width
        while start < first:
            start += CLOCK
        for slot in range(10):
            left = first + slot * width
            tick = start + (52 + 104 * slot) * CLOCK
            samples.append(min(tick - left, left + width - tick))
    return samples


def receiver(data):
    lines = data.decode().splitlines()
    require(lines[-1] == "DONE" and len(lines) == 6, "receiver completion")
    low, high = limits()
    records = []
    for line, (w, phi) in zip(lines[:-1], RATES + OUTSIDE, strict=True):
        op, width, phase, accepted, bad = line.split()
        require(
            op == "TEST" and (int(width), int(phase)) == (w, phi),
            "incorrect line condition",
        )
        good = low < Fraction(w, CLOCK) < high
        observed = (int(accepted), int(bad))
        signed_margin = min(timing(w, phi)[:20])
        require(
            (
                (observed == (2, 0) and signed_margin > 0)
                if good
                else (observed[1] > 0 and signed_margin < 0)
            ),
            "wrong counterexample",
        )
        records.append(
            {
                "symbol": w,
                "phase": phi,
                "accepted": observed[0],
                "framing": observed[1],
                "inside": good,
                "two_word_min_ticks": signed_margin,
            }
        )
    return records


def parse(data):
    cases = []
    table = None
    done = False
    for line in data.decode("ascii").splitlines():
        op, *rest = line.split()
        require(not done, "extra events")
        if op == "CASE":
            i, w, p = map(int, rest)
            require(
                table is None and i == len(cases) and (w, p) == RATES[i],
                "case selector",
            )
            table = {"rx": [], "tx": [], "bus": [], "symbol": w, "phase": p}
        elif op == "END":
            t, tx, red, green = map(int, rest)
            require(
                table is not None and (tx, red, green) == (1, 1, 0),
                "LED or idle status",
            )
            table["end"] = t
            cases.append(table)
            table = None
        elif op == "EDGE":
            pin, ts, level = rest
            require(
                pin in ("rx", "tx") and level in ("0", "1") and table is not None,
                "unknown voltage",
            )
            table[pin].append([int(ts), int(level)])
        elif op == "BUS":
            ts, step, ui, cmd, out = rest
            require(table is not None, "out-of-frame observation")
            table["bus"].append(
                [int(ts), int(step), int(ui, 16), int(cmd, 16), int(out, 16)]
            )
        else:
            require(op == "DONE" and not rest and table is None, "unrecognized record")
            done = True
    require(done and len(cases) == 3, "incomplete trace")
    return cases


def stream(edges, b, count, gap, end):
    """Derive start times from falling edges, with no access to expected bytes."""
    require(
        edges
        and edges[0][1] == 0
        and edges[-1][1] == 1
        and all(a[0] < c[0] and a[1] != c[1] for a, c in pairwise(edges)),
        "line transition",
    )
    i = 0
    previous = None
    packet = []
    starts = []
    samples = []
    for _ in range(count):
        require(i < len(edges), "truncated packet")
        start, x = edges[i]
        require(
            x == 0
            and start >= 0
            and start + 10 * b <= end
            and (previous is None or start - previous == 10 * b + gap),
            "byte spacing",
        )
        previous = start
        starts.append(start)
        value = []
        level = 1
        for pos in range(10):
            t = start + b * pos
            if i < len(edges) and edges[i][0] == t:
                level = edges[i][1]
                i += 1
            require(i == len(edges) or edges[i][0] >= t + b, "pulse within a bit")
            value.append(level)
        require(value[0] == 0 and value[-1] == 1, "start or stop bit")
        packet.append(sum(v << k for k, v in enumerate(value[1:-1])))
        samples.append(value)
    require(i == len(edges), "extra edge after payload")
    return bytes(packet), starts, samples


def bus(cases, received):
    t0 = cases["tx"][0][0] - 38 * CLOCK
    expected = []
    for k in range(38):
        u = 2 if k < 2 else 205
        c = 31 if k < 2 else 48 if k < 4 else 47 if k < 6 else (k - 7) % 16
        result = (
            (160, 168, 2, 2, 160, 161)[k]
            if k < 6
            else (171 if k == 22 else received[7 + c])
        )
        expected.append([t0 + CLOCK * k, k, u, c, result])
    require(cases["bus"] == expected, "control, scan or duplicate-read error")


def frame(cases, raw, probe):
    w, p = cases["symbol"], cases["phase"]
    tx, start_rx, rx_bits = stream(cases["rx"], w, 8, 0, cases["end"])
    rx, start_tx, tx_bits = stream(cases["tx"], 104 * CLOCK, 24, CLOCK, cases["end"])
    require(
        start_rx[0] == 0 and (start_tx[0] - p) % CLOCK == 0 and min(timing(w, p)) > 0,
        "bad sampling phase",
    )
    check.validate("dsp", 6, 66, [205, 2, 205, 2], tx, rx)
    require(
        (tx.hex(), rx.hex()) == (raw["request_hex"], raw["reply_hex"]),
        "mismatch with existing simulation",
    )
    if probe:
        bus(cases, rx)
    else:
        require(not cases["bus"], "unexpected internal observation")
    return {
        **cases,
        "rx_hex": tx.hex(),
        "tx_hex": rx.hex(),
        "rx_start": start_rx,
        "tx_start": start_tx,
        "tx_symbols": tx_bits,
        "rx_symbols": rx_bits,
        "stop_margin_ticks": min(timing(w, p)),
        "first_tx_minus_last_stop_end_ticks": start_tx[0] - 80 * w,
    }


def inspect(path=TRACE, retained=True):
    data = (path / "record.json").read_bytes()
    require(not retained or digest(data) == BINDING, "trace receipt")
    info = json.loads(data)
    require(
        info["approved"] is info["device_tested"] is info["physical"] is False
        and info["evidence"] == "digital_simulation"
        and info["rtl"] == digest(check.design.rtl("dsp")),
        "wrong image or scope",
    )
    for file in (
        "uart.v",
        "snapshot.v",
        "icebreaker.pcf",
        "protocol.md",
        "wire.sv",
        "acquire.py",
    ):
        src = (
            BASE.parent / file
            if file in ("uart.v", "snapshot.v", "icebreaker.pcf")
            else BASE / file
        )
        require(
            digest(src.read_bytes()) == info["inputs"][file], "changed input " + file
        )
    hosts = ("linux-x64", "darwin-arm64")
    names = [name + ".txt" for name in ("rtl", "receiver", *hosts)]
    require(set(info["files"]) == set(names), "wrong trace set")
    bodies = {k: (path / k).read_bytes() for k in names}
    require(
        all(digest(b) == info["files"][k] for k, b in bodies.items()),
        "changed observations",
    )
    probes = receiver(bodies["receiver.txt"])
    baseline = None
    for name in hosts:
        reference, meta = check.check_host(name, "dsp")
        require(
            info["images"][name]["image"] == meta["files"][check.design.image("dsp")]
            and digest(reference) == info["images"][name]["frames"],
            "wrong build context",
        )
        record = json.loads(reference.splitlines()[6])
        traces = [frame(c, record, False) for c in parse(bodies[name + ".txt"])]
        rtl = [frame(c, record, True) for c in parse(bodies["rtl.txt"])]
        require(
            all({**a, "bus": b["bus"]} == b for a, b in zip(traces, rtl, strict=True)),
            "decoded waveform changed a transition",
        )
        if baseline is not None:
            require(traces == baseline, "host image disagreement")
        baseline = traces
    return {
        "physical": False,
        "approved": False,
        "evidence": "fpga_pin_simulation",
        "record": digest(data),
        "images": info["images"],
        "clock": CLOCK,
        "bounds": [str(q) for q in limits()],
        "controls": probes,
        "bursts": rtl,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--new", type=Path)
    a = parser.parse_args()
    record = inspect(a.new or TRACE, not a.new)
    print(record["record"], record["bounds"], digest(formatted(record)))
    for row in record["bursts"]:
        print(
            row["symbol"],
            len(row["rx"]),
            len(row["tx"]),
            row["tx_hex"],
            row["stop_margin_ticks"],
            row["first_tx_minus_last_stop_end_ticks"],
        )
