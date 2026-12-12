"""Minimize extra ordered inputs for the predeclared finite path population."""

import argparse
import csv
import json
import re
from collections import defaultdict

from manufacturing.comparison import ARMS
from manufacturing.records import formatted

from .analyze import SCHEDULE, export
from .gates import execute
from .model import WORKLOAD, Net, Stimulus, digest_row, masks, table, vector, words
from .polarity import (
    BUILD,
    HERE,
    VIEW,
    candidates,
    inputs,
    mounts,
    require,
    sha,
    verify,
)
from .symbolic import ENGINES, Lane, consensus, run
from .unrestricted import DIGEST, SCREEN

PROGRAM = HERE / "supplement.json"
INPUTS = "072725ea110c896202e10ea45c96cecffc31f0f4b4679c3fc1ca3d1ac693d5aa"


def read_tables():
    result = {}
    for file, expected in [
        ("summary.json", SCREEN),
        ("paths.csv", DIGEST),
        ("all-pairs.csv", INPUTS),
    ]:
        path = HERE / file
        require(sha(path.read_bytes()) == expected, "revised input " + file)
        with path.open() as f:
            result[file] = (
                list(csv.DictReader(f)) if file.endswith("csv") else json.load(f)
            )
    common = result["summary.json"]["results"]
    index = {
        (v["layout"], v["corner"], v["endpoint"]): v for v in result["all-pairs.csv"]
    }
    require(len(index) == len(result["paths.csv"]) == 2304, "revised path population")
    require(sha(WORKLOAD.read_bytes()) == SCHEDULE, "original schedule changed")
    targets = []
    for r in result["paths.csv"]:
        k = r["layout"]
        trial = index[k, r["corner"], r["endpoint"]]
        require(
            trial["limiting"] == r["limiting"]
            and bool(int(trial["robust"])) == bool(r["single_witness"]),
            "new robust path outside the single-bit certificates",
        )
        if (
            not common[k]["faults"]
            and int(r["limiting"])
            and int(trial["robust"])
            and not r["common_witness"]
        ):
            targets.append(r)
    require(len(targets) == 20, "unexpected supplement population")
    return targets, common, result["paths.csv"]


def decode(s):
    d = bytes.fromhex(s)
    require(len(d) == 4, "incorrect vector width")
    a, b, c, d = d
    return a + 256 * b, c + 256 * d


def restricted(targets):
    slots = sorted({decode(r["single_witness"]) for r in targets})
    bits = sorted({int(r["source_bit"]) for r in targets})
    require(
        len(slots) == len(bits)
        and sorted(a ^ b for a, b in slots) == [1 << i for i in bits],
        "single-bit upper bound does not match disjoint bit lower bound",
    )
    return bits, slots


def load_paths(targets, records, signed):
    devices = {}
    constraints = []
    for r in targets:
        key = r["layout"]
        if key not in devices:
            raw, groups, views, _ = inputs(key, records[key], signed)
            net = Net(raw, records[key]["registers"])
            idx = {
                (c, path["endpoint"]): path
                for c in VIEW
                for path in candidates(views[c], groups)
            }
            devices[key] = (raw, net, idx)
        _, net, idx = devices[key]
        path = idx[r["corner"], r["endpoint"]]
        require(digest_row(path) == r["pin_record_sha256"], "changed pin record")
        lane = int(r["lane"])
        desc = net.path(path, r["edge_bits"], lane)
        constraints.append((key, lane, desc))
    return devices, constraints


def formulas(devices, constraints):
    # Share one exact combinational cone for all cases in a given layout and lane.
    env = {}
    clauses = []
    for key, lane, desc in constraints:
        if (key, lane) not in env:
            env[key, lane] = Lane(lane, devices[key][1].cone(lane))
        clauses.append(((key, lane), env[key, lane].queries(desc)[2]))
    return env, clauses


def encoding(env, clauses, k, fixed=None, optimize=False):
    require(k > 0, "at least one target")
    instance = ["(set-logic QF_BV)"]
    names = []
    cover = [[] for _ in clauses]
    for j in range(k):
        word = f"word{j}"
        names.append(word)
        instance.append(f"(declare-fun {word} () (_ BitVec 32))")
        if j:
            instance.append(f"(assert (bvule {names[j - 1]} {word}))")
        if fixed:
            a, b = fixed[j]
            instance.append(f"(assert (= {word} #x{(a + 65536 * b):08x}))")
        for i, (pair, unit) in enumerate(env.items()):

            def rename(s, slot=j, block=i, symbol=word, lane=unit.lane):
                return re.sub(
                    r"\bw\b",
                    symbol,
                    s.replace("x" + str(lane) + "_", f"slot{slot}case{block}_"),
                )

            instance.extend(rename(line) for line in unit.body)
            for n, (target, formula) in enumerate(clauses):
                if target == pair:
                    cover[n].append(rename(formula))
    for group in cover:
        require(len(group) == k, "omitted slot")
        expr = group[0] if k == 1 else "(or " + " ".join(group) + ")"
        instance.append("(assert " + expr + ")")
    if optimize:
        instance.extend(f"(minimize {w})" for w in names)
    instance.append("(check-sat)")
    if optimize:
        instance.append("(get-value (" + " ".join(names) + "))")
    return "\n".join([*instance, "(exit)", ""])


def minimize(env, clauses, upper, frozen):
    records = []
    for k in range(1, len(upper) + 1):
        code = encoding(env, clauses, k)
        (BUILD / f"cover-{k}.smt2").write_text(code)
        (sat,) = consensus(code, 1)
        records.append(
            {"slots": k, "satisfiable": sat, "query_sha256": sha(code.encode())}
        )
        print("cover", k, sat, flush=True)
        if not sat:
            continue
        if frozen is not None:
            solution = [decode(v) for v in frozen]
        elif k == len(upper):
            solution = sorted(upper, key=lambda v: v[0] + 65536 * v[1])
        else:
            output = run(ENGINES[0], encoding(env, clauses, k, optimize=True))
            found = {
                int(i): int(v, 16)
                for i, v in re.findall(
                    r"\(word([0-9]+) #x([0-9a-fA-F]{8})\)", "\n".join(output)
                )
            }
            require(
                output[0] == "sat" and set(found) == set(range(k)),
                "model not available",
            )
            solution = [(found[i] & 65535, found[i] >> 16) for i in range(k)]
        require(
            len(solution) == k
            and len(set(solution)) == k
            and not set(solution) & set(words()),
            "bad supplementary slot",
        )
        locked = encoding(env, clauses, k, fixed=solution)
        require(consensus(locked, 1) == [True], "model does not cover requirements")
        return solution, records
    raise ValueError("lost known upper bound")


class Selected(Stimulus):
    def __init__(self, slots):
        self.records = slots
        self.bit = None
        self.mask = (1 << len(slots)) - 1
        self.old = table([a for a, b in slots])
        self.new = table([b for a, b in slots])


def verify_witnesses(devices, constraints, slots):
    pop = Selected(slots)
    covered = []
    for key, lane, desc in constraints:
        net = devices[key][1]
        values = net.evaluate(lane, net.cone(lane), pop)
        hit = masks(values, desc, pop.mask)[2]
        indices = [i for i in range(len(slots)) if hit & (1 << i)]
        require(indices, "unwitnessed supplement target")
        covered.append(indices)
    require(
        {a[0] for a in covered if len(a) == 1} == set(range(len(slots))),
        "a supplementary trial is redundant",
    )
    return covered


def order_screen(common, rows, records):
    # These are extrema of a finite table, not physical delay bounds.
    results = {}
    for k, info in common.items():
        if not info["static_25ps"]:
            continue
        cases = [r for r in rows if r["layout"] == k]
        results[k] = {}
        for arm in info["static_25ps"]:
            i, j, b, c = ARMS[arm]
            profiles = {}
            for pop in ["common", "single"]:
                samples = []
                for corner in VIEW:
                    held = records[k]["timing"][corner]["held"]
                    ceiling = round(held["control_ps"] * 1000)
                    for x, y in [(i, b), (j, c)]:
                        values = [r for r in cases if r["corner"] == corner]

                        def extent(index, rs=values, which=pop):
                            options = [r for r in rs if int(r["lane"]) == index]
                            require(len(options) == 8, "partial output")
                            high = max(int(r["required_fs"]) for r in options)
                            low = max(
                                (
                                    int(r["required_fs"])
                                    for r in options
                                    if r[which + "_witness"]
                                ),
                                default=None,
                            )
                            return low, high

                        left, right = extent(x), extent(y)
                        require(left[1] != right[1], "tie in qualified pair")
                        slow, fast = (
                            (left, right) if left[1] > right[1] else (right, left)
                        )
                        gap = slow[0] - fast[1] if slow[0] is not None else None
                        margin = (
                            None
                            if None in (slow[0], fast[0])
                            else min(slow[0], fast[0]) - ceiling
                        )
                        passes = (
                            gap is not None
                            and margin is not None
                            and min(gap, margin) > 50000
                        )
                        samples.append(
                            {
                                "corner": corner,
                                "lanes": [x, y],
                                "direct_fs": left,
                                "challenger_fs": right,
                                "control_fs": ceiling,
                                "gap_fs": gap,
                                "margin_fs": margin,
                                "passes": passes,
                            }
                        )
                profiles[pop] = {
                    "passes": all(t["passes"] for t in samples),
                    "tests": samples,
                }
            results[k][arm] = profiles
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    verify()
    records, signed = mounts(a.fetch)
    BUILD.mkdir(exist_ok=True, parents=True)
    targets, common, rows = read_tables()
    bits, sic = restricted(targets)
    devices, constraints = load_paths(targets, records, signed)
    env, clauses = formulas(devices, constraints)
    frozen = (
        None if a.write else json.loads(PROGRAM.read_bytes())["arbitrary"]["added_hex"]
    )
    wide, bounds = minimize(env, clauses, sic, frozen)
    scenes = {k: defaultdict(list) for k in devices}
    result = {
        "authorized_for_testing": False,
        "physical": False,
        "domain": "limiting_paths_excluding_electrical_failures",
        "schedule_sha256": SCHEDULE,
        "paths_sha256": DIGEST,
        "single_lower_bound_distinct_bits": bits,
        "targets": [
            {k: t[k] for k in ("layout", "corner", "lane", "output_bit", "endpoint")}
            for t in targets
        ],
        "unrestricted_checks": bounds,
    }
    for label, slots in [("single", sic), ("arbitrary", wide)]:
        cover = verify_witnesses(devices, constraints, slots)
        for (key, _, desc), ids in zip(constraints, cover, strict=True):
            for j in ids:
                scenes[key][slots[j]].append(desc)
        result[label] = {
            "added_hex": [bytes(vector(pair)).hex() for pair in slots],
            "target_to_slots": cover,
        }
        print(label, result[label]["added_hex"])
    result["gates"] = {}
    for k, (net, circuit, _) in devices.items():
        result["gates"][k] = execute(
            k + "-extra", net, circuit, scenes[k], records[k]["registers"] == 400, True
        )
    result["partial_order"] = order_screen(common, rows, records)
    for k, arms in result["partial_order"].items():
        print(
            k,
            [
                (arm, results["common"]["passes"], results["single"]["passes"])
                for arm, results in arms.items()
            ],
        )
    export("supplement.json", formatted(result), a.write)


if __name__ == "__main__":
    main()
