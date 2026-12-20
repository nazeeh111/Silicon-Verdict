"""Verify histories from the arithmetic, controller and decoded image.

Standard library only. This reader uses neither the packet compiler nor
the placement search. The 19-edge lower bound is a counting argument
in solution.md. prove_budget checks the finite inequalities.
"""

import argparse
import gzip
import io
import json
import re
import zlib
from collections import Counter
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVISION = "274b075ecfba63c16d4f6c9b9680a31fd79015ee"
PLAN = "aaac27f9928c92a4086c067da3814baa599e6536f9277ec87cb770bcb082942e"
SELECTION = "b818065de4e7aa18368023493c58416b3b5afaeb8789226e878aa935801d47ac"
MODES = ("four", "exchange4")
PHASE = (0, 1, 3, 7, 15, 31, 63, 127, 255, 254, 252, 248, 240, 224, 192, 128)
ROLES = (0, 1, 1, 0, 2, 3, 3, 2)
ARITHMETIC = range(48, 112)
PARTS = {
    "four": "da5008df5816d48b86007ed5a934e10ca0ac867586b09d4e8fda276254010c08",
    "exchange4": "37f7daf5e3985e2450fa4c19c0dc46e837ca6b8ce4d311f99449f144b1131409",
}
DECODED = {
    "four": "f829cd586fbea6faac5341769bd643e4e10efef6d1ce117b33447aa6052be916",
    "exchange4": "a709f88fc87121a53221da03c374d75b890338fe4f67d9a41556742c7a28e3ab",
}


def need(ok, label):
    if not ok:
        raise ValueError(label)


def sha(blob):
    return sha256(blob).hexdigest()


def prove_budget():
    # One private write per previously equal pair is unavoidable. Even
    # when every one is useful there are four initially untouched copies.
    for transactions in range(1, 7):
        for writes in range(transactions + 1):
            clocks = 18 - 3 * transactions - writes
            if clocks < 0:
                continue
            for mask in range(16):
                # Each bit represents a duplicate pair that a write has reached.
                if mask.bit_count() > writes:
                    continue
                if mask != 15:
                    continue  # two copies still identical
                need(transactions == writes == 4, "unexpected cheap address pattern")
                # Four untouched copies plus one echo. Any collision costs a
                # required arithmetic bit. Extra clocks in one burst can only
                # reduce the number of differently observed snapshots.
                need(2 ** min(transactions, clocks) < 5, "insufficient counting bound")
    return 19


def old_corpus():
    rows = [(a, q, t, 15) for a, q in ((61, 0), (205, 2), (77, 114)) for t in range(4)]
    rows.extend((205, 2, 2, m) for m in range(16))
    rows.extend((77, 114, 2, 15, i, 90 + i) for i in range(15))
    rows.extend(
        (a, q, t, 15) for t in (0, 1, 3) for a, q in ((0, 0), (255, 255), (85, 170))
    )
    return rows


def programs():
    need(sha((HERE / "plan.md").read_bytes()) == PLAN, "protocol")
    raw = (HERE / "program.json").read_bytes()
    need(sha(raw) == SELECTION, "unrecognized program")
    doc = json.loads(raw)
    steps = doc["steps"]
    return doc, {
        "new": steps,
        "nine_masks": [
            (205, 2, k, m)
            for m in (15, 3, 3, 12, 5, 10, 6, 9, 12)
            for k in (1, 2, 3, 2)
        ],
        "no_overrides": [x[:4] for x in steps],
        "existing_52": old_corpus(),
    }


def crc(data):
    n = int.from_bytes(data, "big") << 8
    while n > 255:
        n ^= 263 << (n.bit_length() - 9)
    return data + bytes([n])


def step(data, a, mask, mapping):
    old = list(data)
    out = [
        a,
        old[1] ^ a,
        (old[2] * 2) % 256 + int(old[2] < 128),
        old[3] // 2 + (1 - old[3] % 2) * 128,
        255 - old[4],
        255 - a,
    ]
    out.extend(
        (a * 21 + 25 * q) % 256 if (mask >> index) & 1 else q
        for index, q in zip(mapping, old[6:14], strict=True)
    )
    out.append(old[14] ^ a)
    return out


def history(mode, rows):
    which = MODES.index(mode)
    roles = [r ^ which for r in ROLES]
    bits = []
    serial = bytearray()
    edges = age = last = 0
    for tag, row in enumerate(rows):
        need(
            len(row) in (4, 6) and all(type(v) is int and 0 <= v < 256 for v in row),
            "row",
        )
        a, b, clocks, mask = row[:4]
        need(0 <= clocks <= 3 and 0 <= mask <= 15, "pulse or mask")
        regs = [b] * 15
        actions = [(0, 0, 1, [0] * 15, 160), (31, b, 1, list(regs), 168)]
        if len(row) == 6:
            j, x = row[4:]
            need(0 <= j < 15, "private address")
            regs[j] = x
            actions.append((16 + j, x, 1, list(regs), 168))
        actions.append((48, 0, 1, list(regs), 160))
        for _ in range(clocks):
            regs = step(regs, a, mask, roles)
        actions.append((32 + mask, a, clocks, regs, 159 + 2**clocks))
        for op, value, n, values, status in actions:
            for seal in (0, 1):
                packet = crc(bytes([182 + seal, 196 + which, tag, op, value, n, 211]))
                start = PHASE[edges % 16]
                prev = 2**age - 1 + (last // 16) * 128
                if seal and n:
                    edges += n
                    age = 0 if op == 0 else age + n
                    last = (1 - last // 16) * 16 + 2**n - 1
                tick = PHASE[edges % 16]
                now = 2**age - 1 + (last // 16) * 128
                ack = [start, tick, prev, now, (80 if seal else 160) + (last & 15)]
                state = bytes([*values, status]) if seal else bytes(16)
                serial.extend(
                    packet + crc(bytes([107]) + packet[:6] + bytes(ack) + state)
                )
            # Independent logical order for the 144 held values.
            columns = [(q >> bit) & 1 for q in values for bit in range(8)]
            for q, width in ((status, 4), (tick, 8), (2**age - 1, 7), (last, 5)):
                columns.extend((q >> bit) & 1 for bit in range(width))
            need(len(columns) == 144, "history width")
            bits.append(columns)
    traces = ["".join(map(str, x)) for x in zip(*bits, strict=True)]
    return traces, edges, bytes(serial)


def census(codes, edges, serial, count):
    hits = Counter(codes)
    seals = len(codes[0])
    need(len(serial) == seals * 74, "serial size")
    return {
        "commands": seals,
        "edges": edges,
        "transactions": count,
        "uart_frames": 2 * seals,
        "serial_bytes": len(serial),
        "distinct_among_144": len(hits),
        "distinct_among_64": len({codes[x] for x in ARITHMETIC}),
        "identified": sum(hits[codes[x]] == 1 for x in ARITHMETIC),
        "signatures": sha("\n".join(codes).encode("ascii")),
    }


def verify():
    doc, tests = programs()
    expect = {}
    lower = prove_budget()
    for mode in MODES:
        expect[mode] = {}
        for key, trial in tests.items():
            result = census(*history(mode, trial), len(trial))
            need(doc["modes"][mode][key] == result, "declared performance")
            expect[mode][key] = (result["identified"], result["edges"])
        need(
            expect[mode]
            == {
                "new": (64, lower),
                "no_overrides": (0, 15),
                "existing_52": (44, 263),
                "nine_masks": (0, 180),
            },
            "unproved claim",
        )
    return expect


def formatted(data):
    return (json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(
        "ascii"
    )


def sites(netlist):
    # Extract FF output variables only. Combinational FF pass-through
    # aliases in the iCEbox output do not have a posedge.
    physical = []
    for line in netlist.decode("ascii").splitlines():
        if "posedge BURST" not in line:
            continue
        left, _, action = line.partition("*/")
        part = left.split()
        need(part[:2] == ["/*", "FF"] and len(part) == 5, "physical register")
        x, y, slot = map(int, part[2:])
        need(x > 0 and y > 0 and 0 <= slot < 8, "logic cell bounds")
        rhs = action.split("<=")[0].split()
        need(rhs[:4] == ["always", "@(posedge", "BURST)", "if"], "wrong clock")
        name = rhs[-1]
        need(name[0] == "n" and name[1:].isdigit(), "wire")
        physical.append((x, y, slot, name))
    need(
        len(physical) == 144
        and len({r[:3] for r in physical}) == 144
        and len({r[3] for r in physical}) == 144,
        "site uniqueness",
    )
    return sorted(physical)


def bind(mode, sites_list, serial, held):
    expected, n, wire = history(mode, programs()[1]["new"])
    need(n == 19 and wire == serial and len(wire) == 1480, "pin transcript")
    need(
        len(held) == 360
        and len(sites_list) == 144
        and len({row[:3] for row in sites_list}) == 144
        and sites_list == sorted(sites_list),
        "probe dimensions or order",
    )
    actual = [
        "".join(str((held[18 * t + i // 8] >> (i % 8)) & 1) for t in range(20))
        for i in range(144)
    ]
    need(Counter(expected) == Counter(actual), "unexpected steady states")
    results = []
    for j in ARITHMETIC:
        word = expected[j]
        need(actual.count(word) == 1, "nonunique arithmetic response")
        idx = actual.index(word)
        x, y, slot, name = sites_list[idx]
        address, bit = divmod(j, 8)
        results.append(
            {
                "address": address,
                "bit": bit,
                "role": ROLES[address - 6] ^ MODES.index(mode),
                "history": word,
                "index": idx,
                "x": x,
                "y": y,
                "slot": slot,
                "q": name,
            }
        )
    need(len({row["index"] for row in results}) == 64, "site reused")
    return results


def fixture(mode, pads, wire):
    # Rebuild all observations in the fixture from its preexisting, authenticated base.
    base = (HERE.parent / "pins_tb.sv").read_bytes()
    need(
        sha(base) == "7acb7ff9b44e47bdae1fc2456af11e09068952a37fae0041b5085f60b064dd79",
        "pin base",
    )
    old = base.decode("ascii").splitlines(keepends=True)
    target = []
    for line in old:
        line = line.replace("total!=9", "total!=20").replace(
            "repeat(950000)", "repeat(2100000)"
        )
        target.append(line)
        if '$display("FRAME ' in line:
            target.append('            if(!armed) $display("HELD %036h",{\n')
            target.extend(
                "                dut." + n + (",\n" if i else "\n")
                for i, (*_, n) in reversed(list(enumerate(pads)))
            )
            target.append("            });\n")
    stim = []
    for pos in range(20):
        frame = wire[74 * pos : 74 * (pos + 1)]
        need(len(frame) == 74, "transport")
        spacing = (109313, 177137, 51383, 238841, 139927)[pos % 5]
        stim.append(
            f"{frame[:8].hex()} {frame[8:37].hex()} {frame[37:45].hex()} {frame[45:].hex()} {frame[5]} {spacing}\n"
        )
    return "".join(target).encode(), "".join(stim).encode()


def inspect(mode, files):
    image = (
        HERE.parent / "records" / mode / "silicon-verdict-stopped.bin"
    ).read_bytes()
    need(
        sha(image) == PARTS[mode] and sha(files["post.v"]) == DECODED[mode],
        "configuration or decode",
    )
    pins = sites(files["post.v"])
    serial, held = files["serial.bin"], files["held.bin"]
    indexed = bind(mode, pins, serial, held)
    probe, stim = fixture(mode, pins, serial)
    doc = {
        "mode": mode,
        "image": sha(image),
        "netlist": sha(files["post.v"]),
        "fixture": sha(probe),
        "sites": sha(formatted(pins)),
        "stimulus": sha(stim),
        "serial": sha(serial),
        "held": sha(held),
        "solution": REVISION,
        "physical": False,
        "approved": False,
        "evidence": "fpga_simulation",
        "decision": "HOLD",
    }
    need(files["run.json"] == formatted(doc), "unrecognized probe receipt")
    lines = files["observe.log"].decode("ascii").splitlines()
    need(
        len(lines) == 63
        and lines[60:62]
        == ["CAUGHT 17 reset edges", "PASS 20 bursts, 40 frames, idle fault and reset"],
        "missing alias or completion",
    )
    need(
        re.fullmatch(r"pins_tb\.sv:\d+: \$finish called at \d+ \(1ps\)", lines[-1])
        is not None,
        "unexpected end",
    )
    for idx in range(20):
        for j in range(2):
            start = 74 * idx + 37 * j
            a = serial[start : start + 8].hex()
            b = serial[start + 8 : start + 37].hex()
            need(lines[3 * idx + j] == f"FRAME {a} {b}", "serial log")
        row = held[18 * idx : 18 * idx + 18][::-1].hex()
        need(lines[3 * idx + 2] == "HELD " + row, "held log")
    return indexed, probe, stim


def record(mode, root, fresh=False):
    raw = {
        key: (root / key).read_bytes()
        for key in ("run.json", "serial.bin", "held.bin", "observe.log")
    }
    if fresh:
        raw["post.v"] = (root / "post.v").read_bytes()
    else:
        f = zlib.decompressobj(wbits=31)
        raw["post.v"] = f.decompress((root / "post.v.gz").read_bytes(), 300000)
        need(f.eof and not f.unused_data and not f.unconsumed_tail, "compressed source")
    index, fixture_data, stim = inspect(mode, raw)
    if fresh:
        need(
            (root / "image.bin").read_bytes() == (root / "repacked.bin").read_bytes()
            and sha((root / "image.bin").read_bytes()) == PARTS[mode]
            and (root / "pins_tb.sv").read_bytes() == fixture_data
            and (root / "pins.txt").read_bytes() == stim,
            "changed input, instrumentation or repack",
        )
        buf = io.BytesIO()
        with gzip.GzipFile(
            fileobj=buf, mode="wb", filename="", mtime=0, compresslevel=9
        ) as stream:
            stream.write(raw.pop("post.v"))
        raw["post.v.gz"] = buf.getvalue()
    else:
        need(
            (root / "sites.json").read_bytes() == formatted(index),
            "misassigned flip-flop",
        )
    return index, raw


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument(
        "--record", type=Path, help="new archive after both simulations"
    )
    action.add_argument(
        "--compare", type=Path, help="full replay against an existing archive"
    )
    action.add_argument(
        "--program", action="store_true", help="integer budgets and signatures only"
    )
    action.add_argument("--one", nargs=2, metavar=("LAYOUT", "FOLDER"))
    args = cli.parse_args()
    print(verify(), flush=True)
    if args.program:
        return
    archive = HERE / "records"
    if args.one:
        mode, path = args.one
        need(mode in MODES, "layout")
        index, raw = record(mode, Path(path), True)
        if archive.exists():
            need(index == record(mode, archive / mode)[0], "changed map")
        print(mode, "64 locations", sha(formatted(index)), sha(raw["held.bin"]), "HOLD")
        return
    if args.record:
        all_data = {m: record(m, args.record / m, True) for m in MODES}
        archive.mkdir(exist_ok=False)
        for mode, (index, files) in all_data.items():
            folder = archive / mode
            folder.mkdir()
            for key, payload in {**files, "sites.json": formatted(index)}.items():
                with (folder / key).open("xb") as output:
                    output.write(payload)
    for mode in MODES:
        index, raw = record(mode, archive / mode)
        if args.compare:
            actual, other = record(mode, args.compare / mode, True)
            need(
                index == actual
                and all(
                    other[k] == raw[k] for k in ("held.bin", "serial.bin", "run.json")
                ),
                "replay",
            )
        print(mode, "64 locations", sha(formatted(index)), sha(raw["held.bin"]), "HOLD")


if __name__ == "__main__":
    main()
