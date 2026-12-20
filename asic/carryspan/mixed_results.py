"""Cross-check the mixed schedules against actual pin activity and bank bytes."""

import argparse
import gzip
import json
import re
from collections import Counter

from asic.recurrence import archives
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import assay, hybrid, outcome, stimulus, verify_mixed

RUN = "50624434658"
SOURCE = "88386eb422ac4738f5dafa22bffb564fc573fbf5"
ROOT = hybrid.ROOT
ARCHIVE = "97191a667b852fad22c029df61689eb4ded4aae4"
META = "c0a2def75697b9202cb712d91501f34f7f685b4f97abda76325eb40a0ba5854f"
JOB = "feedback-carry-hybrid"


def read(layouts, record=False, raw=False, fetch=False):
    receipt = ROOT / "receipt.json"
    if record:
        pin, objects = archives.seal(RUN, ARCHIVE, JOB)
    else:
        pin = json.loads(receipt.read_bytes())
        if raw or fetch:
            objects = archives.raw(pin, JOB, fetch)
    m = archives.check(pin, JOB)
    files = {
        mode + "-" + suffix + ".json"
        for mode in layouts
        for suffix in ("banks", "checks")
    }
    require(
        pin["pin"] == {"run": RUN, "commit": ARCHIVE, "manifest_sha256": META}
        and m["head_sha"] == SOURCE
        and set(m["files"]) == {assay.PREFIX + k for k in files},
        "mixed simulation source",
    )
    if record:
        if not receipt.exists():
            with receipt.open("xb") as f:
                f.write(formatted(pin))
        require(receipt.read_bytes() == formatted(pin), "published receipt changed")
    result = {}
    for key in sorted(files):
        name = assay.PREFIX + key
        p = ROOT / (key + ".gz")
        if record and not p.exists():
            with p.open("xb") as f:
                f.write(gzip.compress(objects[name], compresslevel=6, mtime=0))
        payload = gzip.decompress(p.read_bytes())
        require(digest(payload) == m["files"][name], "different replay")
        if record or fetch or raw:
            require(objects[name] == payload, "remote difference")
        result[key] = json.loads(payload)
    return result


def score_rows(rows, commands, requirements):
    tally = Counter()
    operands = commands["broadcast"]["q"] + commands["private"]["q"]
    for j, (item, (length, mask)) in enumerate(zip(rows, requirements, strict=True)):
        require(
            len(item) == 4
            and all(re.fullmatch(r"0|[1-9a-f][0-9a-f]*", s) for s in item),
            "bitset encoding",
        )
        predicted, direction, strict, masked = (int(s, 16) for s in item)
        require(
            max(predicted, direction, strict, masked) < 1 << len(operands)
            and strict & masked == strict
            and masked & direction == masked,
            "certificate order",
        )
        require(length == j % 32 + 1 and commands["a"] == 0, "stimulus bit")
        side = (mask >> (length - 1)) ^ commands["initial_carry"]
        actual = 0
        for k, bank in enumerate(operands):
            q = bank[j // 32]
            pre = q + commands["initial_carry"]
            post = q + 1 - commands["initial_carry"]
            if ((pre >> (length - 1)) & 1) == side and (
                (post >> (length - 1)) & 1
            ) != side:
                actual |= 1 << k
        require(actual == predicted and actual, "different endpoint coverage")
        tally.update(
            {
                "pairs": 1,
                "expected_hits": predicted.bit_count(),
                "lost_hits": (actual & ~masked).bit_count(),
                "extra_hits": (masked & ~actual).bit_count(),
                "no_strict": int(not strict),
                "no_direction": int(not direction),
                "no_cofactor": int(not masked),
            }
        )
    return dict(tally)


def evaluate(mode, item, doc, baseline, pins, outputs, lock, refs):
    require(
        item["electrical_exclusion"] is doc["electrical_exception"]
        and set(pins["results"]) == set(CORNERS),
        "electrical or corner mismatch",
    )
    require(
        {k: v for k, v in pins.items() if k != "results"}
        == {
            "mode": mode,
            "schema": "sv-signed-mixed-paths-1",
            "physical": False,
            "approved": False,
            "electrical_exception": doc["electrical_exception"],
            "gate": doc["net_sha256"],
            "schedule": lock,
        },
        "unverified condition",
    )
    report = outcome.banks(mode, item, doc, outputs, lock=lock)
    report.update(
        {"electrical_exclusion": doc["electrical_exception"], "group": item["group"]}
    )
    scores = {}
    costs = {}
    for sign, commands in item["signs"].items():
        analysis = item["analysis"][sign]
        costs[sign] = {
            "mixed": analysis["mixed_cost"],
            "best_pure": analysis["pure_cost"],
            "only_broadcast": analysis["frontier"][0]["cost"] * 2,
            "only_private": analysis["frontier"][-1]["cost"] * 2,
            "trials": analysis["trials"],
            "ties": int(analysis["mixed_cost"] == analysis["pure_cost"]),
        }
        for corner, obs in pins["results"].items():
            require(
                obs["source"] == refs[assay.PREFIX + mode + "-" + corner + ".json"]
                and set(obs["signs"]) == {"rise", "fall"},
                "raw timing input",
            )
            scores[sign + "-" + corner] = score_rows(
                obs["signs"][sign], commands, baseline["signs"][sign]["classes"][corner]
            )
    require(
        len(scores) == 6
        and report["transactions"] == 2 * sum(d["trials"] for d in costs.values()),
        "incomplete transaction count",
    )
    return {**report, "costs": costs, "scores": scores}


def total(block):
    aggregate = Counter()
    for row in block:
        for v in [
            *row["costs"].values(),
            *row["scores"].values(),
            {k: row[k] for k in ("transactions", "bytes_per_build")},
        ]:
            for k, x in v.items():
                aggregate[k] += x
    return dict(aggregate)


def check(record=False, raw=False, fetch=False):
    verify_mixed.check()
    layouts = json.loads(hybrid.OUTPUT.read_bytes())["layouts"]
    data = read(layouts, record, raw, fetch)
    controls = stimulus.trials()
    results = {}
    for mode, recording in layouts.items():
        group = recording["group"]
        results[mode] = evaluate(
            mode,
            recording,
            outcome.chip(group, mode),
            controls[mode],
            data[mode + "-checks.json"],
            data[mode + "-banks.json"],
            verify_mixed.MIXED,
            outcome.paths_digest(group),
        )
    report = {
        "schema": "sv-mixed-clock-tally-1",
        "experiment": ARCHIVE,
        "layout_status": "HOLD",
        "physical": False,
        "approved": False,
        "prospective": False,
        "layouts": results,
        "all": total(results.values()),
        "no_fanout_fault": total(
            v for v in results.values() if not v["electrical_exclusion"]
        ),
    }
    out = ROOT / "score.json"
    if record:
        with out.open("xb") as f:
            f.write(formatted(report))
    require(out.read_bytes() == formatted(report), "summary drift")
    print("All layouts", report["all"])
    print("No fanout fault", report["no_fanout_fault"])
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    check(**vars(cli.parse_args()))
