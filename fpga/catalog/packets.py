"""A stopped scan menu encoded for the two FPGA packet protocols."""

import sys
from importlib import import_module
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
FPGA = HERE.parent
ROOT = FPGA.parent
sys.path[:0] = [str(FPGA), str(ROOT)]
import demo

# Load the FPGA product module before the DSP build adds the ASIC source
# directory to the Python search path. Both trees have a module named product.
product_read = import_module("product_read")
matched_audit = import_module("matched_audit")
from scope import decode

from bench.model import require, sha
from bench.panels import catalog, model

HOSTS = ("darwin-arm64", "linux-x64")
VARIANTS = ("rtl", *HOSTS)
CYCLES = 35000
CLOCK = 18_000
RATES = ((1875000, 6001), (1780380, 17641), (1975860, 1801))


def board(key, host):
    require(key in catalog.MODES and host in HOSTS, "wrong prototype")
    if key == "mask":
        h = product_read.source(host)[0]
        src = product_read.ROOT / host / product_read.product.IMAGE
    else:
        h = matched_audit.source(host, key)[0]
        src = matched_audit.HERE / host / key / matched_audit.matched.image(key)
    require(sha(src) == h, "image drift")
    return src


def frames(key):
    is_mask = key == "mask"
    marker = 212 if is_mask else 211
    for i, (tag, trial) in enumerate(sorted(catalog.read(key)["vectors"].items())):
        a, b = trial["operands"]
        values = product_read.product.mask.prepare(a, b) if is_mask else [a, b, a, b]
        for edges in (1, 2):
            mode = (96 if is_mask else 64) + edges
            body = bytes([marker, (2 * i + edges - 1) % 256, mode, *values])
            packet = demo.framed(body)
            for width, phase in RATES:
                yield tag, trial, packet, edges, width, phase


def commands(key):
    return "".join(f"{w} {p} {tx.hex()}\n" for _, _, tx, _, w, p in frames(key)).encode(
        "ascii"
    )


def decode_tx(line, index, entry, key):
    """Check every pin change, including the sampled input, against the schedule."""
    tag, trial, tx, edges, w, p = entry
    abc = [int(x) for x in line.split()]
    require(
        abc[:3] == [index, w, p] and min(decode.timing(w, p)) > 0,
        "off-schedule request",
    )
    pulses = abc[3:]
    require(
        len(pulses) > 0
        and all(x // 16 < y // 16 for x, y in pairwise(pulses))
        and 0 <= pulses[0]
        and pulses[-1] < CYCLES * 16,
        "event order or extent",
    )
    previous = 15
    received = []
    transmitted = []
    accepted = []
    for v in pulses:
        t, a = divmod(v, 16)
        changed = previous ^ a
        require(changed and (a & 2), "fault or repeated level")
        if changed & 1:
            accepted.append(t)
        if changed & 8:
            received.append([t, a >> 3])
        if changed & 4:
            transmitted.append([t, (a >> 2) & 1])
        previous = a
    require(previous == 14 and len(accepted) == 1, "missing acceptance or idle state")
    bits = [b for n in tx for b in [0, *[(n >> j) & 1 for j in range(8)], 1]]
    want = [
        [(j * w - p + CLOCK - 1) // CLOCK, bit]
        for j, bit in enumerate(bits)
        if bit != bits[j - 1]
    ]
    require(received == want, "incorrect request timing")
    reply, starts, _ = decode.stream(transmitted, 104, 24, 1, CYCLES)
    # The final start bit follows seven ten-symbol requests. The receiver
    # samples the stop at 52 + 9*104 clocks. Two synchronizers and one
    # transfer deliver the accepted byte. The first TX bit follows the
    # 38 or 42 controller states and the SEND strobe.
    last_start = (70 * w - p + CLOCK - 1) // CLOCK
    accepted_at = last_start + 52 + 9 * 104 + 3
    steps = 42 if key == "mask" else 38
    require(
        received[-1][0] < accepted[0] == accepted_at
        and starts[0] == accepted_at + steps + 1,
        "reply order",
    )
    verify = product_read.validate if key == "mask" else matched_audit.validate
    verify(tx[1], tx[2], list(tx[3:7]), tx, reply)
    require(
        reply[7:23] == bytes(model.snapshot(key, trial["operands"], edges)),
        "independent state mismatch at " + tag,
    )
    return reply, starts[0], accepted[0], len(transmitted), len(received)


def read(key, blob):
    require(tuple(decode.RATES) == RATES and CLOCK == decode.CLOCK, "receiver setup")
    lines = blob.decode("ascii").splitlines()
    n = len(lines) - 1
    require(
        n == (3288 if key == "mask" else 162) and lines[-1] == f"END {n}",
        "incomplete sequence",
    )
    tx_edges = rx_edges = 0
    result = {}
    delays = [set() for _ in RATES]
    for i, (entry, line) in enumerate(zip(frames(key), lines[:-1], strict=True)):
        tag, _trial, tx, edges, _w, _p = entry
        reply, t, ack, transmitted, received = decode_tx(line, i, entry, key)
        tx_edges += transmitted
        rx_edges += received
        delays[i % len(RATES)].add((t, ack))
        group = result.setdefault(tag, {})
        pair = [tx.hex(), reply.hex()]
        require(group.setdefault(str(edges), pair) == pair, "rate-dependent data")
    menu = catalog.read(key)["vectors"]
    for name, v in result.items():
        require(set(v) == {"1", "2"}, "missing launch or capture")
        case = menu[name]
        a, b = (bytes.fromhex(v[str(n)][1])[7:23] for n in (1, 2))
        for j in case["lanes"]:
            addr, bit = (
                (j * 2 + case["bit"] // 8, case["bit"] % 8)
                if key == "mask"
                else (j, case["bit"])
            )
            require((a[addr] ^ b[addr]) & (1 << bit), "unexcited result")
    return {
        "registrations": len(result),
        "requests": n,
        "cycles_per_request": CYCLES,
        "tx_transitions": tx_edges,
        "sampled_rx_transitions": rx_edges,
        "first_tx_and_acceptance_cycles": [
            [list(t) for t in sorted(seq)] for seq in delays
        ],
        "snapshot_bytes": 16 * n,
        "replies": result,
    }
