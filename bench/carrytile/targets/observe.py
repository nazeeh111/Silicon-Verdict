"""Reconstruct ordinary transactions and audit the returned bytes of every forced bit."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from struct import pack

from asic.carrytile import audit, delivery, direct, pin_archive, probe
from bench.carrytile import protocol
from bench.carrytile.preload import compare
from manufacturing.records import digest, formatted, require

from . import check, drive, search, stimulus


def choice(table, prior, i, mode):
    group = i // 8
    if mode != "applied":
        source = prior["rows"][group]["policies"][mode]
        return source["a"], source["q"]
    index = i - i % 4 + 1
    if index in (253, 261):
        common = table["examples"]["modular"]
        return common["a"], common["q"][int(index == 261)]
    solution = table["rows"][str(index)]["rules"]["modular"]["protected"]
    return solution["a"], solution["q"]


def truth(i, a, q):
    """Three banks from arithmetic, without decoding any generated operations."""
    start, bypass, change = i // 4 % 2, i // 2 % 2, i % 2
    end = start ^ change
    setting = 15 + 128 * bypass + 64 * (1 - change)
    word = 0xFFFFFFFF * end if bypass else (a + q + end) % 2**32
    pre = pack("<II8xIBB4xB", q, q, a, 164 + start, setting, 209)
    post = pack(
        "<II8xIBBHBBB",
        word,
        word,
        a,
        164 + start * 2 + end,
        setting,
        end * 65535,
        173,
        0,
        212,
    )
    four = pack(
        "<IIIBBHBBB",
        word,
        word,
        a,
        164 + start * 2 + end,
        setting,
        end * 65535,
        173,
        2,
        212,
    )
    return pre, post, four


def both(value):
    return value + value[::-1]


def force_one(raw, pre, post, bit):
    """Both directions, with exactly one modeled retention and after release."""
    require(len(raw) == 108 and 0 <= bit < 64, "retention dimensions")
    offset, b = divmod(bit, 8)
    expected = bytearray(post)
    mask = 1 << b
    expected[offset] = (post[offset] & ~mask) | (pre[offset] & mask)
    require(
        raw[:54] == both(bytes(expected)),
        "retention changed another bit or failed to propagate",
    )
    require(raw[54:] == both(post), "release did not restore nominal state")
    return raw[:27] != raw[54:81]


def targets(mode):
    table = {i: {} for i in search.ORDER}
    for c in search.VIEWS:
        view = protocol.estimates(mode, c, search.ORDER)
        for i in search.ORDER:
            for lane in view["cases"][str(i)]["lanes"]:
                table[i][c, lane["lane"]] = lane["target_bits"]
    return table


def scan(mode, nominal, injected, banks, table, prior):
    require(
        len(nominal) == 256608 and len(injected) == 466560 and len(banks) == 792,
        "raw dimensions",
    )
    selected = targets(mode)
    panel, _ = check.read_paths()
    results = {}
    nominal_idx, fault_idx = 0, 0
    for policy in ("original", "coupled", "applied"):
        counts = Counter()
        examples = []
        for i in range(792):
            a, q = choice(table, prior, i, policy)
            pre, post, four = truth(i, a, q)
            actual = nominal[nominal_idx : nominal_idx + 108]
            nominal_idx += 108
            require(actual == both(pre) + both(post), f"ordinary response {policy} {i}")
            counts.update(clean_bytes=108, unchanged_word=int(pre[:4] == post[:4]))
            if policy == "applied":
                require(
                    banks[i] == four.hex(), "running bank disagrees with arithmetic"
                )
            if i % 4 != 1:
                continue
            lengths = (i // 4 % 2, i // 8 % 33)
            union = sorted(set().union(*panel[lengths]))
            changed = {}
            for lane in (0, 1):
                for bit in union:
                    data = injected[fault_idx : fault_idx + 108]
                    value = force_one(data, pre, post, lane * 32 + bit)
                    fault_idx += 108
                    changed[lane, bit] = value
                    counts.update(injections=1, detected=int(value), reads=108)
            for (c, lane), bits in selected[i].items():
                if not bits:
                    counts.update(unavailable=1)
                    continue
                observed = [int(changed[lane, bit]) for bit in bits]
                counts.update(
                    eligible=1,
                    selected=len(observed),
                    exposed=sum(observed),
                    all_exposed=int(all(observed)),
                )
                if (
                    c == "tt"
                    and mode in ("carrytile", "carryfliptile")
                    and i in (253, 261)
                ):
                    examples.append([i, lane, bits, observed])
        require(counts["injections"] == 1440, "missing retained bits")
        results[policy] = {"counts": dict(counts), "tt": examples}
    require(
        nominal_idx == len(nominal) and fault_idx == len(injected), "unused responses"
    )
    return results


def process(mode, old, support, values, streams, raw_net=False, fetch=False):
    nominal, injected, r = values
    steps, masks, commands, _ = streams
    inputs = r["observer"]["sha256"]
    require(
        r["mode"] == mode
        and r["schema"] == "sv-retention-1"
        and r["decision"] == "HOLD"
        and r["physical"] is r["approved"] is False
        and r["registration"] == search.REVISION
        and r["plan"] == search.PLAN
        and r["inputs"] == check.WORDS
        and r["freeze"] == stimulus.FROZEN
        and r["prior"] == digest(formatted(old))
        and r["net"] == old["net"] == inputs["chip.v"]
        and r["ordinary"] == digest(nominal)
        and r["forced"] == digest(injected)
        and r["commands"] == digest(commands)
        and r["probe"] == old["bench"] == digest(probe.bench(old["names"]))
        and inputs["steps.hex"] == digest(steps)
        and inputs["masks.hex"] == digest(masks)
        and inputs["terminals.vh"] == digest(drive.terminals(r["instances"]))
        and inputs["stopped.sv"] == digest((search.HERE / "faults.sv").read_bytes()),
        "stimulus or observer mismatch",
    )
    if raw_net:
        net = delivery.gates(mode, fetch)
        require(
            digest(net) == r["net"] and drive.registers(net) == r["instances"],
            "wrong identities for registered bits",
        )
    scores = scan(mode, nominal, injected, r["banks"], *stimulus.frozen())
    require(
        r["observer"]["changed"]
        == sum(row["counts"]["detected"] for row in scores.values()),
        "simulator disagrees with readback",
    )
    width = len(old["names"])
    counts = Counter()
    require(len(r["pins"]) == len(old["pins"]) == 792, "port census")
    for i, (x, y) in enumerate(zip(old["pins"], r["pins"], strict=True)):
        require(
            len(y) == (width + 3) // 4
            and re.fullmatch(r"[0-9a-f]+", y)
            and int(y, 16).bit_length() <= width
            and r["banks"][i][:16] == old["banks"][i][:16],
            "invalid probe values",
        )
        counts.update(
            pin_values=width, pin_changes=(int(x, 16) ^ int(y, 16)).bit_count()
        )
    transitions, differences, examples = compare.paths(mode, old, r, support)
    counts.update(transitions)
    return {
        "policies": scores,
        "pins": dict(counts),
        "differences": differences,
        "tt_paths": examples,
    }


def analyze(records, only=None, raw_net=False, fetch=False):
    require(not fetch or raw_net, "fetch requires routed check")
    check.verify()
    streams = stimulus.streams()
    results = {}
    totals = {name: Counter() for name in stimulus.POLICIES}
    pins = Counter()
    for group, modes in audit.PAIRS.items():
        if only and only not in modes:
            continue
        old = direct.load(group)
        support = pin_archive.read(group)
        for mode in modes:
            if only and mode != only:
                continue
            item = process(
                mode, old[mode], support, records(mode), streams, raw_net, fetch
            )
            results[mode] = item
            for name, value in item["policies"].items():
                totals[name].update(value["counts"])
            pins.update(item["pins"])
            print(
                mode,
                len(item["differences"]),
                "exceptions",
                item["tt_paths"],
                flush=True,
            )
    require(results, "no layouts")
    if not only:
        predicted = json.loads(search.REPORT.read_bytes())["rules"]
        for label, row in totals.items():
            before = predicted[label]
            require(
                row["selected"] == before["selected_occurrences"]
                and row["exposed"] == before["exposed_occurrences"]
                and row["all_exposed"] == before["all_lane_bits_exposed"]
                and row["eligible"] == before["eligible_lanes"]
                and row["unavailable"] == before["unavailable_lanes"]
                and row["detected"] == 12 * before["exposed_bits"],
                "frozen retention assessment disagrees with observed readback",
            )
    return {
        "schema": "sv-retention-analysis-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "inputs": check.WORDS,
        "layouts": results,
        "injections": totals,
        "pins": pins,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--mode", choices=protocol.MODES)
    cli.add_argument("--netlists", action="store_true")
    cfg = cli.parse_args()

    def source(mode):
        return (
            (cfg.folder / (mode + ".bin")).read_bytes(),
            (cfg.folder / (mode + "-faults.bin")).read_bytes(),
            json.loads((cfg.folder / (mode + ".json")).read_bytes()),
        )

    reports = analyze(source, only=cfg.mode, raw_net=cfg.netlists)
    print(reports["injections"], reports["pins"])
