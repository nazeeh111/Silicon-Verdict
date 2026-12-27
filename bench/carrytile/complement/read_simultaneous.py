"""Read archived pin columns without importing the gate evaluator or constructor.

Transpose the columns to individual transactions, score the physical pins
against scalar path masks, and reconstruct the first eligible trial using
the actual preloads and integer addition. Never opens an instrument.
"""

import argparse
import hashlib
import json
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from . import archive, routes
from .verify_simultaneous import COMPARISONS, pairs, require

ROOT = Path(__file__).resolve().parent / "records"
ORDER = ("original", "six", "eight", "universal")
MAX = 2**32 - 1


def checksum(blob):
    return hashlib.sha256(blob).hexdigest()


def transpose(raw, width, count):
    """Unpack eight trials at a time. Extract every eighth bit by repeated doubling."""
    require(
        width > 0 and count % 8 == 0 and len(raw) == width * (count // 8),
        "invalid bit matrix",
    )
    masks = []
    step = 1
    while step < width:
        span = 16 * step
        reps = (width + 2 * step - 1) // (2 * step)
        repeats = ((1 << (reps * span)) - 1) // ((1 << span) - 1)
        masks.append((7 * step, repeats * ((1 << (2 * step)) - 1)))
        step *= 2
    stride = count // 8
    trial = []
    one = int.from_bytes(b"\1" * width, "little")
    for i in range(stride):
        chunk = int.from_bytes(raw[i::stride], "little")
        for j in range(8):
            word = (chunk >> j) & one
            for shift, mask in masks:
                word = (word | (word >> shift)) & mask
            trial.append(word)
    return trial


def cases(rows):
    for arm in (0, 1):
        for row, qs in enumerate(rows):
            family, k = divmod(row, 33)
            low = 2**k - 1
            high = (0, 0xAAAAAAAA, MAX)[family] & ~(2 ** (k + 1) - 1)
            for q in qs:
                stored = MAX - q if arm else q
                yield row, stored, (low | high) ^ stored


def inputs(rows):
    options = defaultdict(list)
    for pos, (row, stored, operand) in enumerate(cases(rows)):
        options[row].append((8 * pos, stored, operand))
    return options


def injections(links, options):
    distinct = set()
    totals = Counter()
    for row, c, x, y in links:
        if x is None or y is None:
            totals["absent"] += 2
            continue
        for branch in (0, 1):
            for offset, q, a in options[row]:
                target = (1 - c) * MAX if branch else (a + q + 1 - c) & MAX
                if (target ^ q) >> x & 1 and (target ^ q) >> y & 1:
                    totals["selected"] += 1
                    distinct.add((offset + 4 * c + 2 * branch + 1, x, y))
                    break
            else:
                totals["miss"] += 1
    totals["distinct_within_menu"] = len(distinct)
    totals["forced_and_released_read_bytes"] = 108 * totals["selected"]
    return dict(totals)


def bits(pre, post, rule):
    route, before, others = rule
    return (pre & route) == before and (post & route) == (route ^ before), not (
        (pre ^ post) & others
    )


def mask_table(base):
    table = {}
    for c, sign in enumerate(("rise", "fall")):
        for corner in routes.CORNERS:
            name = corner + "-" + sign
            rows = base["table"][name]
            tests = []
            for j, (end, _, weight, _) in enumerate(rows):
                a, b = [
                    tuple(int(x, 16) for x in base["paths"][name + "-" + kind][j])
                    for kind in ("arithmetic", "bypass")
                ]
                tests.append((j % 32, end, weight == 2 ** (63 - j % 32), a, b))
            table[c, corner] = tests
    return table


def check_trials(base, probes, rows, reference):
    """Evaluate each trial with ordinary masks, never compressed columns."""
    original = [int(x, 16) for x in base["pins"]]
    if reference is not None:
        require(probes == [int(x, 16) for x in reference], "historical simulator pins")
    matrix = mask_table(base)
    changes = Counter()
    strict = hits = checks = 0
    flips = 0
    hold_diff = 0
    for slot, (row, q, a) in enumerate(cases(rows)):
        start = 8 * slot
        signals = probes[start : start + 8]
        require(len(signals) == 8, "missing pin sample")
        prior = original[8 * row : 8 * row + 8]
        flips += sum((p ^ r).bit_count() for p, r in zip(signals, prior, strict=True))
        hold_diff += sum(
            (signals[i] ^ signals[i ^ 5]).bit_count() for i in range(0, 8, 2)
        )
        for c in (0, 1):
            pre, post, before, after = signals[4 * c : 4 * c + 4]
            p0, p1, p2, p3 = prior[4 * c : 4 * c + 4]
            initial = a + q + c
            final = a + q + 1 - c
            for corner in routes.CORNERS:
                for bit, edge, supported, addition, copy in matrix[c, corner]:
                    checks += 1
                    eligible = (
                        supported
                        and ((initial ^ final) >> bit & 1)
                        and ((initial >> bit) & 1) == edge
                    )
                    act, ax = bits(pre, post, addition)
                    ctrl, bx = bits(before, after, copy)
                    old, ux = bits(p0, p1, addition)
                    ref, vx = bits(p2, p3, copy)
                    if eligible:
                        strict += 1
                        hits += act and ctrl and ax and bx
                    if (act, ctrl, ax, bx) != (old, ref, ux, vx):
                        side = (ax, bx) != (ux, vx)
                        changes["sum_direction_changes"] += act != old
                        changes["copy_direction_changes"] += ctrl != ref
                        changes["paired_changes"] += (act and ctrl) != (old and ref)
                        changes["side_changes"] += side
                        changes["outside_strict_side_changes"] += side and not eligible
                        changes["stable_changes"] += (act and ctrl and ax and bx) != (
                            old and ref and ux and vx
                        )
    require(
        len(probes) == 16 * sum(map(len, rows)) and checks == 48 * len(probes),
        "truncated schedule",
    )
    return dict(
        checks=checks,
        strict=strict,
        strict_hits=hits,
        changed_values=flips,
        pin_values=len(probes) * len(base["names"]),
        **changes,
    ), hold_diff


def read_layout(group, mode, base, previous, record, raw, schedule, links):
    require(
        group == previous["group"]
        and mode == previous["mode"]
        and previous["physical"] is False,
        "reference model",
    )
    require(
        checksum(json_bytes(base)) == record["basis"] == previous["basis"]
        and base["net"] == record["net"] == previous["net"],
        "routing identity",
    )
    width = len(base["names"])
    total = sum(schedule["coverage"][k]["transactions_per_layout"] for k in ORDER)
    vectors = transpose(raw, width, total)
    results = {}
    start = 0
    for name in ORDER:
        rows = schedule["representatives"][name]
        count = schedule["coverage"][name]["transactions_per_layout"]
        data = vectors[start : start + count]
        prior = previous["pins"] if name == "original" else None
        seen, held = check_trials(base, data, rows, prior)
        collected = record["pins"][name]
        require(
            set(collected)
            == {
                "checks",
                "strict",
                "strict_hits",
                "changed_values",
                "pin_values",
                "sum_direction_changes",
                "copy_direction_changes",
                "paired_changes",
                "side_changes",
                "outside_strict_side_changes",
                "stable_changes",
            }
            and Counter(seen) == Counter(collected),
            f"{group} {mode} {name} path differences",
        )
        require(
            injections(links, inputs(rows)) == record["injections"][name],
            "nonmatching first contrast",
        )
        results[name] = [
            count,
            seen["checks"],
            seen["strict"],
            seen["strict_hits"],
            held,
        ]
        start += count
    require(start == len(vectors), "unassigned trials")
    return results


def json_bytes(doc):
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()


def load():
    path = (ROOT / "maxima.csv.z").read_bytes()
    out = zlib.decompress(path)
    require(checksum(out) == COMPARISONS, "endpoint source")
    links = defaultdict(list)
    for (group, mode, _, i, c), (x, y) in pairs(out).items():
        links[group, mode].append((i, c, x, y))
    doc = json.loads((ROOT / "simultaneous_logic.json").read_bytes())
    raw = (ROOT / "simultaneous.json").read_bytes()
    require(
        checksum(raw)
        == doc["operands_sha256"]
        == "7d2eb549e11da6216a0a50a33f3158a8286deaaae57c9c7f0ff0e182ef765219",
        "operand digest",
    )
    require(
        doc["physical"] is doc["approved"] is False
        and doc["decision"] == "HOLD"
        and doc["method"] == "liberty-two-state",
        "claims",
    )
    return links, doc["layouts"], json.loads(raw)


def check_file(folder, group, mode, meta, items, layout, doc, links):
    base = (
        routes.earlier(mode)
        if group == "six"
        else json.loads(items[mode + "-basis.json"])
    )
    previous = json.loads(items[mode + "-result.json"])
    require(len(base["names"]) == meta["width"], "probe order")
    if folder is None:
        blob = (ROOT / "simultaneous" / (group + "-" + mode + ".z")).read_bytes()
    else:
        part = folder / group / mode
        require(
            json.loads((part / "names.json").read_bytes()) == base["names"],
            "wrong pin order",
        )
        blob = (part / "probes.bin.z").read_bytes()
    raw = zlib.decompress(blob)
    require(
        checksum(raw) == meta["sha256"] and len(raw) == meta["bytes"], "response digest"
    )
    return read_layout(group, mode, base, previous, layout, raw, doc, links)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--export", type=Path, help="read a freshly exported pin directory"
    )
    parser.add_argument("--layout", help="check just one layout, e.g. six/carrytile")
    args = parser.parse_args()
    links, records, schedule = load()
    all_layouts = {g + "/" + m for g, m in links}
    hashes = json.loads((ROOT / "simultaneous/pins.json").read_bytes())
    require(
        all_layouts == set(hashes) == set(records) and len(records) == 8, "partial list"
    )
    require(args.layout is None or args.layout in all_layouts, "unknown layout")
    for group, modes in routes.GROUPS.items():
        chosen = [m for m in modes if args.layout in (None, group + "/" + m)]
        if not chosen:
            continue
        items = archive.read(group)
        for mode in chosen:
            key = group + "/" + mode
            counts = check_file(
                args.export,
                group,
                mode,
                hashes[key],
                items,
                records[key],
                schedule,
                links[group, mode],
            )
            print(key, json.dumps(counts, sort_keys=True), flush=True)
            require(all(v[4] == 0 for v in counts.values()), "held pin discrepancy")
    print("Settled gate observations only. Hardware remains on HOLD.")


if __name__ == "__main__":
    run()
