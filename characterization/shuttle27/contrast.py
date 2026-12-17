"""Repeat Magic on the two pinned PDKs, keeping the raw intermediate multisets."""

import argparse
from collections import Counter
from decimal import Inexact, localcontext
from fractions import Fraction
from itertools import combinations
from pathlib import Path

from manufacturing import dsp_pex
from manufacturing.extraction import probe, repeat
from manufacturing.records import digest, formatted, require

from . import process, technology
from .inputs import BASE, HERE

PLAN = "8131e77d5ac3c583b325dee61bfb3ee910354e265fc623c916ddc20efdb454a0"
STAGE = "process-extraction"
PREFIX = "audit/carrier27/contrast/reports/"
OUT = BASE / "contrast" / "reports"
KINDS = ("bare", "filler", "drawing")
PAIRS = list(combinations(range(4), 2))


def order(mode, kind):
    require(mode in process.LAYOUTS and kind in KINDS, "unregistered layout")
    return "ABBA" if (mode == "four") != (kind == "filler") else "BAAB"


def header(mode, streams):
    require(digest((HERE / "contrast.md").read_bytes()) == PLAN, "changed repeat plan")
    return {
        "schema": "sv-carrier-extraction-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "plan": PLAN,
        "technology": technology.PIN,
        "pdks": dict(zip("AB", technology.REVISIONS, strict=True)),
        "mode": mode,
        "gds": {k: digest(streams[k]) for k in KINDS},
        "magic": probe.MAGIC,
        "procedure": digest((probe.HERE / "probe.tcl").read_bytes()),
        "order": {k: order(mode, k) for k in KINDS},
    }


def patch(first, later):
    """Lossless multiset delta with no cancelling terms."""
    return {
        "drop": sorted((first - later).elements()),
        "add": sorted((later - first).elements()),
    }


def restore(base, item):
    require(
        set(item) == {"drop", "add"}
        and all(isinstance(x, list) and x == sorted(x) for x in item.values()),
        "malformed delta",
    )
    drops, additions = Counter(item["drop"]), Counter(item["add"])
    require(drops <= base and not (drops & additions), "overdraw or redundant edit")
    result = base.copy()
    result.subtract(drops)
    for k in drops:
        if not result[k]:
            del result[k]
    result.update(additions)
    return result


def distance(label, pairs):
    require(
        label in ("ABBA", "BAAB") and set(pairs) == {str(i) + str(j) for i, j in PAIRS},
        "incomplete order",
    )
    within = {}
    cross = []
    for i, j in PAIRS:
        old, _, new = pairs[str(i) + str(j)]["caps"]
        if label[i] == label[j]:
            within[label[i]] = old + new
        else:
            cross.append(old + new)
    difference = Fraction(sum(cross), 4) - Fraction(sum(within.values()), 2)
    return {"within": within, "across": cross, "across_minus_within": str(difference)}


def contrast(label, readings, multisets):
    require(len(readings) == len(multisets) == 4, "incomplete extraction")
    with localcontext() as ctx:
        ctx.prec = 80
        ctx.traps[Inexact] = True
        pairs = {
            str(i) + str(j): repeat.differences(multisets[i], multisets[j])
            for i, j in PAIRS
        }
    return {
        "pairs": pairs,
        "distance": distance(label, pairs),
        "unique_ext": len({r["extraction_sha256"] for r in readings}),
        "unique_spice": len({r["text_sha256"] for r in readings}),
        "unique_terms": len({r["spice_cap_sha256"] for r in readings}),
    }


def block(mode, kind, data, rc):
    readings = []
    multisets = []
    label = order(mode, kind)
    store = OUT.parent / "spice"
    store.mkdir(exist_ok=True)
    for step, key in enumerate(label):
        name = f"block-{kind}-{step}"
        print("EXTRACT", mode, kind, step, key, flush=True)
        _, row, values = dsp_pex.extract(name, data, rc[key], store)
        del values
        readings.append(row)
        multisets.append(repeat.read(dsp_pex.TARGET / name, row))
        body = (store / (name + ".json")).read_bytes()
        out = OUT / ("spice-" + row["text_sha256"] + ".json")
        if out.exists():
            require(out.read_bytes() == body, "inconsistent export")
        else:
            out.write_bytes(body)
    anchor = sorted(multisets[0].elements())
    (OUT / (kind + "-base.json")).write_bytes(formatted(dsp_pex.pack(anchor)))
    changes = [patch(multisets[0], x) for x in multisets[1:]]
    require(
        all(
            restore(multisets[0], d) == m
            for d, m in zip(changes, multisets[1:], strict=True)
        ),
        "delta encoding error",
    )
    (OUT / (kind + "-edits.json")).write_bytes(formatted(dsp_pex.pack(changes)))
    result = contrast(label, readings, multisets)
    print("BLOCK", mode, kind, result["distance"], result["unique_spice"], flush=True)
    return {"readings": readings, **result}


def perform(mode):
    _, _, streams, _ = process.inputs(mode)
    base, carrier = Path("build/ihp"), Path("build/pdk27")
    _, _, _, second = process.tools(base, carrier, Path("build/tool"))
    first = probe.setup(base)
    rc = {"A": first, "B": second}
    require(first != second, "PDKs aliased")
    OUT.mkdir(parents=True, exist_ok=False)
    doc = header(mode, streams)
    doc["blocks"] = {k: block(mode, k, streams[k], rc) for k in KINDS}
    (OUT / "study.json").write_bytes(formatted(doc))
    print("STUDY", mode, digest(formatted(doc)), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=process.LAYOUTS)
    perform(cli.parse_args().mode)
