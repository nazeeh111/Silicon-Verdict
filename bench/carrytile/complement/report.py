"""Read every returned byte and every selected internal pin. No timing simulation."""

import argparse
import csv
import io
import zlib
from collections import Counter

from bench.carrytile.targets.observe import force_one
from firmware.tile_capture import banks
from manufacturing.records import digest, formatted, require

from . import archive, design, drive, routes
from . import vectors as V


def readbacks(normal, forced, commands, table):
    """Use physical lane order in the file. An injection occupies four 27-byte reads."""
    require(
        len(normal) == V.CLEAN
        and len(forced) == V.FORCED
        and len(commands) == V.ORDERS,
        "bank population",
    )
    visibility = {}
    at = 0
    counts = Counter()
    for number in range(V.ORDERS):
        second, i = divmod(number, 792)
        pre, post = banks(normal[108 * number : 108 * (number + 1)])
        expect = V.oracle(i, V.program(table, i, bool(second)))
        require(
            (pre, post, commands[number]) == (expect[0], expect[1], expect[2].hex()),
            "ordinary reply or four-edge control",
        )
        mask = V.targets(table, i)
        active = i % 2
        if not active:
            require(not mask, "held injection")
            continue
        branch = "copy" if i % 4 == 3 else "sum"
        arm = "second" if second else "first"
        for lane in range(2):
            fields = {}
            for j in range(32):
                if (mask >> j) & 1:
                    fragment = forced[at : at + 108]
                    at += 108
                    observed = force_one(fragment, pre, post, 32 * lane + j)
                    key = (i, lane, j)
                    fields[j] = observed
                    visibility.setdefault(key, []).append(observed)
                    counts["injections"] += 1
                    counts["visible"] += int(observed)
                    counts[branch + "_" + arm] += int(observed)
            counts["fully_visible_trials"] += int(bool(fields) and all(fields.values()))
    require(
        at == len(forced)
        and len(visibility) == V.TESTS // 2
        and all(len(xs) == 2 for xs in visibility.values()),
        "incomplete injections",
    )
    for hits in visibility.values():
        counts["pair_" + str(sum(hits))] += 1
    counts.update(clean_bytes=len(normal), fault_bytes=at, transactions=V.ORDERS)
    return visibility, counts


def levels(xs, width):
    require(
        len(xs) == 792
        and all(
            len(s) == (width + 3) // 4 and all(c in "0123456789abcdef" for c in s)
            for s in xs
        ),
        "pin encoding",
    )
    words = [int(x, 16) for x in xs]
    require(all(n.bit_length() <= width for n in words), "extra port")
    return words


def pins_between(a, b, mask):
    link, initial, others = mask
    return (
        (a & link) == initial and (b & link) == (initial ^ link),
        not (a ^ b) & others,
    )


def observations(group, mode, base, doc, table, visible):
    """Compare both stimuli to the baseline on exactly the same physical block."""
    width = len(base["names"])
    vectors = [
        levels(raw, width)
        for raw in (base["pins"], doc["pins"][:792], doc["pins"][792:])
    ]
    results = []
    events = []
    maxima = []
    selected = Counter()
    for arm, data in enumerate(vectors):
        controls = Counter()
        controls["pin_reads"] = width * 792
        controls["changed_values"] = sum(
            (a ^ b).bit_count() for a, b in zip(vectors[0], data, strict=True)
        )
        for i in range(0, 792, 2):
            # The inhibited state must match the opposite launch's endpoint.
            different = (data[i] ^ data[i ^ 5]).bit_count()
            controls["held_checks"] += 1
            controls["held_differences"] += different
            if different:
                events.append(["hold", arm, i, different])
        results.append(controls)
    for carry, sign in enumerate(routes.SIGNS):
        for corner in routes.CORNERS:
            name = corner + "-" + sign
            endpoints = base["table"][name]
            masks = [
                [[int(z, 16) for z in m] for m in base["paths"][name + "-" + kind]]
                for kind in ("arithmetic", "bypass")
            ]
            for index in range(99):
                start = index * 8 + 4 * carry
                family, k = divmod(index, 33)
                eligible = [[], []]
                for j, (direction, period, weight, equal) in enumerate(endpoints):
                    lane, bit = divmod(j, 32)
                    expected = bit <= k and direction == (carry ^ int(bit < k))
                    population = 1 << (63 - bit)
                    partial = weight not in (0, population)
                    strict = expected and weight == population
                    if strict:
                        eligible[lane].append((period, bit))
                    for arm, data in enumerate(vectors):
                        a, x = pins_between(data[start], data[start + 1], masks[0][j])
                        b, y = pins_between(
                            data[start + 2], data[start + 3], masks[1][j]
                        )
                        paired = a and b
                        stable = paired and x and y
                        if arm == 0:
                            prior = (a, b, x, y)
                        u = results[arm]
                        u["comparisons"] += 1
                        u["direction_hits"] += int(paired)
                        u["strict"] += int(strict)
                        u["strict_hits"] += int(strict and stable)
                        u["arithmetic_changes"] += int(a != prior[0])
                        u["bypass_changes"] += int(b != prior[1])
                        u["paired_changes"] += int(paired != (prior[0] and prior[1]))
                        u["side_changes"] += int((x, y) != prior[2:])
                        u["steady_changes"] += int(stable != all(prior))
                        u["partial_support"] += int(partial)
                        if (
                            partial
                            or a != expected
                            or not b
                            or (strict and not stable)
                            or (a, b, x, y) != prior
                        ):
                            events.append(
                                [
                                    name,
                                    start,
                                    arm,
                                    j,
                                    int(expected),
                                    int(strict),
                                    int(partial),
                                    *[int(z) for z in (a, b, x, y)],
                                ]
                            )
                for lane, candidates in enumerate(eligible):
                    peak = max((t for t, _ in candidates), default=None)
                    bits = sorted(j for t, j in candidates if t == peak)
                    chosen = [j for j in bits if (start + 1, lane, j) in visible]
                    missed = sorted(set(bits) - set(chosen))
                    selected["lane_views"] += 1
                    selected["no_strict_candidate"] += int(not bits)
                    selected["nominations"] += len(bits)
                    selected["covered"] += len(chosen)
                    selected["not_in_mask"] += len(missed)
                    selected["ties"] += int(len(bits) > 1)
                    selected["all_covered"] += int(bool(bits) and not missed)
                    for q in chosen:
                        for key, i in (("sum", start + 1), ("copy", start + 3)):
                            hits = visible[i, lane, q]
                            selected[key + "_first"] += int(hits[0])
                            selected[key + "_second"] += int(hits[1])
                            selected[key + "_any"] += int(any(hits))
                    maxima.append(
                        [
                            group,
                            mode,
                            corner,
                            family,
                            carry,
                            k,
                            lane,
                            peak,
                            " ".join(map(str, bits)),
                            " ".join(map(str, missed)),
                        ]
                    )
    require(
        len(maxima) == 3 * 2 * 99 * 2
        and all(r["comparisons"] == 38016 for r in results),
        "incomplete view census",
    )
    return {
        "pins": dict(
            zip(("original", "first", "second"), map(dict, results), strict=True)
        ),
        "coverage": dict(selected),
        "exceptions": events,
    }, maxima


def calculate(root=archive.DIR):
    require(V.verify() == drive.HASH, "different protocol")
    table = design.load()
    stream = V.streams()
    summary = {
        "schema": "sv-complement-results-v1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "type": "routed_functional_simulation",
        "registration": drive.FROZEN,
        "freeze": drive.HASH,
        "source": archive.SOURCE,
        "archives": archive.PINS,
        "groups": {},
    }
    rows = []
    for group in routes.GROUPS:
        modes = {}
        totals = {
            key: Counter()
            for key in ("readout", "coverage", "original", "first", "second")
        }
        for mode, doc, base, normal, faults in archive.captures(group, root=root):
            visible, counts = readbacks(normal, faults, doc["banks"], table)
            require(
                doc["simulator"]["changed"] == counts["visible"],
                "different change count",
            )
            report, chosen = observations(group, mode, base, doc, table, visible)
            rows.extend(chosen)
            stats = {
                "readout": dict(counts),
                **report,
                "raw_matches_freeze": normal == stream["banks.bin"]
                and faults == stream["faults.bin"],
                "bare_net": doc["net"],
                "ports": len(base["names"]),
            }
            modes[mode] = stats
            for k, total in totals.items():
                total.update(stats[k] if k in stats else report["pins"][k])
            print(
                group,
                mode,
                counts["visible"],
                "changes",
                report["coverage"]["not_in_mask"],
                "uncovered nominations",
                len(report["exceptions"]),
                "pin differences",
                flush=True,
            )
        summary["groups"][group] = {
            "layouts": modes,
            "totals": {k: dict(v) for k, v in totals.items()},
        }
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "group",
            "mode",
            "corner",
            "family",
            "initial_carry",
            "low_ones",
            "lane",
            "strict_max_fs",
            "bits",
            "not_in_frozen_mask",
        ]
    )
    writer.writerows(rows)
    raw = stream.getvalue().encode("ascii")
    require(len(rows) == 9504, "missing peak rows")
    summary["maxima_sha256"] = digest(raw)
    return summary, raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    doc, raw = calculate()
    for name, data in [("results.json", formatted(doc)), ("maxima.csv.z", raw)]:
        path = archive.DIR / name
        if args.record and not path.exists():
            with path.open("xb") as file:
                file.write(zlib.compress(data, 9) if name.endswith(".z") else data)
        got = path.read_bytes()
        require(
            (zlib.decompress(got) if name.endswith(".z") else got) == data,
            "changed result",
        )
    for group, report in doc["groups"].items():
        print(group, report["totals"])
    print(
        "Every raw frame matches the preregistered bytes:",
        all(
            r["raw_matches_freeze"]
            for g in doc["groups"].values()
            for r in g["layouts"].values()
        ),
    )


if __name__ == "__main__":
    main()
