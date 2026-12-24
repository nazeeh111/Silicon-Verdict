"""Drive the stopped-controller slow sequence on decoded simulation models."""

import argparse
from functools import lru_cache
from pathlib import Path

from ...... import driver
from ..... import check, program
from .....check import MODES, formatted, need, sha
from .. import model, pin_record, pins
from ..ports import serial

HERE = Path(__file__).resolve().parent
HOSTS = ("macos", "linux")
PLAN = "fa35f3cebbcaa9059a5cb47a0b44e0a22782efd47a42d9b1aaf0237a29bd0ffd"
REV = "ad167a4d261d1b2867f9d037401062dac066c401"
STEPS = (79, 57, 107, 28, 266)
COUNTS = (1, 2, 3, 2)


def packets(mode):
    """The driver constructs all the packets, including the final guard trial."""
    original = driver.p.fw
    for j, x in enumerate(STEPS):
        a, q = x & 255, x >> 8
        paired = original.packet(mode, 4 * j, a, q, 2, 15)
        stage = list(driver.preflight(mode, paired))
        need(
            stage
            == [
                original.packet(mode, 4 * j + k, a, q, n, 15)
                for k, n in enumerate(COUNTS)
            ],
            "preflight protocol changed",
        )
        yield from stage


@lru_cache(maxsize=2)
def standard(mode):
    sent = list(packets(mode))
    reference = check.history(
        mode, [[x & 255, x >> 8, n, 15] for x in STEPS for n in COUNTS]
    )[2]
    seq = list(program.sequence(mode, sent))
    need(
        len(reference) == 5920
        and len(seq) == 80
        and reference == b"".join(t + a + s + r for _, t, a, s, r, _ in seq),
        "healthy packets",
    )
    lines = []
    for i, (step, tx, ack, seal, rx, _) in enumerate(seq):
        period = (109313, 177137, 51383, 238841, 139927)[i % 5]
        lines.append(
            f"{tx.hex()} {ack.hex()} {seal.hex()} {rx.hex()} {step.count} {period}\n"
        )
    return sent, reference, "".join(lines).encode("ascii")


def stimulus(mode, rows):
    need(len(rows) == 20, "wrong number of trials")
    return standard(mode)[2]


@lru_cache(maxsize=4)
def setup(mode, origin):
    need(
        sha((HERE / "plan.md").read_bytes()) == PLAN and origin in HOSTS, "registration"
    )
    need(
        sha(Path(driver.__file__).read_bytes())
        == "717062fd6ca553d495ec39ba3c793b5c81b4335459fd76b4a5b04394d7f558c6"
        and sha(Path(driver.p.__file__).read_bytes())
        == "9d63c1351e80c495f5a372c46c69165b9f8d1aaf4441700646f8fe4716ea7a8f"
        and sha(Path(driver.p.fw.__file__).read_bytes())
        == "8edc88fbc76f311e08e9a9b951d5d68672fc90bcc2266851ef261ee2fcb30b58",
        "driver drift",
    )
    if origin == "macos":
        tests, files = pins.panels(mode), pins.instrument(mode)
    else:
        tests, files = serial.setup(mode)[:2]
    tb = files["pins_tb.sv"]
    need(
        tb.index(b"if(request[39:32]==8'h2f)")
        < tb.index(b"for(i=0;i<count;i=i+1)")
        < tb.index(b"select_line=0; other_line=0;"),
        "fault lifetime",
    )
    groups = []
    for rows in tests:
        need([r["a"] + 256 * r["q"] for r in rows] == list(STEPS), "case input")
        subset = []
        for j, r in enumerate(rows):
            for k, n in enumerate(COUNTS):
                subset.append(
                    {
                        "first": r["first"],
                        "second": r["second"],
                        "tag": 4 * j + k,
                        "count": n,
                        "address": STEPS[j],
                        "one_edge": r["bytes"] if k == 0 else None,
                    }
                )
        groups.append(subset)
    signature = sha(
        formatted(
            {
                "origin": origin,
                "mode": mode,
                "groups": groups,
                "plan": PLAN,
                "stimulus": sha(standard(mode)[2]),
            }
        )
    )
    return groups, files, model.identity(mode, origin)[1], signature, REV


def inspect(mode, packet, raw, ref, before, n):
    # Compare seven complete exchanges plus the command and witnesses
    # of the last. Recalculate the CRC even on a changed arithmetic reply.
    need(len(raw) == 296 and raw[:-17] == ref[:-17], "transport or intermediate value")
    need(check.crc(raw[-29:-1]) == raw[-29:], "payload CRC")
    payload = raw[-17:-1]
    changed = [
        k for k, (i, j) in enumerate(zip(payload, ref[-17:-1], strict=True)) if i != j
    ]
    control = any(k < 6 or k > 13 for k in changed)
    expected = "control" if control else ("arithmetic" if changed else "pass")
    frames = iter(raw[i : i + 37] for i in range(0, len(raw), 37))
    pulses = []

    def consume(tx):
        block = next(frames)
        need(block[:8] == tx, "different command")
        return block[8:]

    after = before
    for step in driver.p.sequence(mode, packet):
        after = step.counts(*after)
    try:
        observed, _ = driver.exchange(
            mode,
            packet,
            0,
            consume,
            lambda step: pulses.append(step.count),
            lambda _: None,
            before,
            clean=True,
        )
    except ValueError as error:
        need(
            (str(error), expected)
            in (
                ("control or disabled lane changed", "control"),
                ("slow preflight failed", "arithmetic"),
            ),
            "unexpected hardware decision",
        )
    else:
        need(expected == "pass" and observed == after, "driver decision")
    need(next(frames, None) is None and pulses == [1, 1, 1, n], "pulse trace")
    # Reconstruct state past rejection only inside this digital audit.
    return after, {"status": expected, "changed": changed, "payload": payload.hex()}


def grade(mode, cases, raw):
    sent, healthy, _ = standard(mode)
    raw = bytes(raw)
    need(
        len(cases) == 2 + (mode == "exchange4") and len(raw) == len(cases) * 5920,
        "capture size",
    )
    ledger = []
    for i, rows in enumerate(cases):
        state = (0, 0, 0)
        first = None
        trials = []
        for j, (r, packet) in enumerate(zip(rows, sent, strict=True)):
            offset = i * 5920 + 296 * j
            block = raw[offset : offset + 296]
            state, obs = inspect(
                mode, packet, block, healthy[296 * j : 296 * (j + 1)], state, r["count"]
            )
            if not j % 4:
                value = bytes.fromhex(obs["payload"])
                need(
                    (value[6:14] + value[0:1] + value[5:6]).hex() == r["one_edge"],
                    "one-edge replay",
                )
            if j % 4 == 3:
                need(
                    obs["payload"] == trials[j - 2]["payload"],
                    "different repeated two-edge result",
                )
            if first is None and obs["status"] != "pass":
                first = j + 1
            trials.append(
                {"input": r["address"], "edges": r["count"], "slow": j % 4 != 3, **obs}
            )
        if i == 0:
            need(first is None and raw[:5920] == healthy, "bad healthy control")
        per_input = []
        for j, x in enumerate(STEPS):
            bad = next(
                (k for k in range(3) if trials[4 * j + k]["status"] != "pass"), None
            )
            per_input.append(None if bad is None else COUNTS[bad])
        pair = [int(rows[0][k]) for k in ("first", "second")]
        ledger.append(
            {
                "sites": pair,
                "first_rejected_trial": first,
                "first_slow_count_by_input": per_input,
                "trials": trials,
            }
        )
    return {
        "mode": mode,
        "wire": sha(raw),
        "bytes": len(raw),
        "cases": ledger,
        "physical": False,
        "decision": "HOLD",
    }


def verify(mode, origin, folder):
    plan = setup(mode, origin)
    for backend in pins.ENGINES:
        panel = pin_record.read_panel(
            mode, backend, folder / backend, *plan, analyze=grade
        )
        if backend == pins.ENGINES[0]:
            before = panel
        else:
            need(
                panel == before
                and (folder / backend / "wire.bin").read_bytes()
                == (folder / pins.ENGINES[0] / "wire.bin").read_bytes(),
                "different simulators",
            )
    return before


def report():
    total = 0
    for mode in MODES:
        data = []
        for origin in HOSTS:
            folder = HERE / "returns" / origin / mode
            result = verify(mode, origin, folder)
            raw = (folder / "verilator/wire.bin").read_bytes()
            data.append(raw)
            for c in result["cases"]:
                print(
                    origin,
                    mode,
                    c["sites"],
                    "first slow failure",
                    c["first_slow_count_by_input"],
                    "first rejected trial",
                    c["first_rejected_trial"],
                )
        need(data[0] == data[1], "translated circuits disagree")
        total += len(data[0])
    need(total == 29600, "wrong total")
    print(
        total,
        "simulated bytes per build origin and engine. No source or board connected. HOLD.",
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=MODES)
    ap.add_argument("--origin", choices=HOSTS)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--run", type=Path)
    group.add_argument("--restore", type=Path)
    ap.add_argument("--emit", action="store_true")
    args = ap.parse_args()
    mode, origin = args.mode, args.origin
    if mode is None and origin is None and not (args.run or args.restore or args.emit):
        report()
        return
    need(mode and origin, "specify the layout and build origin together")
    folder = HERE / "returns" / origin / mode
    if args.run:
        args.run.mkdir(parents=True, exist_ok=False)
        folder = serial.perform(mode, args.run, setup(mode, origin), stimulus, grade)
    if args.restore:
        serial.restore(
            mode,
            args.restore.read_text(),
            folder,
            validate=lambda m, f: verify(m, origin, f),
        )
    result = verify(mode, origin, folder)
    print(origin, mode, result["bytes"], result["wire"])
    for c in result["cases"]:
        print(c["sites"], c["first_rejected_trial"], c["first_slow_count_by_input"])
    if args.emit:
        serial.transport(mode, folder)


if __name__ == "__main__":
    main()
