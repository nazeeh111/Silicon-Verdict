"""Reconstruct all simultaneous event streams and compare their Linux digests.

No simulator, acquisition code or device is used. A supplied run directory
adds a byte-for-byte check against the actual compressed Icarus outputs.
"""

import argparse
import hashlib
import json
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from . import read_simultaneous as reader

HOME = Path(__file__).resolve().parent
ROOT = HOME / "records"
EVENTS = ROOT / "simultaneous/icarus.json"
LIMIT = 2**32
CASES = 13648


def need(flag, what):
    if not flag:
        raise ValueError(what)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def event(a, q, carry, copy, active):
    """The two banks with 27 scan addresses, individually specified."""
    mode = 15 + 128 * copy + 64 * (1 - active)
    loads = bytearray()
    for address, operand in ((148, a), (144, q)):
        for i in range(4):
            loads.extend((address + i, operand >> (8 * i) & 255))
    loads.extend((152, carry, 192, mode, 192, mode))
    after = carry ^ active
    result = (LIMIT - 1) * after if copy else (q + a + after) % LIMIT
    pre = bytearray(27)
    post = bytearray(27)
    for offset in (0, 4):
        pre[offset : offset + 4] = q.to_bytes(4, "little")
        post[offset : offset + 4] = result.to_bytes(4, "little")
    pre[16:20] = post[16:20] = a.to_bytes(4, "little")
    pre[20:] = bytes((164 | carry, mode, 0, 0, 0, 0, 209))
    post[20:] = bytes(
        (164 | 2 * carry | after, mode, 255 * after, 255 * after, 173, 0, 212)
    )
    return loads.hex(), bytes(pre + pre[::-1] + post + post[::-1])


def procedures(schedule):
    commands = []
    banks = []
    options = defaultdict(list)
    for name in reader.ORDER:
        rows = schedule["representatives"][name]
        for arm in (0, 1):
            for index, words in enumerate(rows):
                family, k = divmod(index, 33)
                p = sum(
                    (1 << j)
                    for j in range(32)
                    if j < k or (j > k and (family == 2 or family == 1 and j % 2))
                )
                for v in words:
                    q = v if arm == 0 else LIMIT - 1 - v
                    for carry in (0, 1):
                        for branch in (0, 1):
                            for active in (0, 1):
                                cmd, data = event(p ^ q, q, carry, branch, active)
                                if active:
                                    options[name, index, carry, branch].append(
                                        len(commands)
                                    )
                                commands.append(cmd)
                                banks.append(data)
    need(len(commands) == len(banks) == CASES, "population")
    return commands, banks, options


def joint(banks, options, rows):
    """Use actual capture addresses to locate the earliest observable pair."""
    targets = defaultdict(Counter)
    for name in reader.ORDER:
        for row, carry, a, b in rows:
            if a is None or b is None:
                continue
            pair = (a, 32 + b)
            hit = sum(2**j for j in pair)
            for copy in (0, 1):
                for i in options[name, row, carry, copy]:
                    pre = int.from_bytes(banks[i][:8], "little")
                    post = int.from_bytes(banks[i][54:62], "little")
                    if (pre ^ post) & hit == hit:
                        targets[i][pair] += 1
                        break
    return targets


def override(bank, left, right):
    need(len(bank) == 108 and 0 <= left < 32 <= right < 64, "lane or length")
    pre = bank[:27]
    changed = bytearray(bank[54:81])
    for j in (left, right):
        idx, b = divmod(j, 8)
        mask = 1 << b
        need((pre[idx] ^ changed[idx]) & mask, "hidden override")
        changed[idx] = (pre[idx] & mask) | (changed[idx] & ~mask)
    return bytes(changed + changed[::-1]) + bank[54:]


def reconstruct(plan, rows):
    commands, banks, options = plan
    targets = joint(banks, options, rows)
    program = bytearray()
    faults = bytearray()
    views = 0
    for i, cmd in enumerate(commands):
        selected = targets.get(i, {})
        program.extend(f"{i} {cmd} {len(selected)}\n".encode())
        for (x, y), weight in sorted(selected.items()):
            program.extend(f"{x} {y} {weight}\n".encode())
            faults.extend(override(banks[i], x, y))
            views += weight
    return program, bytes(faults), views


def pin_data(key, spec):
    raw = zlib.decompress(
        (ROOT / "simultaneous" / (key.replace("/", "-") + ".z")).read_bytes()
    )
    need(len(raw) == spec["bytes"] and sha(raw) == spec["sha256"], "pin identity")
    width = spec["width"]
    hex_digits = (width + 3) // 4
    values = reader.transpose(raw, width, CASES)
    return "".join(f"{k:0{hex_digits}x}\n" for k in values).encode("ascii")


def source(doc):
    need(
        doc["schema"] == "sv-joint-icarus-1"
        and doc["run"] == 52049898197
        and doc["job"] == 160938212298
        and doc["commit"] == "aa4a0b0ed61fc23b540cd7fadd0c978ee5731557",
        "run identity",
    )
    need(
        doc["physical"] is doc["approved"] is False and doc["decision"] == "HOLD",
        "fabrication claim",
    )
    records = {}
    for row in doc["records"]:
        name = row["group"] + "/" + row["mode"]
        need(
            name not in records
            and row["method"] == "icarus-functional"
            and row["commands"] == CASES
            and row["physical"] is row["approved"] is False
            and row["decision"] == "HOLD"
            and row["row"] is None,
            "scope or duplicate",
        )
        need(
            row["sources"]["stopped.sv"]
            == sha((HOME / "simultaneous.sv").read_bytes()),
            "test bench",
        )
        records[name] = row
    need(len(records) == 8, "partial census")
    return records


def inspect(key, entry, plan, links, layout, spec, folder=None):
    normal = b"".join(plan[1])
    program, faults, views = reconstruct(plan, links)
    pins = pin_data(key, spec)
    total = sum(item["distinct_within_menu"] for item in layout["injections"].values())
    need(
        sha(program) == entry["stimuli"] == entry["sources"]["program.txt"],
        "command bytes",
    )
    need(entry["net"] == entry["sources"]["chip.v"] == layout["net"], "gate identity")
    need(
        len(normal) == entry["normal_bytes"] == 108 * CASES
        and len(faults)
        == entry["fault_bytes"]
        == 108 * entry["unique_overrides"]
        == 108 * total
        and entry["views"] == views
        and entry["probe_bits"] == CASES * spec["width"],
        "population or byte count",
    )
    streams = {"normal.bin": normal, "faults.bin": faults, "pins.hex": pins}
    need(
        {k: sha(v) for k, v in streams.items()} == entry["returned"],
        "response mismatch " + key,
    )
    if folder is not None:
        observed = json.loads((folder / key / "record.json").read_bytes())
        # Compiler banners and source paths may differ. Compare the responses directly.
        for field in (
            "approved",
            "decision",
            "physical",
            "row",
            "returned",
            "group",
            "mode",
            "net",
            "commands",
            "views",
            "unique_overrides",
            "stimuli",
        ):
            need(observed[field] == entry[field], "different local " + field)
        for fn, v in streams.items():
            actual = zlib.decompress((folder / key / (fn + ".z")).read_bytes())
            need(actual == v, "different local " + fn)
    return views, total, len(normal) + len(faults), CASES * spec["width"]


def run(only=None, folder=None):
    receipts = source(json.loads(EVENTS.read_bytes()))
    links, layouts, schedule = reader.load()
    specs = json.loads((ROOT / "simultaneous/pins.json").read_bytes())
    need(
        set(layouts) == set(specs) == set(receipts) and (not only or only in receipts),
        "layout list",
    )
    plan = procedures(schedule)
    totals = []
    for key, item in receipts.items():
        if only and key != only:
            continue
        stats = inspect(
            key,
            item,
            plan,
            links[item["group"], item["mode"]],
            layouts[key],
            specs[key],
            folder,
        )
        print("verified", key, *stats, flush=True)
        totals.append(stats)
    if only is None:
        sums = tuple(map(sum, zip(*totals, strict=True)))
        need(sums == (33505, 12984, 13194144, 173438784), "incorrect totals")
    print("Gate model replay only. Hardware is on HOLD.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--layout", help="check one recorded key, e.g. six/carrytile")
    p.add_argument(
        "--compare", type=Path, help="also check a local run with raw compressed bytes"
    )
    a = p.parse_args()
    run(a.layout, a.compare)
