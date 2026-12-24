"""Detectability after the initial healthy transcript. Freeze follow-up probes."""

import argparse
import json
from functools import cache
from hashlib import sha256
from pathlib import Path

from ....check import MODES, formatted, need, sha
from .. import controller, lower
from . import model, record, synthesis

HERE = Path(__file__).resolve().parent
FIRST = (79, 57, 107, 28)
PLAN = "c18ebbe6d4ff9a17fdfde884b1746fcafd1d0deade50f43bbef5201bc3334e5f"
REVISION = "3d1a83db362839a96ac4f896069c15d50f098cb5"
OUTPUT = HERE / "guard-forecasts.json"


def read(mode, folder):
    """Reconstruct the ten fields in recorded order from the new archive."""
    info = json.loads((folder / "index.json").read_bytes())
    raw = (folder / "columns.bin.gz").read_bytes()
    need(
        sha(raw) == info["gzip"]
        and info["mode"] == mode
        and info["logic"] == model.LOGIC[mode],
        "records",
    )
    from .columns import archive

    cols = archive.expand(raw, info["columns"])
    rows = []
    inventory = model.population(len(info["sites"]))
    for (a, b), (j, k, *ids) in zip(inventory, info["rows"], strict=True):
        need(
            (a, b) == (j, k)
            and len(ids) == 10
            and all(0 <= i < len(cols) for i in ids),
            "order",
        )
        rows.append(((a, b), tuple(cols[i] for i in ids)))
    return rows


def at(row, x):
    return bytes(col[x] for col in row)


def history(row):
    return tuple(at(row, x) for x in FIRST)


def identify(rows):
    reference = rows[0][1]
    clean = history(reference)
    aliases = []
    tests = []
    distinguish = []
    for pair, row in rows[1:]:
        if row[:8] == reference[:8]:
            aliases.append(list(pair))
            continue
        given = history(row)
        if all(
            healthy[:8] == observed[:8]
            for healthy, observed in zip(clean, given, strict=True)
        ):
            difference = bytes(
                int(a[:8] != a[8:]) for a in zip(*reference[:8], *row[:8], strict=True)
            )
            need(
                any(difference) and not any(difference[x] for x in FIRST),
                "distinguishability",
            )
            tests.append(
                {
                    "pair": list(pair),
                    "echoes_match": given == clean,
                    "separating_inputs": sum(difference),
                    "first_difference": difference.index(1),
                    "difference": sha(difference),
                }
            )
            distinguish.append(difference)
    return {"challengers": tests, "healthy_aliases": aliases}, distinguish


def minimum(masks, spent=FIRST):
    # Each input represents exactly the labels it would expose. A second
    # address with identical coverage cannot improve a one-hit solution.
    if not masks:
        return {"minimum": 0, "witness": [], "successful_singles": 0, "patterns": 0}
    full = (1 << len(masks)) - 1
    success = 0
    earliest = {}
    good = sha256()
    for x, bits in enumerate(zip(*masks, strict=True)):
        if x in spent:
            continue
        value = sum(b << i for i, b in enumerate(bits))
        if value:
            earliest.setdefault(value, x)
            if value == full:
                success += 1
                good.update(x.to_bytes(2, "little"))
    choices = [
        [(key, x) for key, x in earliest.items() if key & (1 << i)]
        for i in range(len(masks))
    ]
    need(all(choices), "unobservable challenger")

    @cache
    def cover(active):
        if not active:
            return ()
        next_steps = min(
            (v for i, v in enumerate(choices) if active & (1 << i)), key=len
        )
        options = (tuple(sorted((x, *cover(active & ~mask)))) for mask, x in next_steps)
        return min(options, key=lambda row: (len(row), row))

    result = (earliest[full],) if success else cover(full)
    need(
        len(set(result)) == len(result)
        and all(any(d[x] for x in result) for d in masks),
        "incomplete supplement",
    )
    return {
        "minimum": len(result),
        "witness": list(result),
        "successful_singles": success,
        "ordered_little_endian_uint16": good.hexdigest(),
        "patterns": len(earliest),
    }


def original():
    summary = {}
    for mode in MODES:
        rows = lower.columns(mode)
        target = history(rows[0])
        same = [i for i, v in enumerate(rows) if i != 42 and history(v) == target]
        need(
            same == [i for i, v in enumerate(rows) if i != 42 and rows[0] == v],
            "original false clear",
        )
        summary[mode] = len(same)
    return summary


def generate():
    need(sha((HERE / "guard-plan.md").read_bytes()) == PLAN, "registered scope")
    tables = {}
    masks = []
    by_mode = {}
    for mode in MODES:
        raw = read(mode, record.BASE / mode)
        by_mode[mode], incidence = identify(raw)
        tables[mode] = dict(raw)
        masks += incidence
    best = minimum(masks)
    questions = [*FIRST, *best["witness"]]
    for mode in MODES:
        selection = [[0, 0]] + [t["pair"] for t in by_mode[mode]["challengers"]]
        by_mode[mode]["panel"] = [
            {
                "pair": pair,
                "predictions": [
                    at(tables[mode][tuple(pair)], x).hex() for x in questions
                ],
            }
            for pair in selection
        ]
        for row in by_mode[mode]["panel"][1:]:
            need(
                any(
                    k[:16] != q[:16]
                    for k, q in zip(
                        row["predictions"][4:],
                        by_mode[mode]["panel"][0]["predictions"][4:],
                        strict=True,
                    )
                ),
                "unresolved challenge",
            )
    lib = controller.Library()
    s = lib.session("joint")
    for x in FIRST:
        need(s.query() == x, "policy drift")
        s.consume(x, at(lib.classes[0], x))
    need(s.decided, "not a terminal")
    return formatted(
        {
            "images": by_mode,
            "initial_good_class_sizes": original(),
            "supplement": best,
            "questions": questions,
            "contract": PLAN,
            "registered": REVISION,
            "decision": "HOLD",
            "approved": False,
            "physical": False,
        }
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    blob = generate()
    if args.record:
        synthesis.put(HERE, OUTPUT.name, blob)
    need(OUTPUT.read_bytes() == blob, "forecast changed")
    report = json.loads(blob)
    for label, values in report["images"].items():
        print(
            label,
            len(values["healthy_aliases"]),
            "aliases",
            len(values["challengers"]),
            "challengers",
            sum(t["echoes_match"] for t in values["challengers"]),
            "also match echoes",
        )
    print(report["supplement"])
    print("Forecast", sha(blob))
