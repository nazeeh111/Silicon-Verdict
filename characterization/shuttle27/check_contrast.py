"""Reconstruct every tracked EXT tuple and independently count the differences."""

import argparse
import json
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction

from asic.recurrence import archives
from manufacturing import dsp_pex
from manufacturing.extraction import repeat
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from . import check_process, contrast, process

SOURCE = "913521a1b232c0cb49a91411d686c818e39e622d"
PIN = "a9e059a0bec49841484f354f04fb3b2fba1a021d79cf65dbe8d81f5d9c8e1dad"
HERE = check_process.HERE
SUMMARY = HERE / "contrast.json"


def observed(patches, first, second):
    """Compare sparse multiplicity changes independently of the generating reader.

    A common anchor cancels. Signed rows contribute with multiplicity to
    unordered endpoint pairs. Use exact rational sums even for exponent text.
    """
    a, b = patches
    signed = Counter(a)
    signed.subtract(b)
    terms = [0, 0]
    other = [0, 0]
    signs = [Counter(), Counter()]
    sums = defaultdict(Fraction)
    peak = Fraction(0)
    for key, delta in signed.items():
        if delta == 0:
            continue
        i = int(delta < 0)
        n = abs(delta)
        if key.startswith("cap "):
            _, left, right, text = key.split()
            value = Fraction(text)
            sums[tuple(sorted((left, right)))] += delta * value
            peak = max(peak, abs(value))
            terms[i] += n
            signs[i][
                "zero" if value == 0 else "positive" if value > 0 else "negative"
            ] += n
        else:
            other[i] += n
    result = {
        "signs": list(map(dict, signs)),
        "touched_pairs": len(sums),
        "changed_sums": sum(x != 0 for x in sums.values()),
    }
    for name, tally in (("caps", terms), ("other", other)):
        common = []
        for doc, only in zip((first, second), tally, strict=True):
            counts = doc["ext_counts"]
            count = (
                counts["cap"]
                if name == "caps"
                else sum(counts.values()) - counts["cap"]
            )
            common.append(count - only)
        require(
            common[0] == common[1] and common[0] >= 0, "inconsistent row difference"
        )
        result[name] = [tally[0], common[0], tally[1]]
    return result, peak


def rebuild(files, kind, study):
    """Decode the sorted base, then apply each patch to that base exactly once."""

    def read(label):
        return dsp_pex.unpack(
            json.loads(files[contrast.PREFIX + kind + "-" + label + ".json"])
        )

    base = read("base")
    changes = read("edits")
    require(base == sorted(base) and len(changes) == 3, "anchor or edit count")
    values = Counter(base)
    patches = []
    del base
    exported = {}
    for row, delta in zip(
        study["readings"], [{"add": [], "drop": []}, *changes], strict=True
    ):
        require(
            set(delta) == {"drop", "add"}
            and all(isinstance(x, list) and x == sorted(x) for x in delta.values()),
            "delta structure",
        )
        before = Counter(delta["drop"])
        after = Counter(delta["add"])
        require(
            not before.keys() & after.keys() and before <= values,
            "cancelled or missing term",
        )
        delta_counts = Counter(after)
        delta_counts.subtract(before)
        patches.append(delta_counts)
        updated = values.copy()
        updated.update(delta_counts)
        require(
            all(n >= 0 and s.startswith(repeat.TYPES) for s, n in updated.items()),
            "invalid EXT record",
        )
        terms = sorted(updated.elements())
        require(
            digest(formatted(terms)) == row["extraction_sha256"]
            and dict(Counter(s.split(" ", 1)[0] for s in terms)) == row["ext_counts"],
            "mismatched intermediate rows",
        )
        del terms, updated
        text = row["text_sha256"]
        subset = process.fields(
            row,
            (
                "spice_cap_sha256",
                "capacitors",
                "signs",
                "elements",
                "values_sha256",
                "sample_values",
            ),
        )
        if text in exported:
            require(exported[text] == subset, "same output with incompatible inventory")
        else:
            raw = files[contrast.PREFIX + "spice-" + text + ".json"]
            extract.read_text(raw, row)
            exported[text] = subset
    for i, j in contrast.PAIRS:
        a, b = study["readings"][i], study["readings"][j]
        stats, peak = observed((patches[i], patches[j]), a, b)
        actual = study["pairs"][str(i) + str(j)].copy()
        require(
            Fraction(actual.pop("max_abs_printed")) == peak and actual == stats,
            "independent EXT comparison",
        )


def analyze(label, group, previous, current):
    require(
        set(group)
        == {
            "pairs",
            "readings",
            "distance",
            "unique_ext",
            "unique_spice",
            "unique_terms",
        }
        and len(group["readings"]) == 4,
        "repeat block",
    )
    rows = group["readings"]
    for symbol, field in (
        ("ext", "extraction_sha256"),
        ("spice", "text_sha256"),
        ("terms", "spice_cap_sha256"),
    ):
        require(
            group["unique_" + symbol] == len({v[field] for v in rows}), "unique hashes"
        )
    require(
        all(
            row["gds"] == previous["gds"] == current["gds"] and row["capacitors"] > 0
            for row in rows
        ),
        "different inputs",
    )
    within = []
    across = []
    changed_sums = []
    changed_non_cap = 0
    peak = Decimal(0)
    for i, j in contrast.PAIRS:
        pair = group["pairs"][str(i) + str(j)]
        old, common, new = pair["caps"]
        for side, n in ((i, old), (j, new)):
            require(common + n == rows[side]["ext_counts"]["cap"], "cap census")
        require(
            0 <= pair["changed_sums"] <= pair["touched_pairs"] <= old + new,
            "pair census",
        )
        changed_sums.append(pair["changed_sums"])
        peak = max(peak, Decimal(pair["max_abs_printed"]))
        changed_non_cap += pair["other"][0] + pair["other"][2]
        target = within if label[i] == label[j] else across
        target.append(old + new)
    gap = Fraction(sum(across) - 2 * sum(within), 4)
    require(
        len(within) == 2
        and len(across) == 4
        and group["distance"] == contrast.distance(label, group["pairs"])
        and Fraction(group["distance"]["across_minus_within"]) == gap,
        "inconsistent contrast",
    )
    return {
        "order": label,
        "within": group["distance"]["within"],
        "cross": across,
        "cross_minus_within": str(gap),
        "different_hashes": group["unique_ext"],
        "changed_other_rows": changed_non_cap,
        "different_pair_sums": changed_sums,
        "peak_abs_printed": str(peak),
        "identical_to_prior_files": sum(
            row["text_sha256"] == previous["text_sha256"] == current["text_sha256"]
            for row in rows
        ),
        "same_terms_as_prior": sum(
            row["spice_cap_sha256"]
            == previous["spice_cap_sha256"]
            == current["spice_cap_sha256"]
            for row in rows
        ),
    }


def one(mode, raw=False, fetch=False):
    folder = HERE / mode
    data, receipt = archives.read(
        contrast.STAGE, ["study.json"], prefix=contrast.PREFIX, root=folder
    )
    report = data["study.json"]
    meta = receipt["manifest"]
    _, _, streams, older = process.inputs(mode)
    require(
        meta["head_sha"] == SOURCE
        and set(report["blocks"]) == set(contrast.KINDS)
        and report == {**contrast.header(mode, streams), "blocks": report["blocks"]},
        "different study",
    )
    fingerprints = {
        r["text_sha256"]
        for group in report["blocks"].values()
        for r in group["readings"]
    }
    basic = {k + "-" + n for k in contrast.KINDS for n in ("base", "edits")}
    want = basic | {"study"} | {"spice-" + h for h in fingerprints}
    require(
        set(meta["files"]) == {contrast.PREFIX + name + ".json" for name in want},
        "raw file inventory",
    )
    current = json.loads((folder / "comparison.json").read_bytes())["networks"]
    files = archives.raw(receipt, contrast.STAGE, fetch) if raw or fetch else None
    scores = {}
    for k in contrast.KINDS:
        b = report["blocks"][k]
        scores[k] = analyze(report["order"][k], b, older["pex"][k], current[k])
        if files is not None:
            print("Recovering", mode, k, flush=True)
            rebuild(files, k, b)
    return {
        "receipt": digest(formatted(receipt)),
        "run": receipt["pin"]["run"],
        "archive": receipt["pin"]["commit"],
        "blocks": scores,
    }


def audit(raw=False, fetch=False, record=False):
    parent = check_process.audit()
    groups = {m: one(m, raw, fetch) for m in process.LAYOUTS}
    require(len({row["run"] for row in groups.values()}) == 2, "repeated run")
    blocks = [b for g in groups.values() for b in g["blocks"].values()]
    doc = {
        "schema": "sv-ext-check-1",
        "plan": contrast.PLAN,
        "parent": digest(formatted(parent)),
        "source": SOURCE,
        "groups": groups,
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "runs": 4 * len(blocks),
        "different_within": sum(n != 0 for b in blocks for n in b["within"].values()),
        "different_across": sum(n != 0 for b in blocks for n in b["cross"]),
        **{
            key: sum(b[key] for b in blocks)
            for key in (
                "changed_other_rows",
                "identical_to_prior_files",
                "same_terms_as_prior",
            )
        },
    }
    buf = formatted(doc)
    if record:
        require(PIN is None and (raw or fetch), "first record requires raw inputs")
        with SUMMARY.open("xb") as file:
            file.write(buf)
    else:
        require(digest(buf) == PIN, "record lock")
    require(SUMMARY.read_bytes() == buf, "repeat summary changed")
    print("CONTRAST", digest(buf), {k: v for k, v in doc.items() if type(v) is int})
    return doc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("raw", "fetch", "record"):
        parser.add_argument("--" + flag, action="store_true")
    args = parser.parse_args()
    audit(args.raw, args.fetch, args.record)
