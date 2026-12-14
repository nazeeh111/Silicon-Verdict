"""Replay both extraction records and, optionally, every capacitor token."""

import argparse
import json
import re
from collections import Counter
from fractions import Fraction as F

from asic.accumulator.study import unpack
from manufacturing.extraction import full
from manufacturing.records import REPOSITORY, digest, formatted, require, tree
from scripts.archive_run import CAPS_FILES

from . import check, extract

REV = "67afca02057702ac73926844f0c98565e29e0f55"
PINS = {
    "first": (
        "49392707775",
        "f6726d0e67f243a115afdf748662456601681dab",
        "077b5f969b071f5e584f8cd829fcf17cd88c95d35730741861355e102616e1a7",
    ),
    "repeat": (
        "49392714789",
        "2322d61630b60b4dd8af2ad463a3c10955324a95",
        "b014dbe574a8de81b1804b5b920ca96d830a181ad33086a8c22aef982f229936",
    ),
}
GDS = {
    "bare": "e0691cd9a831be11bd075a31639eb30a46030c3805c74fdc591254149e937914",
    "filler": "86f6ab3e33cd588cedb66ca19e5c52ecb5f8dfa496c5ec7434e6882c51a6954f",
    "drawing": "29dec0e1afddbf0654512761a6bf8f8916e298266a0140dd6cb4fab54344d8a9",
}
TERMS = {"m2fill": 1997, "m3fill": 1961, "m4fill": 1588, "m5fill": 428}


def amount_ff(token):
    """Read a single SPICE token as an exact rational number of fF."""
    require(isinstance(token, str) and token, "missing value")
    if token[-1].isalpha():
        suffix = token[-1].casefold()
        powers = {"a": -3, "f": 0, "p": 3, "n": 6, "u": 9, "m": 12}
        require(suffix in powers, "unsupported scale")
        power = powers[suffix]
        token = token[:-1]
    else:
        power = 15
    require(
        re.fullmatch(
            r"[+-]?(?:[0-9]{1,32}(?:\.[0-9]{0,32})?|\.[0-9]{1,32})(?:[eE][+-]?[0-9]{1,2})?",
            token,
        ),
        "unexpected SPICE number",
    )
    return F(token) * F(10) ** power


def rows(data):
    terms = []
    suffixes = Counter()
    for i, s in enumerate(data):
        parts = s.split()
        require(
            len(parts) in (4, 6)
            and parts[0] == "C" + str(i)
            and parts[4:] in ([], [";", "**FLOATING"]),
            "instance or comment",
        )
        terms.append(" ".join(parts[1:]))
        suffixes[bool(parts[4:])] += 1
    return sorted(terms), suffixes[True]


def verify_view(buf, row):
    src = json.loads(buf)
    require(src["sha256"] == row["rows_sha256"], "changed capacitor source")
    text = unpack(src)
    items, n = rows(text)
    del text
    terms, values = full.verify(formatted(items), row)
    total = sum(amount_ff(k) * v for k, v in values.items())
    require([total.numerator, total.denominator] == row["sum_ff"], "capacitance sum")
    return (terms, values), n


def compare(a, b):
    same = drop = add = 0
    for item in a.keys() | b.keys():
        x, y = a[item], b[item]
        d = x - y
        same += min(x, y)
        if d > 0:
            drop += d
        else:
            add -= d
    return {"common": same, "added": add, "removed": drop, "same": drop == add == 0}


def count(doc, files):
    base = None
    marked = {}
    for kind in extract.NAMES:
        table, n = verify_view(files["audit/" + kind + ".json"], doc["profiles"][kind])
        marked[kind] = n
        if base is None:
            base = table
        else:
            delta = {
                k: compare(*v)
                for k, v in zip(
                    ("terms", "values"), zip(base, table, strict=True), strict=True
                )
            }
            require(
                delta == doc["comparison"][kind], "independent multiset disagreement"
            )
        del table
    print("Recounted every capacitor. FLOATING annotations", marked, flush=True)
    return marked


def summary(doc):
    rows = doc["profiles"]
    change = doc["comparison"]
    require(
        formatted(doc)
        == formatted({**extract.record(), "profiles": rows, "comparison": change})
        and set(rows) == set(extract.NAMES)
        and set(change) == {"filler", "drawing"},
        "scope",
    )
    for k, row in rows.items():
        n = row["capacitors"]
        require(
            row["gds"] == GDS[k]
            and n == sum(row["signs"].values()) > 0
            and row["elements"] == {"C": n, "X": 54278}
            and row["mos_count"] == 0
            and set(row["signs"]) == {"positive", "zero"}
            and row["node_types"] == (TERMS if k == "filler" else {})
            and row["fill_terms"]
            == ({"zero": sum(TERMS.values())} if k == "filler" else {})
            and len(row["diagnostic_lines"]) == row["diagnostic_messages"] == 6
            and row["diagnostic_lines"] == rows["bare"]["diagnostic_lines"]
            and F(*row["sum_ff"]) > 0
            and row["ext_counts"]["node"] == (11482 if k == "bare" else 17456),
            "different counts or messages",
        )
        if k != "bare":
            require(set(change[k]) == {"terms", "values"}, "wrong comparisons")
            for score in change[k].values():
                require(
                    score["common"] + score["added"] == n
                    and score["same"] is False
                    and score["common"] + score["removed"] == rows["bare"]["capacitors"]
                    and min(score["common"], score["added"], score["removed"]) > 0,
                    "inconsistent counts",
                )


def load(label, raw, fetch):
    run, sha, pin = PINS[label]
    info = check.document(extract.REPORTS / (label + "-receipt.json"), pin)
    roster = info["files"]
    (artifact,) = info["artifacts"]
    require(
        info["head_sha"] == REV
        and info["run_attempt"] == 1
        and info["html_url"] == REPOSITORY + "/actions/runs/" + run
        and info["path"] == ".github/workflows/outline-pex.yml"
        and info["conclusion"] == "success"
        and roster.keys() == CAPS_FILES
        and artifact["name"] == "audit-outline-pex-" + REV
        and artifact["selected"] == 4,
        "unregistered extraction",
    )
    table = check.document(
        extract.REPORTS / (label + "-response.json"), roster["audit/response.json"]
    )
    summary(table)
    if raw or fetch:
        files = tree(sha, fetch)
        require(
            files.pop("README.md")
            and digest(files.pop("manifest.json")) == pin
            and {k: digest(v) for k, v in files.items()} == roster,
            "wrong archive",
        )
        count(table, files)
    return table


def normalized(table):
    # Only the number and order of intermediate EXT capacitor entries can vary.
    out = json.loads(formatted(table))
    for record in out["profiles"].values():
        record.pop("extraction_sha256")
        record["ext_counts"].pop("cap")
    return out


def replay(raw=False, fetch=False):
    require(
        digest((check.stage.ROOT / "capacitance.md").read_bytes()) == extract.PLAN,
        "protocol changed",
    )
    if raw or fetch:
        require(
            {k: digest(v) for k, v in extract.inputs(fetch).items()} == GDS,
            "different stream",
        )
    else:
        require(check.construction()["strict_construction"], "ineligible stream")
    a, b = [load(k, raw, fetch) for k in PINS]
    require(normalized(a) == normalized(b), "non-repeating final extraction")
    for key, q in a["profiles"].items():
        print(
            key,
            q["capacitors"],
            float(F(*q["sum_ff"])),
            "fF printed",
            "EXT cap counts",
            *[d["profiles"][key]["ext_counts"]["cap"] for d in (a, b)],
        )
    print(a["comparison"])
    print("Both outputs repeat. Diagnostic only. HOLD.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    options = cli.parse_args()
    replay(options.raw, options.fetch)
