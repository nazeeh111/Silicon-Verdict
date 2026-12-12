"""Measure every distinct reference query and combine it with frozen data timing."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path

from characterization.crossmap import audit as prior
from characterization.crossmap import census as common
from characterization.crossmap.search import select
from characterization.paired.replay import simulate
from characterization.paired.search import margins
from characterization.toggle.run import run_batch
from manufacturing.comparison import ARMS, CORNERS, fs
from manufacturing.records import digest, formatted, require, tree

from .paths import HERE, OUT, PLAN, ROOT, controls, descriptors


def write(name, body, check):
    dst = OUT / name
    require(not dst.exists() or dst.read_bytes() == body, "refuse to change " + name)
    dst.write_bytes(body)
    h = digest(body)
    print(name, len(body), h, flush=True)
    if check:
        require((HERE / name).read_bytes() == body, "rerun differs: " + name)
    return h


def previous(files, fetch):
    """Recompute the original masks and recover only their matching data reports."""
    original = prior.audit()
    raw = tree(prior.EVIDENCE, fetch)
    require(digest(raw["manifest.json"]) == prior.MANIFEST, "manifest changed")
    committed = json.loads(raw["manifest.json"])
    for k, v in committed["files"].items():
        require(digest(raw[k]) == v, "corrupt data evidence")
    masks = {}
    groups, pins = common.census(files, masks)
    require(formatted(groups) == raw["audit/classes.json"], "incompatible data classes")
    timing = {}
    for m, ds in pins.items():
        record = original["layouts"][m]
        require(digest(formatted(ds)) == record["paths_sha256"], "changed data paths")
        timing[m] = prior.compare_reports(m, record, ds, raw)
    return groups, pins, masks, timing


def queries(files, pins, sta, jobs):
    data = {}
    timing = {}
    for mode in common.MODES:
        batch, links = common.queries(pins[mode])
        probes, bodies = run_batch(ROOT / mode, sta, files[mode], batch, jobs)
        require(batch.keys() == probes.keys() == bodies.keys(), "missing report")
        view = {}
        for k, desc in pins[mode].items():
            view[k] = {}
            for c, tag in links[k].items():
                r = probes[tag]
                if r["status"] == "exact":
                    value = prior.pin_lead(bodies[tag], desc)
                    require(value == r["required_fs"], "lead mismatch")
                    view[k][c] = value
        timing[mode] = view
        data[mode] = {"measurements": probes, "reports": bodies, "paths": pins[mode]}
        print(
            mode,
            "reference statuses",
            Counter(r["status"] for r in probes.values()),
            flush=True,
        )
    return data, timing


def ceilings(refs, pins, timing):
    out = {}
    for m, keys in refs.items():
        limits = {}
        high = {}
        for c in CORNERS:
            if not all(c in timing[m][k] for k in keys):
                return None
            limits[c] = max(timing[m][k][c] for k in keys)
            high[c] = max(fs(pins[m][k]["timing"][c]["lead_ps"][1]) for k in keys)
        out[m] = {"conditional": limits, "sdf_upper": high}
    return out


def metrics(mode, keys, pins, values, ceiling):
    diffs = []
    overhead = []
    for c in CORNERS:
        a, b, x, y = [values[k][c] for k in keys]
        diffs.extend([x - a, y - b])
        overhead.append(min(a, b, x, y) - ceiling["conditional"][c])
    floor, pair = margins(
        [(None, pins[k]["timing"]) for k in keys], ceiling["sdf_upper"], True
    )
    p = mode + "_"
    return {
        p + "direct": min(diffs),
        p + "challenger": -max(diffs),
        p + "control": min(overhead),
        p + "sdf_direct": pair[0],
        p + "sdf_challenger": pair[1],
        p + "sdf_control": floor,
    }


def intersect(previous_data, blocks, limits):
    groups, pins, masks, values = previous_data
    rows = []
    mapping = {}
    for g in groups:
        arm, bit = g["arm"], g["bit"]
        for item in g["classes"]:
            target = masks[arm, bit, item["word"]]
            credited = 0
            for (mask, refs), ceiling in zip(blocks, limits, strict=True):
                subset = mask & target
                if not subset or ceiling is None:
                    continue
                require(not credited & subset, "duplicate timed reference")
                credited |= subset
                word = common.first(subset)
                row = {
                    "arm": arm,
                    "bit": bit,
                    "word": word,
                    "words": subset.bit_count(),
                    "sha256": common.fingerprint(subset),
                    "exact": True,
                }
                for mode in common.MODES:
                    row.update(
                        metrics(
                            mode, item[mode], pins[mode], values[mode], ceiling[mode]
                        )
                    )
                rows.append(row)
                mapping[arm, bit, word] = (item, refs)
    return sorted(rows, key=lambda r: (r["arm"], r["bit"], r["word"])), mapping


def winners(rows, mapping, data, refs, files):
    previous_summary = prior.audit()
    selected = {m: {} for m in common.MODES}
    output = {}
    for arm in ARMS:
        subset = [r for r in rows if r["arm"] == arm]
        joint = select(subset)
        sdf = select(subset, "sdf_")
        pair = select(subset, with_control=False)
        original = previous_summary["results"][arm]
        unresolved = original["joint_score"]["exact_words"] - joint["exact_words"]
        if not unresolved:
            require(
                all(
                    pair[k] == original["without_controls"][k]
                    for k in ("exact_words", "positive_words", "clears_words")
                )
                and pair["best"]["margin_fs"]
                == original["without_controls"]["best"]["margin_fs"],
                "data-only scores changed",
            )
        output[arm] = {
            "joint_score": joint,
            "sdf": sdf,
            "without_controls": pair,
            "classes": len(subset),
            "unresolved": unresolved,
            "static_best_fs": original["joint_score"]["best"]["margin_fs"],
        }
        choice = joint["best"]
        print(arm, choice, "unresolved", unresolved, flush=True)
        if choice:
            bit = choice["target"]
            item, code = mapping[arm, bit, choice["word"]]
            for mode in common.MODES:
                selected[mode][arm] = {
                    "selected": {
                        "target": bit,
                        "stimulus": choice["input_bytes"],
                        "changing_input": 0,
                        "paths": [data[mode][k] for k in item[mode]],
                        "control_paths": [refs[mode][k] for k in code[mode]],
                    }
                }
    gates = {}
    for mode, selection in selected.items():
        if selection:
            first = next(iter(selection.values()))["selected"]
            changed = first["control_paths"][0]["capture_d"]
            gates[mode] = simulate(
                "lead",
                {"comparisons": selection},
                files[mode][1],
                ROOT / mode / "gates",
                false_pin=changed,
            )
    return output, gates


def run(args):
    OUT.mkdir(parents=True, exist_ok=True)
    files = common.inputs(args.fetch)
    blocks, refs = controls(files)
    prev = previous(files, args.fetch)
    data, timing = queries(files, refs, args.sta.resolve(), args.jobs)
    raw_hash = write("references.json", formatted(data), args.check)
    limits = [ceilings(ids, refs, timing) for _, ids in blocks]
    rows, lookup = intersect(prev, blocks, limits)
    stream = io.StringIO()
    w = csv.DictWriter(
        stream, fieldnames=prior.BASE + prior.FIELDS, lineterminator="\n"
    )
    w.writeheader()
    w.writerows(rows)
    score_hash = write("scores.csv", stream.getvalue().encode(), args.check)
    results, gates = winners(rows, lookup, prev[1], refs, files)
    record = {
        "schema": "sv-fixed-references-v1",
        "evidence": "post_transfer_asic_models",
        "physical": False,
        "prospective": False,
        "authorized": False,
        "plan_sha256": PLAN,
        "original_manifest": prior.MANIFEST,
        "references_sha256": raw_hash,
        "scores_sha256": score_hash,
        "threshold_fs": 50_000,
        "unchanged_transfer_successes": 0,
        "groups": descriptors(blocks),
        "ceilings_fs": limits,
        "original_controls_fs": {m: prior.controls(m)[0] for m in common.MODES},
        "results": results,
        "gates": gates,
    }
    write("summary.json", formatted(record), args.check)
    if any(d["unresolved"] for d in results.values()):
        print("Unresolved choices. Withhold the full optimum.", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--check", action="store_true")
    p.add_argument("--sta", type=Path, required=True)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
    run(p.parse_args())
