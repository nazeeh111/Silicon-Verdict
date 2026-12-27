"""Replay individual EXT rows and exported SPICE terms for the via enclosure study."""

import argparse
import json
from collections import Counter
from fractions import Fraction
from itertools import combinations

from asic.recurrence import archives
from characterization.shuttle27 import check_contrast, contrast
from manufacturing.extraction import full
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require, tree

from . import paired, verify

ROOT = verify.DATA / "repeat"
SOURCE = "8559678d9f656b5d37665782a1e63a7a8fe5acc0"
PIN = {
    "run": "52095109061",
    "commit": "a1ba1aaebcc2b916afa206c68a785b5832009ed0",
    "manifest_sha256": "15b1c8d9601829042716b41d6c370de0cc23b13e2ccbb7b8d8ca47e129cd2bb1",
}
PAIRS = tuple(combinations(range(4), 2))
RATES = {"": 15, "m": 12, "u": 9, "n": 6, "p": 3, "f": 0, "a": -3}
DELTA = {"bare": "2.19985", "filled": "2.02548"}


def total(terms):
    """Count values from term strings and resolve decimal units exactly."""
    counts = Counter()
    for row, n in terms.items():
        require(type(n) is int and n > 0, "invalid number of terms")
        counts[row.split()[2]] += n
    amount = Fraction(0)
    for t, n in counts.items():
        m = full.NUMBER.fullmatch(t)
        require(m is not None, "unknown capacitor value")
        amount += n * Fraction(m[1]) * Fraction(10) ** RATES[t[m.end(1) :].lower()]
    return amount


def exports(files, readings, info):
    """Independently recover edit counts by computing multiset intersections."""
    seen = {}
    order = []
    for i, row in enumerate(readings):
        h = row["text_sha256"]
        if h not in seen:
            blob = files[contrast.PREFIX + "spice-" + h + ".json"]
            terms = extract.read_text(blob, row)[0]
            seen[h] = terms, total(terms)
        terms, s = seen[h]
        require(Fraction(info["printed_fF"][i]) == s, "printed sum")
        order.append(terms)
    for i, j in PAIRS:
        a, b = order[i], order[j]
        shared = sum(min(n, b[k]) for k, n in a.items())
        require(
            info["terms"][f"{i}{j}"] == [a.total() - shared, b.total() - shared],
            "term edits",
        )


def compare(left, right, p, edits, diff):
    """Pair distances retain multiplicities and count changed values twice."""
    x, y = edits
    for name in ("caps", "other"):
        before, common, after = p[name]
        require(
            all(type(n) is int and n >= 0 for n in (before, common, after)),
            "negative edits",
        )
        for row, n in ((left, before), (right, after)):
            counts = row["ext_counts"]
            size = (
                counts["cap"]
                if name == "caps"
                else sum(counts.values()) - counts["cap"]
            )
            require(size == n + common, "intermediate inventory")
    ext = p["caps"][0] + p["caps"][2]
    other = p["other"][0] + p["other"][2]
    text = left["text_sha256"] == right["text_sha256"]
    require(
        0 <= p["changed_sums"] <= p["touched_pairs"] <= ext
        and (ext + other == 0)
        == (left["extraction_sha256"] == right["extraction_sha256"])
        and type(x) is type(y) is int
        and 0 <= x <= left["capacitors"]
        and 0 <= y <= right["capacitors"]
        and left["capacitors"] - x == right["capacitors"] - y
        and (x + y == 0) == (left["spice_cap_sha256"] == right["spice_cap_sha256"])
        and (not text or x + y == 0)
        and (x + y > 0 or diff == 0),
        "contradictory comparison",
    )
    return {
        "ext": ext,
        "other": other,
        "changed_endpoint_sums": p["changed_sums"],
        "terms": x + y,
        "same_spice": text,
        "delta_fF": str(diff),
    }


def summarize(kind, block, refs):
    seq = paired.SEQUENCES[kind]
    g, c = block["intermediate"], block["export"]
    rows = g["readings"]
    labels = {f"{i}{j}" for i, j in PAIRS}
    sums = list(map(Fraction, c["printed_fF"]))
    require(
        len(rows) == len(sums) == 4 and set(c["terms"]) == set(g["pairs"]) == labels,
        "incomplete sequence",
    )
    for name, field in (
        ("ext", "extraction_sha256"),
        ("spice", "text_sha256"),
        ("terms", "spice_cap_sha256"),
    ):
        require(
            g["unique_" + name] == len({r[field] for r in rows}), "unique digest count"
        )
    vs_prior = []
    for symbol, row in zip(seq, rows, strict=True):
        ref = refs[symbol]
        require(
            row["gds"] == ref["gds"] and row["capacitors"] == row["elements"]["C"] > 0,
            "wrong geometry or inventory",
        )
        vs_prior.append(
            {
                part: row[field] == ref[field]
                for part, field in (
                    ("text", "text_sha256"),
                    ("terms", "spice_cap_sha256"),
                )
            }
        )
    pairs = {}
    within, between = [], []
    for i, j in PAIRS:
        key = f"{i}{j}"
        same = seq[i] == seq[j]
        (within if same else between).append(key)
        delta = sums[j] - sums[i]
        if seq[i] == "B" and not same:
            delta = -delta
        pairs[key] = compare(rows[i], rows[j], g["pairs"][key], c["terms"][key], delta)
    require(g["distance"] == contrast.distance(seq, g["pairs"]), "wrong EXT distance")
    a = max(pairs[k]["ext"] for k in within)
    b = min(pairs[k]["ext"] for k in between)
    predictions = {
        "intermediate_repeat_changed": all(
            pairs[k]["ext"] + pairs[k]["other"] > 0 for k in within
        ),
        "export_repeat": all(
            pairs[k]["same_spice"] and not pairs[k]["terms"] for k in within
        ),
        "prior": all(all(s.values()) for s in vs_prior),
        "separation": b > a,
        "different_export_terms": all(pairs[k]["terms"] > 0 for k in between),
        "delta": all(
            Fraction(pairs[k]["delta_fF"]) == Fraction(DELTA[kind]) for k in between
        ),
    }
    return {
        "sequence": seq,
        "vs_prior": vs_prior,
        "within": within,
        "between": between,
        "pairs": pairs,
        "max_within": a,
        "min_between": b,
        "gap": b - a,
        "predictions": predictions,
    }


def scope(receipt):
    m = archives.check(receipt, contrast.STAGE)
    require(
        receipt["pin"] == PIN
        and digest(formatted(m)) == PIN["manifest_sha256"]
        and m["head_sha"] == SOURCE,
        "unregistered repeat",
    )
    return m


def check(doc, receipt, raw=None):
    m = scope(receipt)
    blocks = doc["blocks"]
    require(
        doc == {**paired.header(), "blocks": blocks}
        and set(blocks) == set(paired.SEQUENCES),
        "sequence or release",
    )
    files = {"study.json"}
    summary = {}
    refs = paired.references()
    for k, block in blocks.items():
        for suffix in ("base", "edits"):
            files.add(k + "-" + suffix + ".json")
        g = block["intermediate"]
        files.update("spice-" + row["text_sha256"] + ".json" for row in g["readings"])
        summary[k] = summarize(k, block, refs[k])
        if raw is not None:
            check_contrast.rebuild(raw, k, g)
            exports(raw, g["readings"], block["export"])
            print("Raw intermediate and SPICE inventories verified", k, flush=True)
    require(
        set(m["files"]) == {contrast.PREFIX + k for k in files}
        and m["files"][contrast.PREFIX + "study.json"] == digest(formatted(doc)),
        "missing or extra data",
    )
    return {
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "study": digest(formatted(doc)),
        "blocks": summary,
    }


def read():
    items, receipt = archives.read(
        contrast.STAGE, ["study.json"], root=ROOT, prefix=contrast.PREFIX
    )
    scope(receipt)
    return items["study.json"], receipt


def run(fetch=False, raw=False, record=False):
    path = ROOT / "analysis.json"
    if record:
        require(not ROOT.exists(), "existing study")
        if fetch:
            tree(PIN["commit"], True)
        receipt, files = archives.seal(PIN["run"], PIN["commit"], contrast.STAGE)
        doc = json.loads(files[contrast.PREFIX + "study.json"])
        report = check(doc, receipt, files)
        archives.retain(
            receipt,
            contrast.STAGE,
            files,
            ["study.json"],
            root=ROOT,
            prefix=contrast.PREFIX,
        )
        with path.open("xb") as out:
            out.write(formatted(report))
    doc, receipt = read()
    raw_files = (
        archives.raw(receipt, contrast.STAGE, fetch)
        if (raw or fetch) and not record
        else None
    )
    report = check(doc, receipt, raw_files)
    require(path.read_bytes() == formatted(report), "different replay")
    for k, v in report["blocks"].items():
        print(
            k,
            v["sequence"],
            v["max_within"],
            v["min_between"],
            v["gap"],
            v["predictions"],
        )
    print("Verified", report["study"], report["decision"])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    run(**vars(parser.parse_args()))
