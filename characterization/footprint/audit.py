"""Reconstruct each frozen contrast, including the veto from either reference."""

import argparse
import csv
from io import StringIO
import json
from pathlib import Path

from characterization.paired.replay import command, evaluate, tests
from manufacturing.comparison import ARMS, CORNERS
from manufacturing.records import digest, formatted, require, tree
from .replay import PIN, choices, trial
from .study import BLOCKS, HERE, PLANES, block, controls

COMMIT = "ee7785934f4068fef55e4f366e2e0eab02389b73"
SEAL = "4d7fae83198241a973d7b5c109d86b1d41f9418461e5d49a41da6f7ced71eb1b"


def reduce_sta(selection, paths, control, lanes, key):
    if selection is None:
        return {"status": "no stimulus"}
    gaps, refs = [], []
    for corner in CORNERS:
        rows = [paths[f"{key}-{corner}-{lane:02}"] for lane in lanes]
        if not all(p["status"] == "exact" for p in rows):
            return {"status": "unresolved path"}
        a, b, x, y = [p["required_fs"] for p in rows]
        gaps.extend((x - a, y - b))
        refs.extend(t - control[corner] for t in (a, b, x, y))
    sign = {"direct": 1, "challenger": -1}[selection["direction"]]
    margin = min(sign * g for g in gaps)
    passed = min(margin, min(refs)) > 50000
    return dict(
        status="matched pins",
        gaps_fs=gaps,
        direction=selection["direction"],
        margin_fs=margin,
        control_gap_fs=min(refs),
        clears_25ps=passed,
        both_models_clear_25ps=passed and selection["clears_25ps"],
    )


def verify(doc, files, raw=None):
    entries = choices()
    require(
        doc["selection"] == PIN and doc["physical"] is doc["authorization"] is False,
        "scope changed",
    )
    expect = {mode + "-" + name for name in BLOCKS for mode in PLANES}
    require(set(doc["results"]) == expect, "wrong runs")
    table = StringIO()
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(
        "mode layout pair a0 b0 a1 b1 bit order sdf_pair_fs sdf_reference_fs sta_pair_fs sta_reference_fs joint_margin_fs passed".split()
    )
    seen = set()
    for mode in PLANES:
        for name in BLOCKS:
            tag = mode + "-" + name
            rec = doc["results"][tag]
            data = entries[mode][name]
            _, b = block(name)
            require(
                data["netlist"] == b["netlist"]
                and data["gds_sha256"] == b["gds_sha256"]
                and data["control_fs"] == controls(b),
                "identity",
            )
            require(
                set(rec["contrasts"]) == set(rec["gates"]) == set(ARMS)
                and len(rec["paths"]) == 48,
                "incomplete trials",
            )
            for key, lanes in ARMS.items():
                row = data["comparisons"][key]
                s = row["selected"]
                stub, pin = trial(key, row)
                body, counts = tests("lead", stub)
                gate = dict(
                    **counts,
                    test_sha256=digest(body.encode()),
                    netlist_sha256=b["netlist"],
                    false_pin=pin,
                    false_pin_rejected=True,
                    physical=False,
                )
                require(
                    formatted(gate) == formatted(rec["gates"][key]),
                    "gate control failure",
                )
                for path in s["paths"]:
                    for c in CORNERS:
                        label = f"{key}-{c}-{path['lane']:02}"
                        addr = f"audit/{tag}/{label}.json"
                        receipt = rec["paths"][label]
                        require(
                            addr not in seen
                            and receipt["report_sha256"] == files[addr]
                            and receipt["commands_sha256"]
                            == digest(command("lead", path).encode()),
                            "query changed",
                        )
                        seen.add(addr)
                        if raw is not None:
                            check = evaluate("lead", path, raw[addr])
                            expected = dict(
                                **check,
                                report_sha256=digest(raw[addr]),
                                commands_sha256=receipt["commands_sha256"],
                            )
                            require(
                                formatted(expected) == formatted(receipt),
                                "report changed",
                            )
                out = reduce_sta(s, rec["paths"], data["control_fs"], lanes, key)
                require(
                    formatted(out) == formatted(rec["contrasts"][key]),
                    "wrong STA result",
                )
                pair, ref = out.get("margin_fs"), out.get("control_gap_fs")
                score = (
                    None
                    if pair is None
                    else min(pair, ref, s["gap_fs"], s["control_gap_fs"])
                )
                writer.writerow(
                    [
                        mode,
                        name,
                        key,
                        *s["stimulus"],
                        s["target"],
                        s["direction"],
                        s["gap_fs"],
                        s["control_gap_fs"],
                        pair,
                        ref,
                        score,
                        score is not None and score > 50000,
                    ]
                )
    require(
        len(seen) == 192 and set(files) == seen | {"audit/replay.json"},
        "archive coverage",
    )
    return table.getvalue().encode()


def audit(raw=None):
    manifest = (HERE / "manifest.json").read_bytes()
    require(digest(manifest) == SEAL, "changed manifest")
    meta = json.loads(manifest)
    data = (HERE / "replay.json").read_bytes()
    require(
        meta["conclusion"] == "success"
        and digest(data) == meta["files"]["audit/replay.json"],
        "changed results",
    )
    if raw is not None:
        require(
            raw["manifest.json"] == manifest and raw["audit/replay.json"] == data,
            "unbound inputs",
        )
    return verify(json.loads(data), meta["files"], raw)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--local-objects", action="store_true")
    p.add_argument("--write", type=Path)
    a = p.parse_args()
    out = audit(tree(COMMIT, a.fetch) if a.fetch or a.local_objects else None)
    if a.write:
        with a.write.open("xb") as dest:
            dest.write(out)
    else:
        require(out == (HERE / "scores.csv").read_bytes(), "score drift")
    print("Verified 16 trials, 16 capture-pin controls and 192 timing queries")


if __name__ == "__main__":
    main()
