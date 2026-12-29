"""Read the paired experiment without the optimizer, model or project imports."""

import argparse
import hashlib
import json
import struct
import subprocess
import tempfile
import zlib
from collections import Counter
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOTAL = 1 << 65
MAX = (1 << 32) - 1
ORDERS = ("carrytile", "carryfliptile")
CHIPS = tuple(f"{name}-f{w}" for name, w in product(ORDERS, (0, 8, 32)))
CORNERS = ("ff", "tt", "ss")
RUNS = ("rtl", "mapped", "routed")


def confirm(ok, what):
    if not ok:
        raise ValueError(what)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unpack(blob, n):
    reader = zlib.decompressobj()
    data = reader.decompress(blob, n + 1)
    confirm(
        reader.eof and not reader.unused_data and len(data) == n, "bad response stream"
    )
    return data


def timing(blob):
    confirm(len(blob) == 4 * 9216, "wrong table length")
    values = struct.unpack("<9216I", blob)
    keys = product(CHIPS, CORNERS, (0, 1), (0, 1), (0, 1), range(32), (0, 1))
    confirm(0 < min(values) and max(values) < 125000000, "period range")
    return dict(zip(keys, values, strict=True))


def rows(table, width, t, policy):
    """Enumerate only Q coordinates used by at least one primary target."""
    out = []
    for c, k in product(range(2), range(33)):
        mask = 2**k - 1
        diff = ((mask + c) ^ (mask + 1 - c)) & MAX
        options = []
        for name in ORDERS:
            chip = f"{name}-f{width}"
            for lane in (0, 1):
                options.append(
                    [
                        max(
                            (table[chip, t, use, c, lane, j, ((mask + c) >> j) & 1], j)
                            for j in range(32)
                            if diff >> j & 1
                        )
                        for use in (0, 1)
                    ]
                )
        touched = sorted({pair[0][1] for pair in options})
        n = 2 ** (64 - min(32, k + 1) - len(touched))
        for step in range(2 ** len(touched)):
            word = sum(1 << x for pos, x in enumerate(touched) if step >> pos & 1)
            a = mask ^ word
            prior = (a + word + c) & MAX
            after = (a + word + (1 - c)) & MAX
            period = []
            bits = []
            registers = []
            selectors = [15, 15]
            for i, (off, on) in enumerate(options):
                j = off[1]
                invert = policy == "encode" and j < width and ((word ^ prior) >> j) & 1
                p, actual = on if invert else off
                confirm(
                    j == actual and ((prior ^ after) >> j) & 1, "unstable nomination"
                )
                period.append(p)
                bits.append(j)
                bank = a ^ mask
                if invert:
                    bank ^= 2**width - 1
                    selectors[i // 2] -= 4 << (i % 2)
                if ((prior >> j) & 1) != c:
                    selectors[i // 2] += 16 << (i % 2)
                registers.append(bank)
            seen = all(
                (v ^ after) >> j & 1 for v, j in zip(registers, bits, strict=True)
            )
            gaps = period[0] - period[1], period[3] - period[2]
            out.append(
                (n, seen, gaps, period, bits, a, word, c, k, registers, selectors)
            )
    confirm(sum(row[0] for row in out) == TOTAL, "population")
    return out


def feasible(row, g):
    p = row[3]
    windows = []
    for pair in (p[:2], p[2:]):
        small, large = min(pair) + g + 25000, max(pair) - g - 25000
        left, remainder = divmod(small, 1000)
        lo = left + int(remainder != 0)
        hi = (large - 1) // 1000
        if hi < lo:
            return None
        windows.append((lo, hi))
    return windows


def best(candidates, g, rule):
    """Filter independently, then count over attainable left endpoints."""
    available = [(windows, row) for row in candidates if (windows := feasible(row, g))]
    mass = sum(r[0] for _, r in available)
    xs = {a for ((a, _), _), _ in available}
    ys = {b for (_, (b, _)), _ in available}
    if rule == "common":
        xs |= ys
    maximum = 0
    ticks = []
    for x in sorted(xs):
        possible = [
            (l, r, member[0]) for ((a, b), (l, r)), member in available if a <= x <= b
        ]
        for y in [x] if rule == "common" else sorted(ys):
            n = sum(w for l, h, w in possible if l <= y <= h)
            if n > maximum:
                maximum = n
                ticks = [x, y]
    winners = [
        row
        for intervals, row in available
        if ticks
        and all(l <= q <= h for q, (l, h) in zip(ticks, intervals, strict=True))
    ]
    confirm(sum(row[0] for row in winners) == maximum, "winning count")
    return mass, maximum, ticks, winners


def outcomes(data, positions, table):
    """Bind all recorded solutions to independent arithmetic and all pin trials."""
    expected = {
        f"{w}/{t}/{p}" for w, t, p in product((0, 8, 32), CORNERS, ("encode", "plain"))
    }
    confirm(
        set(data["panels"]) == expected and len(positions["observed"]) == 9,
        "design panels",
    )
    found = 0
    witnesses = {}
    for label, entry in data["panels"].items():
        w, t, policy = label.split("/")
        records = rows(table, int(w), t, policy)
        reverse = [row for row in records if row[2][0] * row[2][1] < 0]
        clear = [row for row in reverse if min(map(abs, row[2])) > 50000]
        useful = [row for row in clear if row[1]]
        tally = {
            "total": TOTAL,
            "visible": sum(r[0] for r in records if r[1]),
            "reversals": sum(r[0] for r in reverse),
            "strict": sum(r[0] for r in clear),
            "strict_visible": sum(r[0] for r in useful),
        }
        confirm(tally == entry["counts"], "eligibility")
        for rule in ("common", "separate"):
            for g in (0, 25000, 95750, 250000):
                area, n, ticks, hits = best(useful, g, rule)
                report = entry["tolerances_fs"][str(g)]
                confirm(
                    report["eligible"] == area
                    and report[rule] == {"count": n, "requests_ps": ticks},
                    "primary choice",
                )
                found += 1
                if g == 25000 and hits:
                    witnesses[label + "/" + rule + "/0"] = hits
                    witness = entry["witnesses"][rule]
                    _, _, gaps, delay, bits, a, q, c, k, reg, ctrl = hits[0]
                    example = witness["case"]
                    confirm(
                        witness["requests_ps"] == ticks
                        and [example[key] for key in ("a", "q", "c", "k")]
                        == [a, q, c, k]
                        and example["visible"]
                        and example["before"] == (a + q + c) & MAX
                        and example["after"] == (a + q + 1 - c) & MAX,
                        "witness",
                    )
                    for j, order in enumerate(ORDERS):
                        pair = slice(2 * j, 2 * j + 2)
                        confirm(
                            example["orders"][j]
                            == {
                                "mode": order + "-f" + w,
                                "gap_fs": gaps[j],
                                "registers": reg[pair],
                                "targets": bits[pair],
                                "periods_fs": delay[pair],
                                "setting": ctrl[j],
                            },
                            "witness order",
                        )
            if policy == "plain":
                continue
            for minimum in (0, 1, 4, 8):
                filtered = [r for r in useful if min(r[4]) >= minimum]
                area, n, ticks, hits = best(filtered, 25000, rule)
                panel = positions["observed"][label][str(minimum)]
                by_bit = Counter()
                by_class = Counter()
                for r in hits:
                    by_bit[str(min(r[4]))] += r[0]
                    by_class[f"{r[7]}/{r[8]}"] += r[0]
                confirm(
                    panel["individually_eligible"] == area
                    and panel[rule]
                    == {
                        "by_class": dict(by_class),
                        "by_minimum": dict(by_bit),
                        "whole_count": n,
                        "requests_ps": ticks,
                        "components": len(hits),
                    },
                    "restricted choice",
                )
                found += 1
                if minimum and hits:
                    witnesses[label + "/" + rule + "/" + str(minimum)] = hits
    print(
        "Verified",
        found,
        "optima including",
        len(witnesses),
        "positive schedule groups at 25 ps",
    )
    return witnesses


def program(row, order, arm):
    _, _, _, _, positions, a, q, c, _, registers, cfg = row
    held = arm.endswith("_held")
    bypass = arm.startswith("bypass")
    indexes = positions[2 * order : 2 * order + 2]
    private = registers[2 * order : 2 * order + 2]
    mode = cfg[order] + 64 * held + 128 * bypass
    state = c if held else 1 - c

    def little(word):
        return word.to_bytes(4, "little")

    answer = (a + q + state) & MAX
    results = [
        MAX * (state ^ ((mode >> (4 + j)) & 1)) if bypass else answer for j in range(2)
    ]
    controls = little(a)
    common = bytes(8) + controls
    old = (
        little(private[0])
        + little(private[1])
        + common
        + bytes((164 + c, mode, 0, 0, 0, 0, 241))
    )
    new = (
        little(results[0])
        + little(results[1])
        + common
        + bytes((164 + 2 * c + state, mode, 255 * state, 255 * state, 173, 0, 244))
    )

    def twice(bank):
        return bank + bank[::-1]

    normal = twice(old) + twice(new)
    gate = bytearray(normal)
    for lane, bit in enumerate(indexes):
        b = bytearray(new)
        byte = lane * 4 + bit // 8
        flag = 2 ** (bit % 8)
        b[byte] ^= (b[byte] ^ old[byte]) & flag
        confirm((b == new) == held, "retained-bit visibility")
        gate.extend(twice(b) + twice(new))
    bus = [0x10000] * 3
    for address, bytes_ in ((148, controls), (128, old[:8])):
        for i, value in enumerate(bytes_):
            bus.append(3 * 2**16 + 256 * (address + i) + value)
    bus.extend([0x39800 + c, 0x3C000 + mode, 0x3C000 + mode])
    scan = [0x20000 + 256 * i for i in [*range(27), *reversed(range(27))]]
    bus += scan + [0x3C1AD, 0x3C1AD] + scan
    command = (
        f"{indexes[0]} {indexes[1]}\n" + "".join(f"{i:05x}\n" for i in bus)
    ).encode("ascii")
    return command, normal, bytes(gate), held


def compare(chip, folder, witnesses):
    index = json.loads((folder / "record.json").read_bytes())
    confirm(
        index["decision"] == "HOLD"
        and index["mode"] == chip
        and index["unique"] == len(index["cases"])
        and index["physical"] is index["approved"] is False
        and index["measurements"] == 0
        and index["evidence"] == "digital_simulation",
        "record identity",
    )
    order = ORDERS.index(chip.split("-")[0])
    width = chip.split("-f")[-1]
    labels = {}
    for group, cases in witnesses.items():
        if group.split("/")[0] != width:
            continue
        for i, row in enumerate(cases):
            for arm in ("arithmetic", "arithmetic_held", "bypass", "bypass_held"):
                labels[f"{group}/{i}/{arm}"] = program(row, order, arm)
    actual = []
    for claims in index["cases"]:
        values = {labels.pop(k) for k in claims}
        confirm(len(values) == 1, "non-identical program reuse")
        actual.append(values.pop())
    confirm(
        not labels and len({c[0] for c in actual}) == len(actual),
        "missing or repeated programs",
    )
    commands = b"".join(c[0] for c in actual)
    confirm(sha(commands) == index["commands"], "program digest")
    for phase in RUNS:
        confirm(
            index["files"][phase]["commands.txt"] == sha(commands), "input identity"
        )
        expect = b"".join(row[1 if phase == "rtl" else 2] for row in actual)
        saved = unpack((folder / (phase + ".bin.z")).read_bytes(), len(expect))
        confirm(
            saved == expect
            and index["responses"][phase]
            == {
                "uncompressed": len(expect),
                "digest": sha(expect),
                "injected": 0 if phase == "rtl" else 2 * len(actual),
                "visible": 0
                if phase == "rtl"
                else 2 * sum(not row[3] for row in actual),
            },
            "pin evidence",
        )
    return index, commands


def exercise(folder, index, commands):
    rtl = (folder / "rtl" / (index["mode"] + ".v")).read_bytes()
    fixture = (folder / "rtl" / "pins.sv").read_bytes()
    confirm(
        index["files"]["rtl"]["dut.v"] == sha(rtl)
        and index["files"]["rtl"]["pins.sv"] == sha(fixture),
        "bundled Verilog",
    )
    with tempfile.TemporaryDirectory(prefix="sv-orders-") as root:
        d = Path(root)
        for k, v in (("dut.v", rtl), ("pins.sv", fixture), ("commands.txt", commands)):
            (d / k).write_bytes(v)
        n = index["unique"]
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "tb",
                "-DCOUNT=" + str(n),
                "-DSV_CARRY_LOGIC",
                "-o",
                "simulation",
                "dut.v",
                "pins.sv",
            ],
            cwd=root,
            check=True,
            timeout=360,
        )
        result = subprocess.run(
            ["vvp", "simulation"],
            cwd=root,
            check=True,
            capture_output=True,
            timeout=1200,
        )
        confirm(
            f"PASS shots={n} clocks={20 * n} injections=0".encode()
            in result.stdout.splitlines()
            and sha((d / "pins.bin").read_bytes())
            == index["responses"]["rtl"]["digest"],
            "fresh RTL",
        )


def main(root, run):
    manifest = json.loads((root / "index.json").read_bytes())
    confirm(
        manifest["physical"] is manifest["approved"] is False
        and manifest["decision"] == "HOLD"
        and manifest["measurements"] == 0,
        "simulation only",
    )
    for name, h in manifest["sha256"].items():
        path = root / name
        confirm(
            path.resolve().is_relative_to(root.resolve())
            and sha(path.read_bytes()) == h,
            "changed file " + name,
        )
    data = json.loads((root / "results.json").read_bytes())
    focus = json.loads((root / "positions.json").read_bytes())
    confirm(
        data["plan"] == sha((root / "plan.md").read_bytes())
        and data["population"] == TOTAL
        and data["evidence"] == "model_on_extracted_static_timing"
        and data["source_sha256"] == manifest["original_sha256"]
        and focus["results_sha256"] == sha((root / "results.json").read_bytes())
        and all(
            doc["physical"] is doc["approved"] is doc["prospective"] is False
            and doc["measurements"] == 0
            and doc["decision"] == "HOLD"
            for doc in (data, focus)
        ),
        "model only",
    )
    table = timing((root / "timing.u32le").read_bytes())
    witnesses = outcomes(data, focus, table)
    totals = Counter()
    for chip in CHIPS:
        doc, commands = compare(chip, root / "demo" / chip, witnesses)
        if run:
            exercise(root, doc, commands)
        totals["trials"] += doc["unique"]
        for row in doc["responses"].values():
            totals.update(
                {name: row[name] for name in ("uncompressed", "visible", "injected")}
            )
    print(
        "Verified",
        totals["trials"],
        "transactions per tier,",
        totals["uncompressed"],
        "pin bytes,",
        totals["visible"],
        "visible of",
        totals["injected"],
        "forced register cases",
    )
    if run:
        print("Reproduced all six RTL runs with Icarus Verilog")
    print("All evidence is simulated. No device data or hardware approval.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--simulate-rtl",
        action="store_true",
        help="rerun the six RTL models with Icarus",
    )
    main(ROOT, cli.parse_args().simulate_rtl)
