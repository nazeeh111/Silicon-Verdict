"""Independent small lower bounds from reachable unions of projected columns."""

import gzip
from argparse import ArgumentParser
from collections import Counter, defaultdict
from functools import reduce
from operator import or_

from bench.model import digest, loads, require, sha
from bench.panels import catalog
from manufacturing.records import formatted

from . import alternative, incidence, verify

OUTPUT = incidence.HERE / "reachability.json"


def bound(patterns, labels):
    """Every full cover reaches these columns. Count the hops to the full subset."""
    goal = sum(1 << k for k in labels)
    hits = {p & goal for p in patterns} - {0}
    require(hits and reduce(or_, hits) == goal, "impossible lower-bound witness")
    states = {0}
    levels = [1]
    while goal not in states:
        states.update({s | hit for s in states for hit in hits})
        require(len(states) > levels[-1], "exhausted unions")
        levels.append(len(states))
    return levels


def summary():
    data = loads(verify.SAMPLES.read_bytes())
    raw = gzip.decompress(incidence.RELATION.read_bytes())
    require(
        sha(verify.SAMPLES) == verify.PIN and digest(raw) == incidence.PIN,
        "unrecognized inputs",
    )
    rows = {}
    positions = defaultdict(set)
    commands = defaultdict(set)
    lower = Counter()
    events = 0
    for launch in range(16):
        masks, n = alternative.classes(raw, launch)
        events += n
        for direction, profiles in masks.items():
            directed = direction is not None
            name = "directed" if directed else "position"
            (case,) = [
                r
                for r in data["cases"][name]
                if (r["launch"], r["start"]) == (launch, direction)
            ]
            key = str(launch) + ("/" + str(direction) if directed else "")
            labels = sorted(set(case["incompatible"] + case["proof"]))
            require(len(labels) <= 10 and len(labels) > 0, "projected width")
            levels = bound(profiles, labels)
            require(
                len(levels) - 1 == len(case["commands"]),
                "projected lower bound too weak",
            )
            rows[key] = {"columns": labels, "reachable": levels}
            lower[name] += len(levels) - 1
            commands[name].update((launch, u) for u in case["commands"])
            if directed:
                whole = reduce(or_, profiles)
                for i in range(96):
                    if (whole >> i) & 1:
                        positions[launch, i // 2].add((direction, i % 2))

    polarities = Counter()
    for (launch, k), choices in positions.items():
        if len(choices) == 4:
            polarities["both"] += 1
        elif launch == k // 3:
            require(choices == {(0, 1), (1, 0)}, "inconsistent same-bit polarity")
            polarities["equal_bit"] += 1
        else:
            (value,) = {a for _, a in choices}
            require(choices == {(0, value), (1, value)}, "missing launch direction")
            polarities["v" + str(value)] += 1
    require(sum(polarities.values()) == len(positions), "unclassified position")
    original = catalog.read("mask")["vectors"]
    same = 0
    domains = verify.masks
    for row in data["cases"]["position"]:
        launch = row["launch"]
        for col, mask in domains(raw, launch, False)[None].items():
            first = next(u for u in row["commands"] if mask & (1 << u))
            key = f"p{verify.PAIRS[col % 3]}-{launch}-{col // 3}"
            same += int(original[key]["operands"][0] == first)
    return {
        "certificate": verify.PIN,
        "membership": incidence.PIN,
        "physical": False,
        "approved": False,
        "minimum_lower": dict(lower),
        "transitions": events,
        "polarities": dict(polarities),
        "absent": 768 - len(positions),
        "unchanged_assigned_position": same,
        "shared_commands": len(commands["position"] & commands["directed"]),
        "union": len(commands["position"] | commands["directed"]),
        "unions": rows,
    }


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    answer = summary()
    if args.write:
        with OUTPUT.open("xb") as out:
            out.write(formatted(answer))
    require(OUTPUT.read_bytes() == formatted(answer), "changed summary")
    print({k: v for k, v in answer.items() if k != "unions"})
