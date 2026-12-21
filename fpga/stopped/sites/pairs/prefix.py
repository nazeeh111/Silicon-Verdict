"""Generate efficient prefixes or check both orders against the complete paired corpus."""

import argparse
import csv
import importlib.util
import io
import json
import subprocess
import tempfile
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("local_minimum", HERE / "minimum.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
PIN = "60868789a6cfe85591d696e534a81a6f6256883e5da0091a6d8bf602480c2cf4"
PROGRAMS = ("detect", "diagnose")


def book():
    m.pinned(
        "distance-plan.md",
        "7262f40e82832c57f1f33e5e623cadf1f621a43a00c766f85b5539bee74a2187",
    )
    m.pinned(
        "prefix-plan.md",
        "7d504e01edac56159bb2c07588ffb2e6225fce564ec81772e31a6d0e3f0a9904",
    )
    data = json.loads(m.pinned("order.json", PIN))
    check(data)
    return data


def check(data):
    m.need(
        data["physical"] is data["approved"] is False and data["decision"] == "HOLD",
        "scope",
    )
    for key in (*PROGRAMS, "repeat"):
        order = data[key]
        m.need(
            len(order) == len(set(order)) == 64
            and all(type(x) is int and 0 <= x < 128 for x in order)
            and set(order) == set(data["repeat"]),
            "invalid order",
        )


def addresses(data, key, limit):
    m.need(
        key in PROGRAMS and type(limit) is int and 0 <= limit <= 32768, "prefix bounds"
    )
    for i in range(limit):
        block, j = divmod(i, 64)
        yield 128 * block + data[key if not block else "repeat"][j]


def distance(key, n):
    m.need(key in PROGRAMS and type(n) is int and 0 <= n <= 32768, "input count")
    if n < 8:
        return int(n >= (6 if key == "detect" else 5))
    return n // 4


def rows(data, key, n):
    target = 3 if key == "detect" else 4
    for rank, address in enumerate(addresses(data, key, n), 1):
        yield [
            rank,
            address,
            address % 256,
            address // 256,
            int(rank >= target),
            distance(key, rank),
        ]


def contradiction(images, basis, proof):
    # Three inputs can hit three disjoint detection sets only by spending
    # one in each. A five-input extension must also hit the fourth disjoint
    # set. Retain the full range of 128 residues for the last free address.
    other, *detect = [m.pattern(images, p) for p in basis]
    m.need(len(detect) == 3 and all(p[1] == 0 for p in basis[1:]), "packing labels")
    m.need(
        len(set.union(other, *detect)) == sum(map(len, [other, *detect])),
        "disjointness",
    )
    m.need([len(z) for z in [other, *detect]] == [16, 16, 32, 32], "support")
    tests = [m.pattern(images, x, True) for x in proof["detect"]]
    extras = [m.pattern(images, x) for x in proof["diagnose"]]
    n3 = n4 = 0
    for triple in product(*detect):
        if any(r.isdisjoint(triple) for r in tests):
            continue
        n3 += 1
        missed = [s for s in extras if s.isdisjoint(triple)]
        for a in other:
            n4 += 1
            free = set(range(128))
            for constraint in missed:
                if a not in constraint:
                    free.intersection_update(constraint)
                    if not free:
                        break
            m.need(not free, "undischarged five-input extension")
    m.need(n3 == proof["triples"] and n4 == proof["fourths"], "branch total")
    return n3, n4 * 128


def binary(stream, data, images):
    # Transmit the actual 65,536-byte functions. The reader receives neither
    # the fitted antichain nor any candidate cost or proof from the search.
    for k in (*PROGRAMS, "repeat"):
        stream.write(bytes(data[k]))
    for image in images.values():
        ids = {}
        table = []
        for g in image.groups:
            kernel = image.samples[g[0]][:8]
            table.append([ids.setdefault(buf, len(ids)) for buf in kernel])
        for value in (len(table), len(ids), *(i for row in table for i in row)):
            stream.write(value.to_bytes(2, "little"))
        for col in ids:
            stream.write(col)


def direct(data, images, cxx):
    with tempfile.TemporaryDirectory(
        ignore_cleanup_errors=True, dir=HERE.parents[3] / "build", prefix="order-"
    ) as folder:
        exe = Path(folder) / "order"
        subprocess.run(
            [
                cxx,
                "-std=c++17",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-pedantic",
                "-O3",
                str(HERE / "order.cc"),
                "-o",
                str(exe),
            ],
            check=True,
        )
        with subprocess.Popen([str(exe)], stdin=subprocess.PIPE) as process:
            try:
                binary(process.stdin, data, images)
            finally:
                process.stdin.close()
            m.need(process.wait(timeout=7200) == 0, "direct check failed")


def first_join(data, images):
    """A targeted check before the independent all-block C++ replay."""
    for key in PROGRAMS:
        seq = list(addresses(data, key, 68))
        for name, left, right in m.record()["objectives"]["diagnose"]["lower"][
            "disjoint"
        ]:
            im = images[name]
            a = im.code(left, seq)
            b = im.code(right, seq)
            m.need(
                sum(u != v for u, v in zip(a, b, strict=True)) >= 17,
                "broken first join",
            )


def exception(data, images):
    im = images["four"]
    x, y = (im.samples[k][:8] for k in (13, 36))
    ties = [i for i, row in enumerate(zip(*x, *y, strict=True)) if row[:8] == row[8:]]
    m.need(ties == list(range(0, 65536, 257)), "A and Q equality pattern")
    for key in PROGRAMS:
        seq = set(addresses(data, key, 32768))
        m.need(len(seq.difference(ties)) == 32640, "exceptional class distance")


def verify(data, images):
    doc = m.record()
    check(data)
    for key in PROGRAMS:
        sequence = list(addresses(data, key, 32768))
        m.need(
            len(set(sequence)) == 32768 and max(sequence) < 65536, "distinct addresses"
        )
        want = 3 if key == "detect" else 4
        for n in range(9):
            m.need(
                (m.unresolved(images, sequence[:n], True) == 0) == (n >= want),
                "detection stop",
            )
            m.need(
                (m.unresolved(images, sequence[:n], False) == 0)
                == bool(distance(key, n)),
                "diagnostic stop",
            )
    first_join(data, images)
    exception(data, images)
    basic = doc["objectives"]["diagnose"]["lower"]
    m.need(m.lower(images, basic, False) == 5, "minimum proof")
    return contradiction(images, basic["disjoint"], data["lower"])


def save(folder, key, n):
    text = io.StringIO(newline="")
    output = csv.writer(text, lineterminator="\n")
    output.writerow(["index", "address", "a", "q", "detect", "diagnostic_distance"])
    output.writerows(rows(book(), key, n))
    with folder.open("xb") as f:
        f.write(text.getvalue().encode("ascii"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--csv", type=Path, help="new file, simulation operands only")
    action.add_argument(
        "--verify",
        action="store_true",
        help="verify all prefixes with a C++17 compiler",
    )
    parser.add_argument("--cxx", default="c++")
    parser.add_argument("--policy", choices=PROGRAMS, default="diagnose")
    parser.add_argument("--count", type=int, default=12)
    args = parser.parse_args()
    if args.csv:
        save(args.csv, args.policy, args.count)
        print(args.count, "digital probes. No hardware. HOLD")
    else:
        examples = book()
        inputs = {mode: m.Image(mode) for mode in m.IMAGES}
        a, b = verify(examples, inputs)
        print(a, "candidate triples.", b, "extensions rejected.", flush=True)
        (HERE.parents[3] / "build").mkdir(exist_ok=True)
        direct(examples, inputs, args.cxx)
        print(
            "Both 32,768-input policies checked. Three then five is impossible. Simulation only."
        )
