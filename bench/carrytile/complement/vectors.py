"""Generate all paired transactions and independent byte predictions, without I/O."""

import argparse
from functools import lru_cache
from pathlib import Path
from struct import pack

from bench.carrytile import protocol
from bench.carrytile.targets import observe
from firmware import tile_capture
from manufacturing.records import digest, formatted, require

from . import design

HERE = Path(__file__).resolve().parent
LOCK = HERE / "frozen.json"
ORDERS = 1584
COUNT = ORDERS * 124
FIRES = ORDERS * 16
CLEAN = ORDERS * 108
TESTS = 5760
FORCED = TESTS * 108
TABLE = "9a03fd8880455e62075629392888bca04a662c7bdab8abe97a7471a7b198c462"
PREDICTIONS = "8e16df778388b9c9facc6565edddfc2a12abf1f0098e3c30f72a422dd1f76493"


def program(data, i, second):
    a, q = design.values(data, i, second)
    original = protocol.TRIALS[i]
    steps = list(tile_capture.sequence(original))
    for k, u in enumerate(pack("<II", a, q)):
        steps[k + 3] = steps[k + 3]._replace(data=u)
    require(
        len(steps) == 124 and sum(s.edge for s in steps) == 16, "transaction dimensions"
    )
    return tuple(steps)


def expected(i, second, doc):
    a, q = design.values(doc, i, second)
    return observe.truth(i, a, q)


def targets(doc, i):
    return doc["rows"][i // 8]["masks"][i // 4 % 2] if i % 2 else 0


def oracle(i, steps):
    """Decode the actual write stream without consulting Trial or the design table."""
    require(
        len(steps) == 124 and all(s.encode() == "10000\n" for s in steps[:3]),
        "missing reset",
    )
    data = steps[3:14]
    require(
        all(s.edge and s.reset_n for s in data)
        and [s.op for s in data]
        == [148, 149, 150, 151, 144, 145, 146, 147, 152, 192, 192],
        "address order",
    )
    a = int.from_bytes([s.data for s in data[:4]], "little")
    q = int.from_bytes([s.data for s in data[4:8]], "little")
    initial = i // 4 % 2
    final = initial ^ (i % 2)
    command = 15 + (128 if i % 4 >= 2 else 0) + (64 if i % 2 == 0 else 0)
    require([s.data for s in data[8:]] == [initial, command, command], "mode")
    for start in (14, 70):
        require(
            [tuple(s) for s in steps[start : start + 54]]
            == [(1, False, x, 0) for x in list(range(27)) + list(range(26, -1, -1))],
            "stopped scan",
        )
    require(all(tuple(s) == (1, True, 193, 173) for s in steps[68:70]), "pulse pair")
    wanted = final * 0xFFFFFFFF if command & 128 else (a + q + final) & 0xFFFFFFFF
    pre = pack("<II8xI", q, q, a) + bytes([164 | initial, command, 0, 0, 0, 0, 209])
    post = pack("<II8xI", wanted, wanted, a) + bytes(
        [164 | (initial << 1) | final, command, 255 * final, 255 * final, 173, 0, 212]
    )
    return pre, post, post[:8] + post[16:25] + bytes([2, 212])


def scans(data):
    return data + data[::-1]


def injections(pre, post, mask):
    for lane in range(2):
        for bit in range(32):
            if mask >> bit & 1:
                index = 32 * lane + bit
                b, m = divmod(index, 8)
                tmp = bytearray(post)
                if (pre[b] ^ post[b]) >> m & 1:
                    tmp[b] ^= 1 << m
                yield index, scans(bytes(tmp)) + scans(post)


@lru_cache(1)
def streams():
    require(
        digest(design.PATH.read_bytes()) == TABLE
        and digest((HERE / "predictions.json").read_bytes()) == PREDICTIONS
        and digest((HERE / "plan.md").read_bytes()) == design.PLAN,
        "input identity",
    )
    table = design.load()
    operations, masks, nominal, faults, selected = (
        bytearray(),
        bytearray(),
        bytearray(),
        bytearray(),
        [],
    )
    commands, banks = [], []
    for second in (False, True):
        for i in range(792):
            steps = program(table, i, second)
            pre, post, four = expected(i, second, table)
            require((pre, post, four) == oracle(i, steps), "two byte readers disagree")
            operations.extend("".join(s.encode() for s in steps).encode())
            qmask = targets(table, i)
            masks.extend(f"{qmask:08x}\n".encode())
            nominal.extend(scans(pre) + scans(post))
            for bit, reply in injections(pre, post, qmask):
                faults.extend(reply)
                if reply[:54] != reply[54:]:
                    selected.append((i, bit))
            # Four-edge pin capture with the same operands and the same arm settings.
            tokens = (
                bytes(b for step in steps[3:14] for b in (step.op, step.data))
                + bytes(tile_capture.FIRE) * 4
            )
            j = len(banks)
            commands.append(f"{j} 15 {tokens.hex()} {four.hex()}\n")
            banks.append([j, four.hex()])
    require(
        len(operations) == COUNT * 6
        and len(masks) == ORDERS * 9
        and len(nominal) == CLEAN
        and len(faults) == FORCED
        and len(selected) == len(set(selected)) == TESTS // 2,
        "incomplete exposure",
    )
    return {
        "steps.hex": bytes(operations),
        "masks.hex": bytes(masks),
        "banks.bin": bytes(nominal),
        "faults.bin": bytes(faults),
        "commands.txt": "".join(commands).encode("ascii"),
        "expected.json": formatted(banks),
    }


def bench():
    template = (HERE.parent / "targets/faults.sv").read_bytes()
    for old, new in ((38016, FIRES), (256608, CLEAN), (4320, TESTS), (466560, FORCED)):
        needle = str(old).encode()
        require(template.count(needle) == 1, "changed testbench")
        template = template.replace(needle, str(new).encode())
    return template


def identity():
    reports = streams()
    return {
        "schema": "sv-complement-forecast-v1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "plan": design.PLAN,
        "registration": design.SOURCE,
        "operands": TABLE,
        "predictions": PREDICTIONS,
        "hardware": "none",
        "transactions_per_layout": ORDERS,
        "clean_bytes_per_layout": CLEAN,
        "injections_per_layout": TESTS,
        "fault_and_release_bytes_per_layout": FORCED,
        "expected_visible_per_layout": TESTS // 2,
        "observer": digest(bench()),
        "files": {
            k: {"bytes": len(data), "sha256": digest(data)}
            for k, data in reports.items()
        },
        "implementation": {
            f: digest((HERE / f).read_bytes())
            for f in (
                "contract.ys",
                "contract.v",
                "design.py",
                "check.py",
                "vectors.py",
                "../targets/faults.sv",
                "../../../firmware/tile_capture.py",
            )
        },
    }


def verify(record=False):
    data = formatted(identity())
    if record and not LOCK.exists():
        with LOCK.open("xb") as file:
            file.write(data)
    require(LOCK.read_bytes() == data, "frozen input changed")
    return digest(data)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument(
        "--export",
        type=Path,
        help="new directory for simulation inputs and predictions",
    )
    cli.add_argument(
        "--example",
        type=int,
        choices=range(792),
        metavar="0..791",
        help="one case, both settings",
    )
    opt = cli.parse_args()
    print("Forecast", verify(opt.record), "no hardware access")
    if opt.export:
        opt.export.mkdir(exist_ok=False, parents=True)
        for k, body in streams().items():
            with (opt.export / k).open("xb") as out:
                out.write(body)
    if opt.example is not None:
        for second in (False, True):
            case = design.load()
            idx = opt.example
            a, q = design.values(case, idx, second)
            pre, post, _ = expected(idx, second, case)
            print(f"A={a:08x} Q={q:08x} targets={targets(case, idx):08x}")
            print("Armed", pre.hex(), "expected", post.hex())
            print(
                "Observable",
                f"{(int.from_bytes(post[:4], 'little') ^ q) & targets(case, idx):08x}",
            )
            print(
                " ".join(
                    s.encode().strip() for s in program(case, idx, second) if s.edge
                )
            )


if __name__ == "__main__":
    main()
