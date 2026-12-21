"""Cross-check fresh wire traces with both the actual driver and a separate reader."""

import argparse
import json
from collections import Counter
from pathlib import Path

from firmware import fourway

from ... import driver
from ..check import MODES, formatted, need, sha
from . import wire, wire_check


def driver_step(mode, row, block, before):
    result = wire_check.inspect(mode, row, block)
    packet = fourway.packet(mode, int(row["tag"]), int(row["a"]), int(row["q"]), 1, 15)
    requests = iter(block[i : i + 37] for i in range(0, 296, 37))
    pulses = []

    def read(data):
        raw = next(requests)
        need(data == raw[:8], "driver request differs")
        return raw[8:]

    expected = result["status"]
    try:
        after, assessment = driver.exchange(
            mode,
            packet,
            0,
            read,
            lambda step: pulses.append(step.count),
            lambda _entry: None,
            before,
        )
    except ValueError as error:
        need(
            str(error) == "control or disabled lane changed"
            and expected == "control_reject",
            "different driver rejection",
        )
        # The real driver terminates on a rejected control. Reconstruct the
        # counter state here solely to inspect the rest of the recorded run.
        after = before
        for step in driver.p.sequence(mode, packet):
            after = step.counts(*after)
    else:
        need(
            expected != "control_reject"
            and result["changes"] == assessment["wrong_bytes"]
            and result["observed"] == assessment["actual"]
            and (expected == "clean") == (not assessment["wrong_bytes"]),
            "driver classification",
        )
    need(next(requests, None) is None and pulses == [1] * 4, "request count")
    values = bytes.fromhex(result["observed"])
    rejected = False
    try:
        driver.classify(mode, packet, values, 0, require_clean=True)
    except ValueError as error:
        message = (
            "control or disabled lane changed"
            if expected == "control_reject"
            else "slow preflight failed"
        )
        need(str(error) == message, "strict guard reason")
        rejected = True
    need(rejected == result["reject_preflight"], "strict guard")
    return after, result


def grade(mode, raw):
    report = wire_check.score(mode, raw)
    states = Counter()
    strict = Counter()
    misses = Counter()
    changes = []
    before = None
    for j, row in enumerate(wire_check.population(mode)):
        if int(row["tag"]) == 0:
            before = (0, 0, 0)
        before, result = driver_step(mode, row, raw[296 * j : 296 * j + 296], before)
        key = row["arm"]
        states[key, result["status"]] += 1
        strict[key] += result["reject_preflight"]
        misses[key] += result["agreement_rule_miss"]
        if not result["ten_match"]:
            changes.append(result)
    for arm, part in report["arms"].items():
        need(
            all(states[arm, status] == n for status, n in part["status"].items())
            and strict[arm] == part["reject_preflight"]
            and misses[arm] == part["agreement_rule_miss"],
            "aggregate disagreement",
        )
    need(
        len(changes) == report["different_predictions"]
        and (changes or [None])[0] == report["first_different"],
        "mismatch accounting",
    )
    return report


def result(mode, root):
    record = wire.verify(mode, root)
    data = (root / "pins.bin").read_bytes()
    need(sha(data) == record["wire"], "pin bytes")
    report = grade(mode, data)
    with (root / "score.json").open("xb") as f:
        f.write(formatted(report))
    print(
        mode,
        report["frames"],
        "frames",
        report["different_predictions"],
        "prediction errors",
        json.dumps(report["arms"], sort_keys=True),
        flush=True,
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    result(args.mode, args.root)
