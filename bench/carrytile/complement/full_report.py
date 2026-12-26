"""Check all observed frames, project the original test and join both timing cohorts."""

import argparse
import csv
import io
import json
import zlib
from collections import Counter

from bench.carrytile.targets.observe import force_one
from firmware.tile_capture import banks
from manufacturing.records import digest, formatted, require

from . import archive, design, routes, sweep
from . import complete as C
from . import full_archive as full
from . import vectors as V


def inspect(normal, faults, prior, masks, table):
    """Reconstruct every change from the received operands, before looking at nominations."""
    require(
        (len(normal), len(faults), len(prior), len(masks))
        == (V.CLEAN, C.SIZE, V.FORCED, V.ORDERS),
        "incomplete experiment",
    )
    subset = bytearray()
    seen = {}
    counts = Counter()
    at = 0
    for n, line in enumerate(masks):
        arm, i = divmod(n, 792)
        pre, post = banks(normal[n * 108 : (n + 1) * 108])
        steps = V.program(table, i, bool(arm))
        require((pre, post) == V.oracle(i, steps)[:2], "unexpected ordinary state")
        a = int.from_bytes(pre[16:20], "little")
        q = int.from_bytes(pre[:4], "little")
        bypass = bool(pre[21] & 128)
        held = bool(pre[21] & 64)
        total = a + q
        mask = (1 << 32) - 1
        active = 0 if held else mask if bypass else ((total + 1) ^ total) & mask
        old = V.targets(table, i)
        require(active == int(line, 16) and not (old & ~active), "wrong active bits")
        label = "copy" if bypass else "sum"
        counts["held" if held else label + "_trials"] += 1
        for lane in range(2):
            for bit in range(32):
                if not (active & (1 << bit)):
                    continue
                key = (i, lane, bit)
                block = faults[at : at + 108]
                at += 108
                observed = force_one(block, pre, post, lane * 32 + bit)
                hits = seen.setdefault(key, [])
                require(len(hits) == arm, "duplicate arm")
                hits.append(observed)
                counts[label + "_injected"] += 1
                counts["visible"] += int(observed)
                counts[label + ("_second" if arm else "_first")] += int(observed)
                if old & (1 << bit):
                    subset += block
    require(at == len(faults) and subset == prior, "original subset mismatch")
    require(
        len(seen) * 2 == C.TESTS
        and all(len(x) == 2 and sum(x) == 1 for x in seen.values()),
        "missing paired visibility",
    )
    counts.update(
        pairs=len(seen),
        injections=at // 108,
        original_bytes=len(subset),
        ordinary_bytes=len(normal),
        injected_bytes=at,
    )
    return seen, counts


def nominations():
    raw = zlib.decompress((archive.DIR / "maxima.csv.z").read_bytes())
    previous = json.loads((archive.DIR / "results.json").read_bytes())
    require(digest(raw) == previous["maxima_sha256"], "different nomination table")
    rows = list(csv.DictReader(io.StringIO(raw.decode("ascii"))))
    require(len(rows) == 9504, "missing nominations")
    return rows, previous


def join(group, mode, rows, seen, table, prior):
    """Keep repeated layout/corner/lane nominations separate from distinct input-bit pairs."""
    distinct = set()
    missed = set()
    views = set()
    counts = Counter()
    for row in rows:
        if (row["group"], row["mode"]) != (group, mode):
            continue
        f, k, c, lane = (
            int(row[x]) for x in ("family", "low_ones", "initial_carry", "lane")
        )
        require(
            0 <= f < 3
            and 0 <= k <= 32
            and c in (0, 1)
            and lane in (0, 1)
            and row["corner"] in routes.CORNERS,
            "invalid view",
        )
        view = (f, k, c, lane, row["corner"])
        require(view not in views, "repeated view")
        views.add(view)
        i = 8 * (33 * f + k) + 4 * c + 1
        bits = [int(j) for j in row["bits"].split()]
        missing = [int(j) for j in row["not_in_frozen_mask"].split()]
        require(
            bool(row["strict_max_fs"]) == bool(bits)
            and bits == sorted(set(bits))
            and missing == [j for j in bits if not (V.targets(table, i) >> j & 1)],
            "invalid prior selection",
        )
        counts["no_strict_candidate"] += int(not bits)
        for j in bits:
            sel = j in missing
            counts["nominations"] += 1
            counts["formerly_missing"] += int(sel)
            distinct.add((i, j))
            if sel:
                missed.add((i, j))
            for branch, offset in (("sum", 0), ("copy", 2)):
                key = (i + offset, lane, j)
                require(key in seen and sum(seen[key]) == 1, "unobserved nominated bit")
                first, second = seen[key]
                counts[branch + "_covered"] += 1
                if sel:
                    counts[branch + "_added_first"] += int(first)
                    counts[branch + "_added_second"] += int(second)
    require(
        len(views) == prior["lane_views"] == 1188
        and counts["nominations"] == prior["nominations"]
        and counts["formerly_missing"] == prior["not_in_mask"]
        and counts["no_strict_candidate"] == prior["no_strict_candidate"],
        "prior census mismatch",
    )
    counts["views"] = len(views)
    return counts, distinct, missed


def calculate(raw=False, fetch=False):
    require(digest(C.LOCK.read_bytes()) == sweep.EXPECTED, "changed follow-up")
    predicted = C.check()
    program = {
        "stopped.sv": C.bench(),
        **{key: predicted[key] for key in ("masks.hex", "steps.hex")},
    }
    masks = predicted["masks.hex"].splitlines()
    table = design.load()
    rows, previous = nominations()
    results = {
        "schema": "sv-every-bit-results-v1",
        "study": "routed_functional_simulation",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "registration": sweep.PUBLISHED,
        "freeze": sweep.EXPECTED,
        "source": full.SOURCE,
        "archives": full.PINS,
        "parent_results": C.RESULTS,
        "maxima_sha256": previous["maxima_sha256"],
        "groups": {},
    }
    overall = Counter()
    for group, modes in routes.GROUPS.items():
        dataset = full.read(group, raw=raw, fetch=fetch)
        old = archive.read(group)
        layouts = {}
        counts = Counter()
        all_keys = set()
        additions = set()
        for mode in modes:
            doc, normal, faults = full.check(group, mode, dataset, old, program)
            seen, tally = inspect(
                normal, faults, old[mode + "-faults.bin"], masks, table
            )
            prior = previous["groups"][group]["layouts"][mode]
            require(
                normal == predicted["banks.bin"]
                and faults == predicted["faults.bin"]
                and doc["observer"]["changed"] == tally["visible"]
                and doc["net"] == prior["bare_net"],
                "unexpected gate response",
            )
            hits, keys, extra = join(group, mode, rows, seen, table, prior["coverage"])
            all_keys.update(keys)
            additions.update(extra)
            counts.update(tally)
            counts.update(hits)
            layouts[mode] = {
                "bare_net": doc["net"],
                "ordinary_sha256": doc["normal"],
                "forced_sha256": doc["faults"],
                "matches_freeze": True,
                "readout": dict(tally),
                "coverage": dict(hits),
                "distinct": len(keys),
                "additional_distinct": len(extra),
            }
            print(
                group,
                mode,
                tally["injections"],
                "injections",
                tally["visible"],
                "visible",
                hits["formerly_missing"],
                "omissions covered",
                flush=True,
            )
        results["groups"][group] = {
            "layouts": layouts,
            "totals": dict(counts),
            "distinct": len(all_keys),
            "additional_distinct": len(additions),
        }
        overall.update(counts)
    results["totals"] = dict(overall)
    return results


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fetch", action="store_true", help="retrieve both follow-up Git archives"
    )
    cli.add_argument(
        "--raw", action="store_true", help="verify the original Git objects"
    )
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    doc = calculate(args.raw, args.fetch)
    out = full.DIR / "results.json"
    if args.record and not out.exists():
        with out.open("xb") as f:
            f.write(formatted(doc))
    require(out.read_bytes() == formatted(doc), "changed full-bit result")
    print(doc["totals"])


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(
            "::error title=Full capture replay::",
            type(exc).__name__,
            str(exc)[:410].replace("\n", " ").replace("%", "%25"),
            flush=True,
        )
        raise
