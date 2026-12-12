"""Compute the post-transfer envelope over common choices on two known layouts."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path

from characterization.paired.replay import evaluate, simulate
from characterization.paired.search import margins
from characterization.toggle.audit import archive
from characterization.toggle.frame import OUT
from characterization.toggle.run import run_batch
from manufacturing.comparison import ARMS, CORNERS, fs
from manufacturing.records import digest, formatted, require, tree

from .census import BASE, HERE, MODES, PLAN, census, counts, inputs, queries

LIMIT = 50_000
DIRECTIONS = ("direct", "challenger")
EVIDENCE = BASE / "evidence"


def write(name, content):
    dest = EVIDENCE / name
    require(
        not dest.exists() or dest.read_bytes() == content,
        "use an empty evidence directory for a different run",
    )
    dest.write_bytes(content)
    return digest(content)


def emit_reports(mode, reports):
    part = {}
    size = 0
    hashes = {}
    for key, raw in sorted(reports.items()):
        if part and size + len(raw) > 12_000_000:
            name = f"{mode}-reports-{len(hashes):03d}.json"
            hashes[name] = write(name, formatted(part))
            size = 0
            part = {}
        part[key] = raw
        size += len(raw)
    if part:
        name = f"{mode}-reports-{len(hashes):03d}.json"
        hashes[name] = write(name, formatted(part))
    return hashes


def measurements(mode, files, pins, sta, fetch, jobs):
    """Reuse a published result only after binding the entire input and pin chain."""
    batch, links = queries(pins)
    pointer = json.loads((OUT / "builds.json").read_bytes())[mode]
    earlier = archive(mode, tree(pointer["timing_tree"], fetch))
    impl = earlier["implementation"]
    require(
        impl["netlist"] == digest(files[1])
        and impl["sdc_sha256"] == digest(files[2])
        and impl["spef_sha256"] == digest(files[3]),
        "different query inputs",
    )
    reports = {}
    paths = {}
    fresh = {}
    for k, (pin, script) in batch.items():
        require(k == digest(script.encode()), "case ID")
        if k not in earlier["reports"]:
            fresh[k] = (pin, script)
            continue
        body = earlier["reports"][k]
        row = {**evaluate("lead", pin, body), "report_sha256": digest(body.encode())}
        require(
            row == earlier["paths"][k] and row["status"] == "exact",
            "earlier pin mismatch",
        )
        paths[k] = row
        reports[k] = body
    print(mode, "reused", len(paths), "remaining queries", len(fresh), flush=True)
    if fresh:
        require(sta is not None, "a pinned OpenSTA executable is needed")
        result, raw = run_batch(BASE / mode, sta, files, fresh, jobs)
        paths.update(result)
        reports.update(raw)
    require(batch.keys() == reports.keys() == paths.keys(), "incomplete timing")
    controls = {c: fs(impl["timing"][c]["select"]["control_ps"]) for c in CORNERS}
    receipt = {
        "gds_sha256": impl["gds_sha256"],
        "netlist": impl["netlist"],
        "control_fs": controls,
        "requests": len(batch),
        "new": len(fresh),
        "outcomes": dict(Counter(r["status"] for r in paths.values())),
        "reports": emit_reports(mode, reports),
        "paths_sha256": write(mode + "-paths.json", formatted(pins)),
        "measurements_sha256": write(mode + "-measurements.json", formatted(paths)),
    }
    return receipt, links, paths


def metrics(keys, links, paths, controls, pins):
    direct = []
    slack = []
    for c in CORNERS:
        values = [paths[links[k][c]] for k in keys]
        if any(r["status"] != "exact" for r in values):
            return None
        a, b, x, y = [r["required_fs"] for r in values]
        direct.extend((x - a, y - b))
        slack.extend(t - controls[c] for t in (a, b, x, y))
    sdf_ctrl, sdf_pair = margins(
        [(None, pins[k]["timing"]) for k in keys], controls, True
    )
    return {
        "pair": [min(direct), -max(direct)],
        "control": min(slack),
        "sdf_control": sdf_ctrl,
        "sdf_pair": sdf_pair,
    }


def grade(pair, control):
    """Each direction must be fixed across both layouts and all six views."""
    return [min(margin, control) for margin in pair]


def rows_for(group, pins, delays):
    for choice in group["classes"]:
        row = {k: group[k] for k in ("arm", "bit")}
        row.update({k: choice[k] for k in ("word", "words", "sha256")})
        terms = {}
        for mode in MODES:
            receipt, links, paths = delays[mode]
            values = metrics(
                choice[mode], links, paths, receipt["control_fs"], pins[mode]
            )
            if values is None:
                break
            terms[mode] = values
        row["exact"] = len(terms) == len(MODES)
        for mode in MODES:
            for model in ("", "sdf_"):
                for j, who in enumerate(DIRECTIONS):
                    row[mode + "_" + model + who] = (
                        terms[mode][model + "pair"][j] if row["exact"] else None
                    )
                row[mode + "_" + model + "control"] = (
                    terms[mode][model + "control"] if row["exact"] else None
                )
        yield row, choice


def select(rows, model="", with_control=True):
    best = None
    valid = Counter({"positive_words": 0, "clears_words": 0, "exact_words": 0})
    for row in rows:
        if not row["exact"]:
            continue
        valid["exact_words"] += row["words"]
        ratings = []
        for who in DIRECTIONS:
            terms = {}
            for mode in MODES:
                terms[mode + "_pair"] = row[mode + "_" + model + who]
                if with_control:
                    terms[mode + "_control"] = row[mode + "_" + model + "control"]
            objective = min(terms.values())
            ratings.append(objective)
            key = (-objective, who != "direct", row["bit"], row["word"])
            if best is None or key < best[0]:
                a, b = row["word"] % 256, row["word"] // 256
                best = (
                    key,
                    {
                        "word": row["word"],
                        "input_bytes": [a, b, a ^ 1, b],
                        "target": row["bit"],
                        "direction": who,
                        "limiting": [
                            name for name, value in terms.items() if value == objective
                        ],
                        "terms_fs": terms,
                        "margin_fs": objective,
                        "clears_25ps": objective > LIMIT,
                        "mask_sha256": row["sha256"],
                    },
                )
        valid["positive_words"] += row["words"] * (max(ratings) > 0)
        valid["clears_words"] += row["words"] * (max(ratings) > LIMIT)
    return {**valid, "best": None if best is None else best[1]}


def original_check(arm, rows):
    prior = {}
    for mode in MODES:
        previous = json.loads((OUT / mode / "selection.json").read_bytes())[
            "comparisons"
        ][arm]["selected"]
        prior[mode] = previous
    x = prior["area"]
    word = x["stimulus"][0] + 256 * x["stimulus"][1]
    address = (word, x["target"])
    # The original is the least word in its AREA 0 class. If still eligible,
    # it must be the least element of its refined intersection too.
    matches = [r for r in rows if (r["word"], r["bit"]) == address]
    require(
        len(matches) == int(prior["delay"] is not None), "old class presence changed"
    )
    if not matches:
        return None
    row = matches[0]
    require(row["exact"], "lost previous timing result")
    for mode, v in prior.items():
        require(
            (
                row[mode + "_" + x["direction"]],
                row[mode + "_control"],
                row[mode + "_sdf_" + x["direction"]],
                row[mode + "_sdf_control"],
            )
            == (
                v["gap_fs"],
                v["control_gap_fs"],
                v["sdf_pair_fs"],
                v["sdf_control_fs"],
            ),
            "old choice changed",
        )
    return min(row[m + "_" + w] for m in MODES for w in (x["direction"], "control"))


def report(files, groups, pins, delays):
    records = [pair for g in groups for pair in rows_for(g, pins, delays)]
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(records[0][0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(row for row, _ in records)
    result = {
        "schema": "sv-common-choice-v1",
        "evidence": "post_transfer_asic_models",
        "prospective": False,
        "physical": False,
        "authorization": False,
        "unchanged_transfer_successes": 0,
        "plan_sha256": PLAN,
        "threshold_fs": LIMIT,
        "population": counts(groups, pins),
        "classes_sha256": write("classes.json", formatted(groups)),
        "scores_sha256": write("scores.csv", stream.getvalue().encode()),
        "layouts": {m: delays[m][0] for m in MODES},
        "results": {},
    }
    replay = {mode: {"comparisons": {}} for mode in MODES}
    for arm in ARMS:
        subset = [row for row, _ in records if row["arm"] == arm]
        primary = select(subset)
        old_score = original_check(arm, subset)
        overview = result["population"][arm]
        unknown = overview["joint"] - primary["exact_words"]
        result["results"][arm] = {
            "joint_score": primary,
            "without_controls": select(subset, with_control=False),
            "sdf": select(subset, "sdf_"),
            "unresolved": unknown,
            "frozen_score_fs_if_available": old_score,
        }
        chosen = primary["best"]
        print(arm, chosen, "unresolved", unknown, flush=True)
        if chosen:
            (group,) = [
                c
                for row, c in records
                if row["arm"] == arm
                and row["sha256"] == chosen["mask_sha256"]
                and row["bit"] == chosen["target"]
                and row["word"] == chosen["word"]
            ]
            for mode in MODES:
                saved = {
                    "stimulus": chosen["input_bytes"],
                    "changing_input": 0,
                    "target": chosen["target"],
                    "paths": [pins[mode][k] for k in group[mode]],
                }
                replay[mode]["comparisons"][arm] = {"selected": saved}
    result["gates"] = {}
    for mode, d in replay.items():
        if d["comparisons"]:
            result["gates"][mode] = simulate(
                "lead", d, files[mode][1], BASE / mode / "gates"
            )
    write("summary.json", formatted(result))
    return result


def run(args):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    files = inputs(args.fetch)
    groups, pins = census(files)
    counts(groups, pins)
    evaluated = {}
    for mode in MODES:
        evaluated[mode] = measurements(
            mode,
            files[mode],
            pins[mode],
            args.sta.resolve() if args.sta else None,
            args.fetch,
            args.jobs,
        )
    record = report(files, groups, pins, evaluated)
    for name in ("scores.csv", "summary.json"):
        data = (EVIDENCE / name).read_bytes()
        print(name, len(data), digest(data), flush=True)
        if args.check:
            require((HERE / name).read_bytes() == data, "replay changed " + name)
    require(
        all(d["unresolved"] == 0 for d in record["results"].values()),
        "unresolved reports. Retain unknown mass and do not assert an exhaustive optimum",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--check", action="store_true")
    p.add_argument("--sta", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
    run(p.parse_args())
