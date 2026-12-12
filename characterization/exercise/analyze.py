"""Do the exact static path reports describe exercisable operand transitions?

All outputs describe extracted and simulated models only.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from io import StringIO

from manufacturing.comparison import ARMS, analyze, eligible
from manufacturing.records import formatted

from .gates import execute
from .model import WORKLOAD, Net, digest_row, masks, population, vector
from .polarity import (
    AUDIT,
    BUILD,
    HERE,
    LABELS,
    MANIFEST,
    VIEW,
    candidates,
    inputs,
    mounts,
    require,
    sha,
    verify,
)

SCHEDULE = "150c74f3d438824861d8437394bf37db71af945f874eb1e98760a2c0e1eb0074"
PINFILE = HERE / "polarity.json"


def inspect_mask(values, pop, desc, scenes):
    direction, quiet, verified = masks(values, desc, pop.mask)
    v = ""
    if verified:
        idx = (verified & -verified).bit_length() - 1
        pair = pop.pair(idx)
        v = bytes(vector(pair)).hex()
        scenes[pair].append(desc)
    return {
        "direction": direction.bit_count(),
        "settled": quiet.bit_count(),
        "robust": verified.bit_count(),
        "witness": v,
    }


def exercise(name, record, net, groups, views, signs):
    data = Net(net, record["registers"])
    samples = defaultdict(list)
    tasks = defaultdict(list)
    for c in VIEW:
        report = views[c]
        entries = signs[c]
        require(entries["json_sha256"] == sha(report), "direction report mismatch")
        drift = dict(entries["second_report_differences"])
        for path, edges in zip(
            candidates(report, groups), entries["edges"], strict=True
        ):
            end = path["endpoint"]
            lane = int(groups[end[:-2]][-2:])
            desc = data.path(path, edges, lane)
            tasks[lane].append((c, path, edges, desc, drift.get(end, "same")))
    rows = []
    for lane in range(2, 14):
        todo = tasks[lane]
        require(len(todo) == 24, "partial lane")
        cone = data.cone(lane)
        # Holding the postword fixed is essential to single-bit completeness.
        # Any input dependence on the old *storage* word would invalidate it.
        require(
            not any(q.startswith(("a0[", "b0[")) for q in cone[0]),
            "capture cone depends on the originally loaded word",
        )
        foreign = [
            q
            for q in cone[0]
            if q.startswith("lane_") and not q.startswith(f"lane_{lane}.")
        ]
        require(
            not foreign or name == "phase_four", "unexpected foreign side-cone states"
        )
        # Exercise all 16 one-bit populations, including bits with no critical path.
        states = {
            bit: data.evaluate(lane, cone, population(bit))
            for bit in [*range(16), None]
        }
        for c in VIEW:
            paths = [p for p in todo if p[0] == c]
            require(
                sorted(p[3]["output"] for p in paths) == list(range(8)), "missing bit"
            )
            least = min(path["slack"] for _, path, *_ in paths)
            require(
                round(20000 - 1e12 * least, 3)
                == record["timing"][c]["held"]["paths_ps"][f"capture_{lane:02d}"][
                    "max"
                ],
                "changed limiting path",
            )
            for _, path, edges, desc, drift in paths:
                bit = desc["launch"]
                line = {
                    "layout": name,
                    "corner": c,
                    "lane": lane,
                    "output_bit": desc["output"],
                    "limiting": int(path["slack"] == least),
                    "source_bit": bit,
                    "startpoint": path["startpoint"],
                    "endpoint": path["endpoint"],
                    "required_fs": round(1000 * round(20000 - path["slack"] * 1e12, 3)),
                    "pin_record_sha256": digest_row(path),
                    "edge_bits": edges,
                    "requery": drift,
                    "foreign_cone_leaves": len(foreign),
                }
                for key, i in [("single", bit), ("common", None)]:
                    result = inspect_mask(states[i], population(i), desc, samples)
                    for k, v in result.items():
                        line[key + "_" + k] = v
                if line["limiting"]:
                    require(
                        line["required_fs"]
                        == round(
                            1000
                            * record["timing"][c]["held"]["paths_ps"][
                                f"capture_{lane:02d}"
                            ]["max"]
                        ),
                        "limiter disagrees with the archived rounding convention",
                    )
                rows.append(line)
        del states
    rows.sort(key=lambda x: (x["corner"], x["lane"], x["output_bit"]))
    require(len(rows) == 288, "wrong number of paths")
    return data, rows, samples


def summary(record, rows, scenes):
    decision = analyze(record)["modes"]["held"]
    limiting = [r for r in rows if r["limiting"]]
    require(
        {(r["corner"], r["lane"]) for r in limiting}
        == {(c, n) for n in range(2, 14) for c in VIEW},
        "missing limiting path",
    )
    prequalified = [k for k, r in decision["arms"].items() if eligible(r, 25)]
    require(
        len(prequalified) == decision["qualified_counts"]["25"],
        "contrast count changed",
    )
    out = {
        "approved_for_testing": False,
        "gds_sha256": record["gds_sha256"],
        "faults": record["electrical_exceptions"],
        "paths": len(rows),
        "limiting": len(limiting),
        "requery": dict(Counter(r["requery"] for r in rows)),
        "static_25ps": prequalified,
        "gate_vectors": len(scenes),
    }
    for label in ["single", "common", "either"]:

        def passes(r, source=label):
            return (
                bool(r[source + "_robust"])
                if source != "either"
                else bool(r["common_robust"] or r["single_robust"])
            )

        coverage = {
            "all": sum(map(passes, rows)),
            "limiting": sum(map(passes, limiting)),
            "contrasts_25ps": [
                k
                for k in prequalified
                if all(passes(r) for r in limiting if r["lane"] in ARMS[k])
            ],
        }
        if label != "either":
            coverage["directions_possible"] = sum(
                r[label + "_direction"] > 0 for r in rows
            )
            coverage["equal_side_values"] = sum(r[label + "_settled"] > 0 for r in rows)
        out[label] = coverage
    require(
        sum(len(items) for items in scenes.values())
        == out["single"]["all"] + out["common"]["all"],
        "missing simulated claim",
    )
    return out


def csv_data(rows):
    stream = StringIO()
    w = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return stream.getvalue().encode()


def export(filename, content, write):
    p = BUILD / filename
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content)
    print(filename, sha(content))
    if write:
        (HERE / filename).write_bytes(content)
    else:
        require((HERE / filename).read_bytes() == content, "changed " + filename)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument(
        "--simulate",
        action="store_true",
        help="run Icarus uncut gate tests including mutations",
    )
    p.add_argument(
        "--write",
        action="store_true",
        help="record regenerated results after an intentional revision",
    )
    args = p.parse_args()
    verify()
    records, signed = mounts(args.fetch)
    require(
        sha(PINFILE.read_bytes())
        == "00c872f89b5b89b893b1d8315354e9982ed5b2efcbe9279b1aac407bf270a2f2",
        "polarity evidence changed",
    )
    signs = json.loads(PINFILE.read_bytes())
    require(
        signs["schema"] == "path-directions-2"
        and signs["manifest_sha256"] == MANIFEST
        and signs["inputs"] == AUDIT
        and set(signs["cases"]) == set(LABELS),
        "wrong polarity origin",
    )
    require(sha(WORKLOAD.read_bytes()) == SCHEDULE, "changed common workload")
    lines = []
    counts = {}
    tests = {}
    for k in LABELS:
        rec = records[k]
        verilog, groups, views, _ = inputs(k, rec, signed)
        circuit, rows, scenes = exercise(
            k, rec, verilog, groups, views, signs["cases"][k]
        )
        lines.extend(rows)
        stats = summary(rec, rows, scenes)
        counts[k] = stats
        print(
            k,
            stats["static_25ps"],
            "single",
            stats["single"],
            "common",
            stats["common"],
            "either",
            stats["either"],
            "vectors",
            len(scenes),
            flush=True,
        )
        if args.simulate:
            tests[k] = execute(
                k, verilog, circuit, scenes, rec["registers"] == 400, True
            )
            print("GATE_PASS", k, tests[k], flush=True)
    require(len(lines) == 2304, "missing path")
    paths = csv_data(lines)
    meta = {
        "evidence": "held_command_functional_path_analysis",
        "physical": False,
        "submission_allowed": False,
        "workload_sha256": SCHEDULE,
        "polarity_sha256": sha(PINFILE.read_bytes()),
        "paths_sha256": sha(paths),
        "timing_manifest_sha256": MANIFEST,
        "results": counts,
    }
    export("summary.json", formatted(meta), args.write)
    export("paths.csv", paths, args.write)
    if args.simulate:
        export(
            "gates.json",
            formatted(
                {
                    "evidence": "zero_delay_gate_simulation",
                    "hardware": False,
                    "paths_sha256": sha(paths),
                    "results": tests,
                }
            ),
            args.write,
        )


if __name__ == "__main__":
    main()
