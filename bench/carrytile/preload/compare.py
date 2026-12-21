"""Recount byte visibility and logic-level changes on the original selected paths.

Compare each new stopped scan and four-edge port capture against fresh arithmetic,
the original measured-in-simulation pin vectors and the strict path support sets.
"""

import argparse
from collections import Counter
from pathlib import Path
from struct import pack

from asic.carrytile import audit, direct, pin_archive, probe
from bench.carrytile import read, simulate
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import design, drive, verify


def expected(i, preload):
    """Integer reconstruction from trial order, without using a simulated response."""
    spec = preload["rows"][i // 8]["policies"]["coupled"]
    a, q = spec["a"], spec["q"]
    c = (i // 4) % 2
    copy = (i // 2) % 2
    final = c ^ (i % 2)
    setting = 15 + copy * 128 + (1 - i % 2) * 64
    word = (final * (2**32 - 1)) if copy else (a + q + final) % 2**32
    arm = pack("<II8xIBB5B", q, q, a, 164 + c, setting, 0, 0, 0, 0, 209)
    state = pack(
        "<II8xIBBHBBB",
        word,
        word,
        a,
        164 + 2 * c + final,
        setting,
        65535 * final,
        173,
        0,
        212,
    )
    firing = pack(
        "<IIIBBHBBB",
        word,
        word,
        a,
        164 + 2 * c + final,
        setting,
        65535 * final,
        173,
        2,
        212,
    )
    return arm, state, firing


def observe(old, data, payload, solution):
    count = Counter()
    require(
        len(data) == 792 * 108 and len(payload["banks"]) == len(payload["pins"]) == 792,
        "missing returned banks",
    )
    width = len(old["names"])
    touched = 0
    for i in range(792):
        arm, end, four = expected(i, solution)
        row = data[i * 108 : i * 108 + 108]
        require(row == arm + arm[::-1] + end + end[::-1], "stopped scan " + str(i))
        require(payload["banks"][i] == four.hex(), "four-edge scan " + str(i))
        require(end[:8] == bytes.fromhex(old["banks"][i])[:8], "different result word")
        byte_d = [(x ^ y).bit_count() for x, y in zip(arm[:4], end[:4], strict=True)]
        count.update(
            settings=1,
            hidden_word=int(not any(byte_d)),
            unchanged_byte_checks=byte_d.count(0),
            any_hidden_byte=int(0 in byte_d),
            original_word_match=int(end[:4] == read.truth(i, "omitted")[:4]),
            stopped_bytes=len(row),
            running_bytes=len(four),
        )
        resp = payload["pins"][i]
        require(
            len(resp) == (width + 3) // 4
            and set(resp) <= set("0123456789abcdef")
            and int(resp, 16).bit_length() <= width,
            "missing or unknown pin",
        )
        delta = int(resp, 16) ^ int(old["pins"][i], 16)
        touched |= delta
        count.update(
            pins_compared=width,
            pin_values_changed=delta.bit_count(),
            settings_with_different_pins=int(bool(delta)),
        )
    count["distinct_pins_changed"] = touched.bit_count()
    for base in range(0, 792, 8):
        for i in (0, 2, 4, 6):
            require(
                payload["pins"][base + i] == payload["pins"][base + ((i ^ 4) + 1)],
                "held control differs",
            )
            count.update(held_pairs=1, held_pins=width)
    statistics = solution["summary"]["policies"]["coupled"]
    require(
        count["hidden_word"] == statistics["settings_with_unchanged_word"]
        and count["unchanged_byte_checks"] == statistics["unchanged_byte_count"]
        and count["any_hidden_byte"] == statistics["settings_with_an_unchanged_byte"],
        "visibility mismatch",
    )
    return count


def shape(before, after, masks):
    through, initial, side = masks
    # Expression by required final values, independent of the earlier edge-XOR test.
    good = (before & through) == initial and (after & through) == (initial ^ through)
    stable = (before & side) == (after & side)
    return good, stable


def paths(mode, old, updated, archives):
    counts = Counter()
    issues = []
    examples = []
    for corner in CORNERS:
        info = archives[f"{mode}-{corner}-support.json"]
        require(
            info["mode"] == mode
            and info["net"] == old["net"]
            and info["trace"] == old["traces"][corner],
            "different paths",
        )
        for c, sign in enumerate(("rise", "fall")):
            classes = info["signs"][sign]
            masks = [
                [
                    tuple(int(z, 16) for z in entry)
                    for entry in old["paths"][f"{corner}-{sign}-{branch}"]
                ]
                for branch in ("arithmetic", "bypass")
            ]
            paths = classes["timing"]["rows"]
            support = classes["support"]["rows"]
            require(
                len(paths) == len(support) == len(masks[0]) == len(masks[1]) == 64,
                "path count",
            )
            for case in range(99):
                family, k = divmod(case, 33)
                offset = case * 8 + 4 * c
                # Four captures in order. Inhibited add, active add, inhibited bypass and active bypass.
                before, after = (
                    [int(x, 16) for x in record["pins"][offset : offset + 4]]
                    for record in (old, updated)
                )
                winners = {}
                for j, path in enumerate(paths):
                    bit = j % 32
                    require(bit == path["bit"], "path order")
                    predicted = bit <= k and path["end"] == (c ^ int(bit < k))
                    weight = int(support[j]["paired"][1])
                    require(
                        weight in (0, 1 << (63 - bit)) and support[j]["equal"] is True,
                        "unexpected support set",
                    )
                    selected = predicted and bool(weight)
                    pair = [
                        (shape(s[0], s[1], masks[0][j]), shape(s[2], s[3], masks[1][j]))
                        for s in (before, after)
                    ]
                    (a0, b0), (a1, b1) = pair
                    good0 = a0[0] and b0[0]
                    good1 = a1[0] and b1[0]
                    stable0 = good0 and a0[1] and b0[1]
                    stable1 = good1 and a1[1] and b1[1]
                    counts.update(
                        paired_checks=1,
                        predicted=int(predicted),
                        strict_selected=int(selected),
                        original_matches=int(good0),
                        new_matches=int(good1),
                        original_strict_hits=int(selected and stable0),
                        new_strict_hits=int(selected and stable1),
                        direction_differences=int(good0 != good1),
                        steady_differences=int(stable0 != stable1),
                        side_stability_differences=int(
                            (a0[1], b0[1]) != (a1[1], b1[1])
                        ),
                        off_support_steady=int(stable1 and not selected),
                    )
                    if (
                        a1[0] != predicted
                        or not all(b1)
                        or (selected and not stable1)
                        or good0 != good1
                    ):
                        issues.append(
                            [corner, sign, family, k, j, predicted, selected, pair]
                        )
                    if selected and stable1:
                        key = path["method"]
                        winners[key] = max(winners.get(key, 0), path["arithmetic_fs"])
                if (
                    corner == "tt"
                    and c == 1
                    and family == 0
                    and k >= 31
                    and mode in ("carrytile", "carryfliptile")
                ):
                    examples.append([k, winners.get("default"), winners.get("neural")])
    return counts, issues, examples


def process(mode, old, support, data, doc, solution, patterns):
    steps, _, cmd, _ = patterns
    original = (read.HERE / "stopped.sv").read_bytes()
    require(digest(original) == simulate.BENCH, "observer drift")
    bench = original.replace(b"61776", b"12672").replace(b"427680", b"85536")
    require(
        doc["physical"] is doc["approved"] is False
        and doc["decision"] == "HOLD"
        and doc["schema"] == "sv-exchanged-inputs-1"
        and doc["mode"] == mode
        and doc["plan"] == design.PLAN
        and doc["registration"] == design.REVISION
        and doc["solution"] == drive.PIN
        and doc["prior"] == digest(formatted(old))
        and doc["net"] == old["net"]
        and doc["steps"] == digest(steps) == doc["observer"]["sha256"]["steps.hex"]
        and doc["observer"]["sha256"]["chip.v"] == doc["net"]
        and doc["observer"]["sha256"]["stopped.sv"] == digest(bench)
        and doc["commands"] == digest(cmd)
        and doc["scan"] == digest(data)
        and doc["probe"] == old["bench"] == digest(probe.bench(old["names"])),
        "measurement inputs",
    )
    counts = observe(old, data, doc, solution)
    totals, issues, examples = paths(mode, old, doc, support)
    counts.update(totals)
    return {"counts": dict(counts), "discrepancies": issues, "tt_examples": examples}


def compare(records):
    solution = design.load()
    calculated = verify.audit(solution)
    patterns = drive.patterns()
    reports = {}
    combined = Counter()
    for pair, modes in audit.PAIRS.items():
        old = direct.load(pair)
        support = pin_archive.read(pair)
        for mode in modes:
            block = process(
                mode, old[mode], support, *records(mode), solution, patterns
            )
            reports[mode] = block
            combined.update(block["counts"])
            print(
                mode,
                block["counts"]["pin_values_changed"],
                "changed pin values,",
                len(block["discrepancies"]),
                "exceptions",
                flush=True,
            )
    contrasts = {}
    for k in (31, 32):
        contrasts[str(k)] = []
        for mode in audit.PAIRS["carrytile"]:
            _, left, right = next(
                line for line in reports[mode]["tt_examples"] if line[0] == k
            )
            contrasts[str(k)].append(
                None if left is None or right is None else left - right
            )
    return {
        "schema": "sv-preload-replay-1",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "solution": drive.PIN,
        "certificate": calculated,
        "layouts": reports,
        "combined": dict(combined),
        "direct_minus_neural_fs": contrasts,
    }


if __name__ == "__main__":
    import json

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    directory = cli.parse_args().folder

    def source(mode):
        return (directory / (mode + ".bin")).read_bytes(), json.loads(
            (directory / (mode + ".json")).read_bytes()
        )

    answer = compare(source)
    print(answer["combined"], answer["direct_minus_neural_fs"])
    require(
        not any(r["discrepancies"] for r in answer["layouts"].values()),
        "unexpected routed difference",
    )
