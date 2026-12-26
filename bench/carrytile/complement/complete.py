"""All active bit positions, independent of timing targets. Program digests only."""

import argparse

from manufacturing.records import digest, formatted, require

from . import design, drive
from . import vectors as V

HERE = design.HERE
PLAN = "7d808f0a8ad1c8c93e4be1788ebb1e287bb8099562c4d11d20baf153b61fdc5b"
PRIOR = "d90d2f1cdb59d6fb8280000895f49a2ef9de60c6"
RESULTS = "0e0f4621f7a1af1c9cfdee8e3e42eb1abb51ca9ec21cb59d9688151418a9c858"
LOCK = HERE / "complete.json"
TESTS = 38784
SIZE = 108 * TESTS


def mask(i):
    require(type(i) is int and 0 <= i < 792, "trial index")
    if not i % 2:
        return 0
    if i % 4 == 3:
        return 0xFFFFFFFF
    return (1 << min(32, (i // 8) % 33 + 1)) - 1


def bench():
    data = V.bench()
    for old, new in ((V.TESTS, TESTS), (V.FORCED, SIZE)):
        key = str(old).encode()
        require(data.count(key) == 1, "observer")
        data = data.replace(key, str(new).encode())
    return data


def predicted():
    require(
        digest((HERE / "all-bits.md").read_bytes()) == PLAN
        and digest((HERE / "records/results.json").read_bytes()) == RESULTS
        and V.verify() == drive.HASH,
        "different reference experiment",
    )
    doc = design.load()
    original = V.streams()
    expected = bytearray()
    selected = bytearray()
    positions = []
    counts = [0, 0]
    for second in (False, True):
        for i in range(792):
            pre, post, _ = V.expected(i, second, doc)
            watch = mask(i)
            require(V.targets(doc, i) & ~watch == 0, "missing former target")
            positions.append(f"{watch:08x}\n")
            a, q = design.values(doc, i, second)
            if i % 2:
                difference = (a + q) ^ (a + q + 1) if i % 4 == 1 else 0xFFFFFFFF
                require(watch == difference & 0xFFFFFFFF, "direction")
                counts[(i // 2) % 2] += watch.bit_count()
            for bit, block in V.injections(pre, post, watch):
                expected.extend(block)
                if (V.targets(doc, i) >> (bit % 32)) & 1:
                    selected.extend(block)
    require(
        selected == original["faults.bin"]
        and counts == [6720, 12672]
        and len(expected) == SIZE,
        "not a superset",
    )
    return {
        **original,
        "masks.hex": "".join(positions).encode(),
        "faults.bin": bytes(expected),
    }


def check(record=False):
    streams = predicted()
    data = formatted(
        {
            "schema": "sv-complement-all-1",
            "source": PRIOR,
            "plan": PLAN,
            "parent": drive.HASH,
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "bench": digest(bench()),
            "definition": digest((HERE / "complete.py").read_bytes()),
            "injections_per_layout": TESTS,
            "visible_per_layout": TESTS // 2,
            "files": {
                k: {"bytes": len(val), "sha256": digest(val)}
                for k, val in streams.items()
            },
        }
    )
    if record and not LOCK.exists():
        with LOCK.open("xb") as f:
            f.write(data)
    require(LOCK.read_bytes() == data, "updated predictions")
    return streams


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    streams = check(p.parse_args().record)
    print(
        "Freeze",
        digest(LOCK.read_bytes()),
        "predicted",
        len(streams["faults.bin"]),
        "bytes",
        digest(streams["faults.bin"]),
    )
