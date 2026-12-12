"""Classify each input by all three directed reference paths on both layouts."""

import argparse
import json
import re
from itertools import product
from pathlib import Path

from characterization.crossmap import census as common
from characterization.crossmap.independent import evaluate
from characterization.paired.search import FULL, Net, describe, groups, lead, trace
from characterization.toggle.frame import FileDelays, Toggle
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "build" / "controlcase"
OUT = ROOT / "evidence"
PLAN = "d483a7a421fba2926946f1cf480550d3b7720dcfa868d4166f8d4a7cda437ee4"
LANES = (0, 1, 14)


class Command(Toggle):
    """Prime the echo and both XOR banks identically to the competing data lanes."""

    def assignment(self, wire, lane):
        require(lane in LANES, "reference path outside reference bank")
        if wire == "ui_in[0]":
            return 0, FULL
        if wire in ("rst_n", "ena") or re.fullmatch(r"uio_in\[[0-7]\]", wire):
            return FULL, FULL
        m = re.fullmatch(r"lane_(?:[0-9]|1[0-4])\.([ab])_[qd]\[([0-7])\]", wire)
        require(m and (not wire.endswith("a_d[0]")), "unknown command leaf " + wire)
        index = int(m[2]) + (8 if m[1] == "b" else 0)
        value = self.profile.old[index]
        return value, value


def references(raw, sdfs):
    ref = Net(raw, 400)
    delays = {c: FileDelays(ref, sdfs[c]) for c in CORNERS}
    arms = []
    for lane in LANES:
        cone = ref.cone(lane)
        values = trace(ref, cone, lane, 0, True, Command(0))
        require(
            [z[2] for z in values] == [FULL] + [0] * 7,
            "control word changed incorrectly",
        )
        levels, routes, _ = values[0]
        flop = ref.source[f"lane_{lane}.sampled[0]"]
        arm = []
        for path in routes:
            timing = {c: lead(delays[c], path, flop) for c in CORNERS}
            arm.append((path, timing, flop, levels))
        arms.append(arm)
    cases = []
    pins = {}
    union = 0
    for mask, links in groups(arms):
        keys = common.present(links, ref, LANES, 0, mask)
        for m in common.refine(mask, keys):
            require(m and not (m & union), "duplicate reference word")
            union |= m
            values = common.labels(links, ref, LANES, 0, m, pins)
            for k, link, lane in zip(values, links, LANES, strict=True):
                require(
                    pins[k] == describe(ref, lane, 0, common.first(m), link),
                    "invalid representative",
                )
            cases.append((m, values))
    return sorted(cases, key=lambda x: common.first(x[0])), pins


def checked_cases(mode, cases, pins):
    allowed, verified = evaluate(mode, pins, controls=True)
    joint = FULL
    for lane in LANES:
        joint &= allowed[lane, 0]
        require(not any(allowed[lane, j] for j in range(1, 8)), "spurious high bits")
    seen = 0
    paths = set()
    for mask, keys in cases:
        current = FULL
        for lane, key in zip(LANES, keys, strict=True):
            require(
                pins[key]["lane"] == lane and pins[key]["output"] == 0,
                "wrong reference",
            )
            paths.add(key)
            current &= verified[key]
        require(
            current == mask and mask > 0 and not seen & mask,
            "backward reference changed",
        )
        seen |= current
    require(seen == joint and paths == pins.keys(), "missing reference class")
    print(
        mode,
        len(cases),
        "groups of reference paths for",
        seen.bit_count(),
        "words",
        len(common.queries(pins)[0]),
        "queries",
        flush=True,
    )


def controls(files):
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed protocol")
    assignments = {}
    pins = {}
    for m in common.MODES:
        cases, bank = references(files[m][1], files[m][-1])
        checked_cases(m, cases, bank)
        assignments[m] = cases
        pins[m] = bank
    blocks = []
    for (a, ap), (d, dp) in product(assignments["area"], assignments["delay"]):
        if a & d:
            blocks.append((a & d, {"area": ap, "delay": dp}))
    require(sum(m.bit_count() for m, _ in blocks) <= 65536, "intersection overflow")
    return sorted(blocks, key=lambda r: common.first(r[0])), pins


def descriptors(blocks):
    return [
        {
            **v,
            "word": common.first(m),
            "words": m.bit_count(),
            "sha256": common.fingerprint(m),
        }
        for m, v in blocks
    ]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    opt = p.parse_args()
    files = common.inputs(opt.fetch)
    blocks, pins = controls(files)
    ROOT.mkdir(exist_ok=True, parents=True)
    (ROOT / "classes.json").write_bytes(formatted(descriptors(blocks)))
    print(json.dumps([(x["word"], x["words"]) for x in descriptors(blocks)]))
