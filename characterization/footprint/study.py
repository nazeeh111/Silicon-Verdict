"""Find a common UI0 test across the 1x2 and 2x2 original routed blocks."""

import argparse
import json
import subprocess
from pathlib import Path

from characterization.exercise.polarity import raw
from characterization.library import verify
from characterization.paired.search import (
    SDF,
    DelayTables,
    Net,
    View,
    describe,
    groups,
    lead,
    margins,
    trace,
    vector,
)
from manufacturing.comparison import ARMS, CORNERS, fs
from manufacturing.devices.sources import GATES, binding
from manufacturing.records import REPOSITORY, TOP, digest, formatted, require

HERE = Path(__file__).resolve().parent
DEST = HERE.parents[1] / "build/footprint"
PLAN = "d8a0e28c5f70b0e37338b9e91056819cf18d6b5fd1999635d3b52aba10d874fb"
BLOCKS = ("phase_two", "phase_four_area")
PLANES = ("separate", "common")
MANIFEST = {
    "phase_two": "a415caa00aac6ee7c26e3ed73a559e1fcb0293ffc93bce3070219ade427b50f5",
    "phase_four_area": "9a80e5a2eae2a61d72764566f592cf25ccc7c4a8c6e5e2e306ce4490632a816c",
}
BINDINGS = {
    "phase_two": "7cb515d5959fac99e872445757657dbcb4051ebac2795088f1845907bfb6945a",
    "phase_four_area": "2fd09ddcd02a7f25e8f1e29b6ffb10726b281de1cdfd609f7107ff612943a51e",
}
COUNTS = {
    "phase_two": (6608, 10716, 784, 784),
    "phase_four_area": (6604, 10712, 784, 784),
}


def block(name):
    record = HERE.parents[1] / "manufacturing" / "comparison" / (name + ".json")
    require(digest(record.read_bytes()) == BINDINGS[name], "changed macro receipt")
    key, b = binding(name)
    require(
        not b["electrical_exceptions"]
        and b["strategy"] == "area"
        and b["registers"] == 392
        and b["id"] == name
        and b["tiles"] == {"phase_two": "1x2", "phase_four_area": "2x2"}[name],
        "ineligible layout",
    )
    return key, b


def inputs(name, fetch=False):
    key, b = block(name)
    if fetch:
        subprocess.run(
            ["git", "fetch", "--no-tags", REPOSITORY + ".git", key], check=True
        )
    manifest = raw(key, "manifest.json")
    require(digest(manifest) == MANIFEST[name], "changed source manifest")
    record = json.loads(manifest)
    require(
        record["html_url"] == b["run"] and record["conclusion"] == "success",
        "run drift",
    )

    def read(path):
        data = raw(key, path)
        require(digest(data) == record["files"][path], "input digest " + path)
        return data

    net = read(GATES)
    spef = read(f"submission/{TOP}.nom.spef")
    sdc = read(f"final/sdc/{TOP}.sdc")
    sdfs = {
        corner: read(f"final/sdf/nom_{v}/{TOP}__nom_{v}.sdf")
        for corner, (v, _) in SDF.items()
    }
    require(
        digest(net) == b["netlist"]
        and digest(spef) == b["spef_sha256"]
        and set(sdfs) == set(CORNERS),
        "netlist or SPEF mismatch",
    )
    return b, net, sdfs, spef, sdc


class Delays(DelayTables):
    def __init__(self, name, net, sdf):
        self.read_tables(sdf.decode(), View(net), COUNTS[name])


def controls(b):
    return {c: fs(b["timing"][c]["select"]["control_ps"]) for c in CORNERS}


def routes(net, views, cone, lane, bit):
    result = []
    for target, (values, paths, change) in enumerate(trace(net, cone, lane, bit, True)):
        capture = net.source[f"lane_{lane}.sampled[{target}]"]
        rows = []
        for p in paths:
            scores = {c: lead(views[c], p, capture) for c in CORNERS}
            rows.append((p, scores, capture, values))
        result.append((change, rows))
    return result


def summary():
    return {
        "changes": 0,
        "certified": 0,
        "classes": 0,
        "qualified": [0, 0],
        "pair_only": [0, 0],
        "selected": None,
    }


def candidates(changes, groups_by_lane, control):
    used = 0
    out = []
    for mask, quad in groups(groups_by_lane):
        require(mask and not mask & used and mask & changes == mask, "invalid grouping")
        used |= mask
        out.append((mask, quad, margins(quad, control, True)))
    # Independent of the recursion, the joint support is intersection
    # of the four unions. Each union must also be disjoint.
    expect = changes
    for items in groups_by_lane:
        available = 0
        for r, *_ in items:
            require(not available & r.mask, "overlap within a lane")
            available |= r.mask
        expect &= available
    require(used == expect, "classes do not partition certified set")
    return used, out


def propose(answers, nets, lanes, key, mode, records, mask, target, bit, best):
    word = (mask & -mask).bit_length() - 1
    size = mask.bit_count()
    names = tuple(records)
    for name in names:
        stats = answers[mode][name]["comparisons"][key]
        stats["certified"] += size
        stats["classes"] += 1
    for index, direction in enumerate(["direct", "challenger"]):
        control = min(c[2][0] for c in records.values())
        gap = min(c[2][1][index] for c in records.values())
        score = min(control, gap)
        rank = (score, -index, -target, -bit, -word)
        uid = (mode, names, key)
        better = uid not in best or rank > best[uid]
        if better:
            best[uid] = rank
        for name, (_, quad, (ctl, gaps)) in records.items():
            stats = answers[mode][name]["comparisons"][key]
            stats["qualified"][index] += size * (score > 50000)
            stats["pair_only"][index] += size * (gap > 50000)
            if better:
                stats["selected"] = {
                    "direction": direction,
                    "gap_fs": gaps[index],
                    "control_gap_fs": ctl,
                    "score_fs": min(gaps[index], ctl),
                    "clears_25ps": min(gaps[index], ctl) > 50000,
                    "policy_score_fs": score,
                    "changing_input": bit,
                    "target": target,
                    "stimulus": vector((word, word ^ (1 << bit))),
                    "identical_routes": size,
                    "paths": [
                        describe(nets[name], lane, target, word, q)
                        for lane, q in zip(lanes, quad, strict=True)
                    ],
                }


def solve(files):
    nets = {}
    views = {}
    answers = {mode: {} for mode in PLANES}
    cones = {}
    best = {}
    for name in BLOCKS:
        b, net, sdfs, _, _ = files[name]
        nets[name] = Net(net, b["registers"])
        views[name] = {c: Delays(name, nets[name], sdfs[c]) for c in CORNERS}
        cones[name] = {lane: nets[name].cone(lane) for lane in range(2, 14)}
        for mode in PLANES:
            answers[mode][name] = {
                "gds_sha256": b["gds_sha256"],
                "netlist": b["netlist"],
                "sdf_sha256": {c: digest(raw) for c, raw in sdfs.items()},
                "control_fs": controls(b),
                "comparisons": {k: summary() for k in ARMS},
            }
    for task, start in [("add", 2), ("fir", 8)]:
        for bit in range(16):
            table = {
                n: {
                    lane: routes(nets[n], views[n], cones[n][lane], lane, bit)
                    for lane in range(start, start + 6)
                }
                for n in BLOCKS
            }
            for arm in ("draw", "search"):
                key = task + "_" + arm
                lanes = ARMS[key]
                for target in range(8):
                    changes = {table[n][i][target][0] for i in lanes for n in BLOCKS}
                    require(len(changes) == 1, "function mismatch")
                    change = changes.pop()
                    cases = {}
                    supports = {}
                    for n in BLOCKS:
                        for mode in PLANES:
                            answers[mode][n]["comparisons"][key]["changes"] += (
                                change.bit_count()
                            )
                        groups_by_lane = [table[n][i][target][1] for i in lanes]
                        supports[n], cases[n] = candidates(
                            change, groups_by_lane, answers["separate"][n]["control_fs"]
                        )
                        for receipt in cases[n]:
                            propose(
                                answers,
                                nets,
                                lanes,
                                key,
                                "separate",
                                {n: receipt},
                                receipt[0],
                                target,
                                bit,
                                best,
                            )
                    joined = 0
                    a, b = BLOCKS
                    for x in cases[a]:
                        for y in cases[b]:
                            mask = x[0] & y[0]
                            if mask:
                                require(not joined & mask, "overlapping common cases")
                                joined |= mask
                                propose(
                                    answers,
                                    nets,
                                    lanes,
                                    key,
                                    "common",
                                    {a: x, b: y},
                                    mask,
                                    target,
                                    bit,
                                    best,
                                )
                    require(joined == supports[a] & supports[b], "intersection missing")
    for mode in PLANES:
        for n in BLOCKS:
            for k, row in answers[mode][n]["comparisons"].items():
                require(
                    sum(row["qualified"])
                    <= sum(row["pair_only"])
                    <= row["certified"]
                    <= row["changes"],
                    "impossible support",
                )
                print(
                    mode,
                    n,
                    k,
                    row["certified"],
                    row["classes"],
                    row["qualified"],
                    None if not row["selected"] else row["selected"]["policy_score_fs"],
                    flush=True,
                )
    return answers


def freeze(fetch=False):
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed scope")
    verify()
    files = {n: inputs(n, fetch) for n in BLOCKS}
    return formatted(
        {
            "schema": "sv-binary-select-footprints-v1",
            "plan": PLAN,
            "physical": False,
            "integrated_fill": False,
            "authorized_for_testing": False,
            "entries": solve(files),
        }
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--write", type=Path)
    opts = p.parse_args()
    data = freeze(opts.fetch)
    if opts.write:
        with opts.write.open("xb") as out:
            out.write(data)
    else:
        require(data == (HERE / "choices.json").read_bytes(), "different selection")
    print("CHOICES", digest(data))


if __name__ == "__main__":
    main()
