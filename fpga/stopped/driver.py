"""Check a stopped FPGA transaction without censoring a bad arithmetic value.

Only a lab-supplied source can deliver a pulse. The CLI is offline.
"""

import argparse
import json
import os
import select
import time
from pathlib import Path

from bench.feedback.protocol import validate_conditions
from bench.model import number, utc
from bench.trace import pair
from manufacturing.records import digest, formatted

from . import audit
from . import protocol as p

require = p.require
EVIDENCE = "operator_declared_fpga_burst"
DEMO = "decoded_bitstream_replay"
FIXTURE = "synthetic_fpga_burst"


def transact(fd, packet, timeout=2.0):
    """Use an already configured 115200-baud, 8N1, full-duplex descriptor."""
    require(type(packet) is bytes and len(packet) == 8, "frame size")
    require(
        timeout > 0 and not select.select([fd], [], [], 0)[0], "stale received bytes"
    )
    if os.write(fd, packet) != 8:
        raise OSError("short command")
    limit = time.monotonic() + timeout
    raw = bytearray()
    while len(raw) < 29:
        seconds = limit - time.monotonic()
        if seconds <= 0 or not select.select([fd], [], [], seconds)[0]:
            break
        data = os.read(fd, 29 - len(raw))
        if not data:
            break
        raw.extend(data)
    # Return a partial frame too so the evidence sink can retain it before rejection.
    return bytes(raw)


def classify(mode, tx, actual, bit, require_clean=False):
    require(type(bit) is int and 0 <= bit <= 7 and len(actual) == 16, "endpoint")
    mask = p.fw.decode(mode, tx)[3]
    reference = p.fw.reply(mode, tx)[11:27]
    wrong = [j for j in range(16) if reference[j] != actual[j]]
    require(
        all(6 <= i < 14 and (mask >> p.fw.POSITIONS[mode][i - 6]) & 1 for i in wrong),
        "control or disabled lane changed",
    )
    require(not require_clean or not wrong, "slow preflight failed")
    bad_bit = [j for j in wrong if (reference[j] ^ actual[j]) & (1 << bit)]
    return {
        "wrong_bytes": wrong,
        "wrong_bits": bad_bit,
        "actual": actual.hex(),
        "expected": reference.hex(),
        "bit": bit,
    }


def step_cycle(step, wire, pulse, sink, before):
    """Check every transition using the preceding acknowledged witness."""
    state = before
    for kind in (p.ARM, p.SEAL):
        tx = step.request(kind)
        sink({"tx": tx.hex()})
        raw = wire(tx)
        require(type(raw) is bytes, "return bytes")
        sink({"rx": raw.hex()})
        state, fields = step.inspect(kind, raw, state)
        if kind == p.ARM:
            # A UART receiver can report the last stop bit early. The lab
            # source must enforce the post-ACK guard before emitting edges.
            pulse(step)
    return state, fields


def exchange(mode, packet, bit, wire, pulse, sink, before=None, clean=False):
    program = p.expected(mode, packet)
    for index, (step, expected) in enumerate(program):
        before, values = step_cycle(step, wire, pulse, sink, before)
        if index + 1 < len(program):
            require(values == expected, "reset, preload or arming error")
    return before, classify(mode, packet, values, bit, clean)


def preflight(mode, packet):
    a, q, n, mask, slot, value = p.fw.decode(mode, packet)
    require(n == 2, "paired trial required")
    for order, edges in enumerate((1, 2, 3, 2)):
        yield p.fw.packet(
            mode, (packet[1] + order) % 256, a, q, edges, mask, slot, value
        )


def validate(plan, published):
    require(digest(formatted(plan)) == published, "plan hash mismatch")
    require(
        plan["evidence"] in (EVIDENCE, FIXTURE)
        and plan["layout"] in p.MODES
        and plan["image"] == image(plan["layout"])
        and all(
            type(plan[k]) is str
            and len(plan[k]) == 64
            and set(plan[k]) <= set("0123456789abcdef")
            for k in ("setup_sha256", "prediction_sha256", "calibration_sha256")
        ),
        "operator declaration",
    )
    require(
        type(plan["bit"]) is int
        and 0 <= plan["bit"] < 8
        and type(plan["requested_ps"]) is int
        and plan["requested_ps"] in plan["sweep_ps"] + [plan["guard_ps"]],
        "trial fields",
    )
    require(
        digest(formatted(plan["calibration"])) == plan["calibration_sha256"],
        "different calibration",
    )
    validate_conditions(plan, 1)
    list(preflight(plan["layout"], bytes.fromhex(plan["packet"])))


def environment(data, plan, earlier=None):
    c = plan["calibration"]
    require(
        type(data) is dict and set(data) == {"utc", "temperature_c", "voltage_mv"},
        "instrument environment",
    )
    ts = utc(data["utc"])
    require(
        utc(c["valid_from"]) <= ts <= utc(c["valid_until"])
        and (earlier is None or earlier <= ts),
        "outside calibration interval",
    )
    for key, unit in (("temperature_c", "c"), ("voltage_mv", "mv")):
        require(
            number(data[key])
            and abs(data[key] - plan[key]) + c["u_" + unit]
            <= plan["tolerance_" + unit],
            "condition drift",
        )
    return ts


def energy(plan):
    return plan if plan["calibration"]["energy"] is not None else None


def run(plan, published, wire, source, out):
    """Operate one approved trial through a caller-owned lab adapter.

    No default adapter, device address or electrical settings exist here.
    Preserve incomplete runs. No return value authenticates physical hardware.
    """
    payload = formatted(plan)
    sealed = json.loads(payload)
    validate(sealed, published)
    mode = sealed["layout"]
    trials = list(preflight(mode, bytes.fromhex(sealed["packet"])))
    bit = sealed["bit"]
    duration = sealed["requested_ps"]
    calibration = sealed["calibration"]
    target = Path(out)
    target.mkdir(parents=True, exist_ok=False)
    with (target / "plan.json").open("xb") as f:
        f.write(payload)
    key = published
    with (target / "events.jsonl").open("xb") as journal:

        def emit(data):
            nonlocal key
            row = {"parent": key, **data}
            key = digest(formatted(row))
            journal.write(
                (
                    json.dumps({**row, "sha256": key}, sort_keys=True, allow_nan=False)
                    + "\n"
                ).encode()
            )
            journal.flush()

        def capture(label, raw):
            require(type(raw) is bytes, "trace must be an original byte stream")
            name = label + ".csv"
            path = target / name
            with path.open("xb") as f:
                f.write(raw)
            emit({"waveform": name, "digest": digest(raw)})
            return path

        def slow(step):
            require(source.slow(step.count) == "ready_low", "missing slow burst guard")

        def paired(step):
            if step.op >> 4 != 2:
                slow(step)
            else:
                require(step.count == 2, "test count")
                capture("pair", source.pair(duration))

        try:
            require(
                source.begin(json.loads(payload)) == "ready_low",
                "missing initial isolation",
            )
            start = source.conditions()
            emit({"environment": start})
            first = environment(start, sealed)
            before = capture("before", source.reference())
            pair(before, calibration)
            observed = None
            for j, row in enumerate(trials):
                emit({"trial": j, "packet": row.hex()})
                observed, result = exchange(
                    mode,
                    row,
                    bit,
                    wire,
                    slow if j < 3 else paired,
                    emit,
                    observed,
                    clean=j < 3 or duration == sealed["guard_ps"],
                )
                emit({"readback": result})
            after = capture("after", source.reference())
            end = source.conditions()
            emit({"environment": end})
            environment(end, sealed, first)
        finally:
            require(source.isolate() == "isolated", "source not isolated")
        pair(after, calibration)
        observation = pair(target / "pair.csv", calibration, duration, energy(sealed))
        emit(
            {
                "isolated": True,
                "period_ps": [observation.lower_ps, observation.upper_ps],
                "rail_pj": observation.rail_pj,
                "hardware_authenticated": False,
            }
        )
    return replay(target, published, key)


def image(mode):
    root = audit.ROOT / mode
    data = (root / (audit.STAGE + ".json")).read_bytes()
    require(digest(data) == audit.PINS[mode], "different image receipt")
    name = audit.build.IMAGE
    value = digest((root / name).read_bytes())
    require(
        json.loads(data)["manifest"]["files"]["audit/stopped/" + mode + "/" + name]
        == value,
        "image mismatch",
    )
    return value


def replay(folder, published, terminal):
    """Recompute the packet order and endpoint using only the sealed raw files."""
    root = Path(folder)
    payload = (root / "plan.json").read_bytes()
    plan = json.loads(payload)
    mode = plan["layout"]
    require(payload == formatted(plan), "noncanonical plan")
    validate(plan, published)
    lines = (root / "events.jsonl").read_bytes().splitlines()
    it = iter(lines)
    key = published

    def take():
        nonlocal key
        line = next(it, None)
        require(line, "truncated observation")
        row = json.loads(line)
        require(
            json.dumps(row, sort_keys=True, allow_nan=False).encode() == line,
            "noncanonical row",
        )
        actual = row.pop("sha256")
        require(
            key == row["parent"] and actual == digest(formatted(row)),
            "changed observation",
        )
        key = actual
        row.pop("parent")
        return row

    def expect(body):
        require(take() == body, "different event")

    def trace(label):
        f = root / (label + ".csv")
        require(f.is_file() and not f.is_symlink(), "missing waveform")
        expect({"waveform": f.name, "digest": digest(f.read_bytes())})
        return f

    def wire(request):
        expect({"tx": request.hex()})
        ack = take()
        require(set(ack) == {"rx"}, "response order")
        return bytes.fromhex(ack["rx"])

    def pulse(step):
        if j == 3 and step.op >> 4 == 2:
            trace("pair")

    c = plan["calibration"]

    def conditions(earlier=None):
        record = take()
        require(set(record) == {"environment"}, "missing environment")
        return environment(record["environment"], plan, earlier)

    start = conditions()
    pair(trace("before"), c)
    prev = None
    for j, tx in enumerate(preflight(mode, bytes.fromhex(plan["packet"]))):
        expect({"trial": j, "packet": tx.hex()})
        prev, scored = exchange(
            mode,
            tx,
            plan["bit"],
            wire,
            pulse,
            lambda data: None,
            prev,
            clean=j < 3 or plan["requested_ps"] == plan["guard_ps"],
        )
        expect({"readback": scored})
    pair(trace("after"), c)
    conditions(start)
    timing = pair(root / "pair.csv", c, plan["requested_ps"], energy(plan))
    info = {
        "isolated": True,
        "period_ps": [timing.lower_ps, timing.upper_ps],
        "rail_pj": timing.rail_pj,
        "hardware_authenticated": False,
    }
    expect(info)
    require(next(it, None) is None and key == terminal, "wrong end of journal")
    if timing.rail_pj is not None:
        u = c["energy"]["u_pj"]
        info["rail_interval_pj"] = [timing.rail_pj - u, timing.rail_pj + u]
    return {
        **info,
        **scored,
        "terminal": key,
        "evidence": plan["evidence"],
        "physical_admission": False,
    }


def demo(mode):
    raw = json.loads((audit.ROOT / mode / "uart.json").read_bytes())
    require(
        raw["rtl"] == raw["decoded"] == audit.build.pin_oracle(mode),
        "different pin data",
    )
    it = iter(raw["decoded"])
    seen = []

    def wire(request):
        command, response = next(it)
        require(command == request.hex(), "unrecorded request")
        return bytes.fromhex(response)

    prev = None
    answers = []
    for key, msg in p.trials(mode, "pins"):
        prev, scored = exchange(
            mode,
            msg,
            3,
            wire,
            lambda step: seen.append(step.count),
            lambda data: None,
            prev,
            clean=True,
        )
        answers.append({"case": key, **scored})
    require(next(it, None) is None and len(seen) == 9, "missing transaction")
    return {
        "layout": mode,
        "evidence": DEMO,
        "image": image(mode),
        "physical": False,
        "pulses": seen,
        "frames": 18,
        "results": answers,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", choices=p.MODES, default="four")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--published")
    parser.add_argument("--terminal")
    a = parser.parse_args()
    if a.replay:
        require(a.published and a.terminal, "two independent commitments needed")
        output = replay(a.replay, a.published, a.terminal)
    else:
        output = demo(a.layout)
    print(json.dumps(output, sort_keys=True, indent=2))
