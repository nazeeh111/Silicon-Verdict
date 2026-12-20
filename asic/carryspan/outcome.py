"""Check the withheld signed-input forecasts and the full readout simulation."""

import argparse
import gzip
import json
import re
from collections import Counter
from pathlib import Path

from asic.carryline import delivery as first
from asic.carryline import repaired
from asic.carryline import stage as wide
from asic.recurrence import archives
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import assay, cover, schedule, scheduled, sidecheck, stage, stimulus

PINS = {
    "feedback-carry-probes": [
        "50605137318",
        "fd1c31ac3549ff2d2afcec48e2c0018f5ce76380",
        "418192bb9fc74988baa9c0fa031b94069951cddb87ce4714c73e5fbdf7f4b858",
    ],
    "carry-banks": [
        "50605159288",
        "0960e2837fff76ed7008eee62faf280fb63b5ca4",
        "e427744bd3048e5e49ec242d697ae332edd4a7197a00213aa208207387299695",
    ],
    "feedback-side-replay": [
        "50605188453",
        "098170582df029c684884b25161ccb6b81287459",
        "28cfb4002fb51937d4434a947be64bab4461f9cb032ef757306c1d2a2e5aad57",
    ],
}
SOURCE = "10d32dbb9a7f94ff28b02f0260ab022a5d034cfd"
LOCK = "7a0d2011405a67de5f3ab404c476f5c7c35fd61c"
OBS = schedule.ROOT / "observed"
NAMES = tuple(PINS)


def read(job, record=False, fetch=False, raw=False):
    run, sha, h = PINS[job]
    target = OBS / (job + ".json")
    if record:
        pin, data = archives.seal(run, sha, job)
    else:
        pin = json.loads(target.read_bytes())
    meta = archives.check(pin, job)
    expect = {"commit": sha, "run": run, "manifest_sha256": h}
    require(pin["pin"] == expect and meta["head_sha"] == SOURCE, "wrong source run")
    if (fetch or raw) and not record:
        data = archives.raw(pin, job, fetch)
    if record:
        OBS.mkdir(exist_ok=True, parents=True)
        if target.exists():
            require(target.read_bytes() == formatted(pin), "receipt mismatch")
        else:
            with target.open("xb") as f:
                f.write(formatted(pin))
    reports = {}
    for full, expected in meta["files"].items():
        key = full.removeprefix(assay.PREFIX)
        require(full != key and re.fullmatch("[a-z0-9-]+\\.json", key), "report name")
        if key == "support.json":
            body = (sidecheck.ROOT / key).read_bytes()
        else:
            dest = OBS / (key + ".gz")
            if record and not dest.exists():
                with dest.open("xb") as f:
                    f.write(gzip.compress(data[full], compresslevel=6, mtime=0))
            body = gzip.decompress(dest.read_bytes())
        require(digest(body) == expected, "different result " + key)
        if raw or record or fetch:
            require(body == data[full], "raw replay")
        reports[key] = json.loads(body)
    return reports


def chip(group, mode):
    if group == "original":
        folder = first.RECORDS
    elif group == "span":
        return assay.document(group, mode)
    else:
        folder = repaired.RECORDS
    return json.loads((folder / (mode + ".json")).read_bytes())


def paths_digest(group):
    if group == "original":
        folder = first.RECORDS / "timing"
        name = "feedback-carryline"
    elif group == "seven":
        folder = schedule.ROOT
        name = schedule.JOB
    else:
        folder = assay.ROOT
        name = "feedback-carry-" + group
    published = json.loads((folder / (name + ".json")).read_bytes())
    return archives.check(published, name)["files"]


def banks(mode, item, doc, loaded, *, lock=stimulus.LOCK):
    key = "carryflipsquare" if "flip" in mode else "carrysquare"
    if item["group"] == "joint":
        from asic.carryjoint import stage as joint

        rtl = joint.rtl(mode)
    else:
        rtl = stage.rtl(mode) if item["group"] == "span" else wide.rtl(key)
    contents, expected = scheduled.pattern(item)
    require(
        loaded
        == {
            "schema": "sv-carry-scheduled-gates-1",
            "mode": mode,
            "scheduled": lock,
            "logic": digest(rtl.encode()),
            "routed": doc["net_sha256"],
            "test": digest((stage.HERE / "scheduled.sv").read_bytes()),
            "commands": digest(contents),
            "electrical_exception": item["electrical_exclusion"],
            "physical": False,
            "approved": False,
            "alias_replies": expected,
            "routed_replies": expected,
        },
        "missing or different bank response",
    )
    return {
        "transactions": len(expected),
        "bytes_per_build": sum(len(b) // 2 for _, b in expected),
    }


def space(column, table):
    parts = column["rows"]
    require(len(parts) == len(table) == 256, "withheld width")
    score = Counter()
    for j, entry in enumerate(parts):
        a, b, z = (
            sidecheck.cardinality(entry[k]) for k in ("arithmetic", "bypass", "paired")
        )
        for x, y, w in zip(a, b, z, strict=True):
            require(
                max(0, x + y - sidecheck.TOTAL) <= w <= min(x, y),
                "invalid set intersection",
            )
        n = table[j][0]
        ideal = 1 << (64 - n)
        require(n == j % 32 + 1 and a[0] <= ideal, "wrong arithmetic population")
        exact = (
            z[0] == z[2] == a[0] == a[2] == ideal and b[0] == b[2] == sidecheck.TOTAL
        )
        require(entry["equal"] is exact, "wrong signed population decision")
        score["cases"] += 1
        score["matched"] += int(exact)
        score["missing_strict"] += int(z[1] == 0)
        score["missing_masked"] += int(z[2] == 0)
        if j % 32 == 31:
            score["high_missing_strict"] += int(z[1] == 0)
            score["high_missing_masked"] += int(z[2] == 0)
    joint = sidecheck.cardinality(column["bit31"])
    if score["matched"] == len(parts):
        agree = len({value for bits, value in table if bits == 32}) == 1
        require(joint[2] == (2**32 if agree else 0), "incorrect joint count")
    score["groups"] += 1
    score["high_broadcast"] += int(joint[2] > 0)
    return score


def replay(records, plan, sign, corner, counts):
    rules = plan["classes"][corner]
    lists = [plan[k]["q"] for k in stimulus.POLICIES]
    expected = sum(map(len, lists))
    require(len(records) == len(rules), "partial replay")
    for j, values in enumerate(records):
        require(
            len(values) == 4
            and all(re.fullmatch("0|[1-9a-f][0-9a-f]*", s) for s in values),
            "bitset",
        )
        predicted, d, s, m = (int(h, 16) for h in values)
        require(
            max(predicted, d, s, m) < 1 << expected and s & m == s and m & d == m,
            "mask order",
        )
        offset = 0
        for policy, rows in zip(stimulus.POLICIES, lists, strict=True):
            tally = counts[policy]
            selected = ((1 << len(rows)) - 1) << offset
            # Independent signed integer addition. Do not call the optimizer.
            hits = 0
            carry = cover.SIGNS[sign]
            for k, q in enumerate(rows):
                base = plan["a"] + q[j // 32]
                bit = j % 32
                before = ((base + carry) >> bit) & 1
                after = ((base + 1 - carry) >> bit) & 1
                target = (rules[j][1] >> bit) ^ carry
                if before == target and before != after:
                    hits |= 1 << (k + offset)
            require(hits and predicted & selected == hits, "schedule or integer result")
            tally["pairs"] += 1
            tally["predicted_hits"] += hits.bit_count()
            tally["missed_hits"] += (hits & ~m).bit_count()
            tally["extra_hits"] += (m & selected & ~hits).bit_count()
            tally["uncovered_strict"] += int(not s & selected)
            tally["uncovered_masked"] += int(not m & selected)
            tally["uncovered_direction"] += int(not d & selected)
            offset += len(rows)


def evaluate(paths, gates, local=None):
    data = stimulus.trials()
    require(
        set(paths) == {m + "-" + c + "-replay.json" for m in data for c in CORNERS}
        and set(gates) == {m + "-banks.json" for m in data},
        "missing layout",
    )
    report = {}
    for mode, item in data.items():
        group = item["group"]
        refs = paths_digest(group)
        doc = chip(group, mode)
        row = banks(mode, item, doc, gates[mode + "-banks.json"])
        row.update(group=group, electrical_exclusion=item["electrical_exclusion"])
        counts = {k: Counter() for k in stimulus.POLICIES}
        exact = Counter()
        row["panel_misses"] = sum(
            k["missed"]["extended"] for k in item["counts"].values()
        )
        row["predicted_conflicts"] = sum(
            len(k["two_masks"]) for k in item["counts"].values()
        )
        for c in CORNERS:
            key = mode + "-" + c
            obs = paths[key + "-replay.json"]
            meta = {k: v for k, v in obs.items() if k != "results"}
            require(
                meta
                == {
                    "schema": "sv-signed-input-test-1",
                    "mode": mode,
                    "corner": c,
                    "net": doc["net_sha256"],
                    "physical": False,
                    "approved": False,
                    "schedule": stimulus.LOCK,
                    "data": refs[assay.PREFIX + key + ".json"],
                    "electrical_exception": row["electrical_exclusion"],
                }
                and set(obs["results"]) == set(cover.SIGNS),
                "wrong replay inputs",
            )
            if local is not None and group == "seven":
                require(
                    (local / (key + "-replay.json")).read_bytes() == formatted(obs),
                    "held-out host comparison",
                )
            for sign, sample in obs["results"].items():
                plan = item["signs"][sign]
                replay(sample["scheduled"], plan, sign, c, counts)
                if group == "seven":
                    exact.update(space(sample["broadcast_space"], plan["classes"][c]))
                else:
                    require(set(sample) == {"scheduled"}, "scope")
        for k, v in counts.items():
            v["trials"] = sum(s[k]["count"] for s in item["signs"].values())
        require(
            row["transactions"] == 2 * sum(v["trials"] for v in counts.values()),
            "write count",
        )
        row["controls"] = counts
        if exact:
            row["withheld"] = exact
        report[mode] = row
        print(
            mode,
            row["transactions"],
            "transactions",
            counts["broadcast"]["uncovered_masked"],
            counts["private"]["uncovered_masked"],
            "uncovered",
            dict(exact),
            flush=True,
        )
    hold = [r for r in report.values() if r["group"] == "seven"]
    aggregate = sum((v["withheld"] for v in hold), Counter())
    require(len(hold) == 2 and aggregate["cases"] == 3072, "holdout")
    tests = {
        "exact": aggregate["matched"] == 3072,
        "strict_gap_both": all(r["withheld"]["missing_strict"] for r in hold),
        "conflicting_high": aggregate["high_broadcast"] < 12,
        "panel_incomplete": all(v["panel_misses"] for v in hold),
        "trial_bound": all(
            0 < obs["private"] <= obs["broadcast"] <= 33
            for m in data.values()
            if m["group"] == "seven"
            for obs in m["counts"].values()
        ),
    }
    print(tests)
    return {
        "schema": "sv-carry-cover-result-1",
        "source": SOURCE,
        "schedule": stimulus.LOCK,
        "layout_status": "HOLD",
        "lock_commit": LOCK,
        "layouts": report,
        "forecast": tests,
        "withheld": dict(aggregate),
        "physical": False,
        "approved": False,
    }


def check(record=False, raw=False, fetch=False, local=None):
    entries = [read(key, record, fetch, raw) for key in NAMES]
    require(set(entries[2]) == {"support.json"}, "missing independent score")
    result = evaluate(*entries[:2], local)
    path = schedule.ROOT / "result.json"
    if record:
        require(local is not None, "compare both machines")
        with path.open("xb") as out:
            out.write(formatted(result))
    require(path.read_bytes() == formatted(result), "summary mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--local", type=Path)
    check(**vars(parser.parse_args()))
