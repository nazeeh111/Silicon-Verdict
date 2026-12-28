"""Register-by-register support, paired decisions and independent verification."""

import argparse
import csv
import io
import json
import zlib
from collections import Counter
from fractions import Fraction
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import design, population
from . import direction_audit as audit
from . import direction_stats as stats
from . import directional as d
from . import pin_logic as logic
from .pin_sample import stimuli

NUMBERS = (
    "total",
    "fixed",
    "fixed_visible",
    "rankable",
    "new_visible",
    "changed",
    "opposite",
    "strict",
    "tie",
    "old_sum",
    "sum",
    "loss_sum",
    "original",
    "original_fixed",
    "joint",
    "original_sum",
    "expanded_sum",
    "original_opposite",
    "original_strict",
)
SLOT_HEADER = [
    "layout",
    "corner",
    "carry",
    "lane",
    "bit",
    "initial",
    "period_fs",
    *logic.LEVELS,
    *["sample_" + key for key in logic.LEVELS],
]
CLASS_HEADER = [
    "layout",
    "corner",
    "carry",
    "k",
    "prior_gap_fs",
    "endpoint_gap_fs",
    "screen",
    *NUMBERS,
]
BASE = d.HOME / "population.json"


def fraction(a, b):
    return str(Fraction(a, b)) if b else None


def summarize(totals):
    full = totals["total"]
    ranked = totals["rankable"]
    keep = totals["joint"]
    require(
        totals["fixed"] == ranked - totals["changed"]
        and 0 <= keep <= totals["original_fixed"] <= totals["original"] <= full
        and keep <= totals["fixed"] <= ranked <= full
        and 0 <= totals["original_strict"] <= totals["original_opposite"] <= keep
        and 0 <= totals["strict"] <= totals["opposite"] <= totals["changed"]
        and totals["fixed_visible"] <= totals["fixed"]
        and totals["new_visible"] <= ranked,
        "population ordering",
    )
    return {
        "counts": {
            n: str(totals[n]) for n in NUMBERS if not n.endswith("_sum") and n != "sum"
        },
        "fixed_fraction": fraction(totals["fixed"], full),
        "rankable_fraction": fraction(ranked, full),
        "endpoint_on_rankable_fs": fraction(totals["old_sum"], ranked),
        "mean_gap_fs": fraction(totals["sum"], ranked),
        "mean_excess_fs": fraction(totals["loss_sum"], ranked),
        "prior_on_joint_fs": fraction(totals["original_sum"], keep),
        "expanded_on_joint_fs": fraction(totals["expanded_sum"], keep),
        "strict_on_joint": fraction(totals["original_strict"], keep),
    }


def matching_paths(control, split):
    """Do not transfer a Boolean certificate to a distinct path of equal duration."""
    audit.verify(control, split)
    require(
        all(split[k] == v for k, v in control.items()),
        "held direction time or path changed",
    )


def bind_paths(doc, t, streams):
    control, split = {}, {}
    for c, launch in enumerate(d.SIGNS):
        for lane in (0, 1):
            base = f"lane_{lane}_{launch}"
            control.update(audit.parse(streams[base + ".json"], doc, c, lane, None))
            for e, end in enumerate(d.SIGNS):
                split.update(
                    audit.parse(streams[base + "_" + end + ".json"], doc, c, lane, e)
                )
    matching_paths(control, split)
    require(
        {k: v[:4] for k, v in control.items()} == audit.original()[doc["mode"], t],
        "original comparison mismatch",
    )


def view(mode, t, reference):
    doc, net = logic.graph(mode)
    tool, suites = audit.load(mode, t)
    require(
        tool == audit.TOOL and all(suites[0] == suites[m] for m in (1, 2, 3)),
        "changed arithmetic controls",
    )
    bind_paths(doc, t, suites[0])
    instances = []
    results = []
    examples = {}
    choice = reference["unconditional_gap_fs"]
    for c in (0, 1):
        paths, cells, why = logic.one_direction(mode, t, doc, net, suites[0], c, choice)
        instances.extend(paths)
        results.extend(cells)
        if why:
            examples[str(c)] = why
    require(len(instances) == 256 and len(results) == 264, "incomplete logic view")
    screens = {}
    for i, name in enumerate(logic.LEVELS):
        count = Counter()
        old = Counter()
        added = Counter()
        for _, _, prior, _, level, metrics in results:
            if level == name:
                count.update(metrics)
                (added if prior == "" else old).update(metrics)
        require(
            count["total"] == population.TOTAL
            and old["total"] == int(reference["groups"]["old"]["weight"]),
            "eligibility split",
        )
        slots = Counter(
            "full" if r[7 + i] == r[7] else "partial" if r[7 + i] else "empty"
            for r in instances
        )
        screens[name] = {
            "paths": {k: slots[k] for k in ("full", "partial", "empty")},
            "all": summarize(count),
            "old": summarize(old),
            "recovered": summarize(added),
        }
    base = screens["endpoint"]
    require(
        base["all"]["mean_gap_fs"] == reference["groups"]["exact"]["mean_gap_fs"]
        and base["all"]["mean_excess_fs"]
        == reference["groups"]["exact"]["mean_excess_fs"]
        and base["all"]["prior_on_joint_fs"]
        == reference["groups"]["old"]["mean_gap_fs"]
        and base["all"]["expanded_on_joint_fs"]
        == reference["groups"]["same"]["mean_gap_fs"]
        and base["all"]["strict_on_joint"] == reference["strict_fraction_on_old"]
        and base["recovered"]["mean_gap_fs"]
        == reference["groups"]["recovered"]["mean_gap_fs"],
        "previous signed estimates",
    )
    return (
        instances,
        [
            [mode, t, c, k, prior, delta, label, *[v[n] for n in NUMBERS]]
            for c, k, prior, delta, label, v in results
        ],
        {"screens": screens, "exclusions": examples},
    )


def table(header, data):
    buffer = io.StringIO(newline="")
    out = csv.writer(buffer, lineterminator="\n")
    out.writerow(header)
    for row in data:
        require(len(row) == len(header), "column count")
        out.writerow(row)
    return buffer.getvalue().encode("ascii")


def generate(install=None):
    logic.libraries(install)
    prior = json.loads(BASE.read_bytes())
    recomputed, _ = stats.generate()
    require(prior == recomputed, "changed endpoint results")
    slots = []
    cells = []
    cases = {}
    for m in d.LAYOUTS:
        cases[m] = {}
        for t in d.CORNERS:
            paths, classes, result = view(m, t, prior["layouts"][m][t])
            slots.extend(paths)
            cells.extend(classes)
            cases[m][t] = result
            stable = result["screens"]["stable"]
            print(
                m,
                t,
                stable["paths"],
                "fixed",
                stable["all"]["fixed_fraction"],
                "rankable",
                stable["all"]["rankable_fraction"],
                "gap fs",
                stable["all"]["mean_gap_fs"],
                flush=True,
            )
    s = table(SLOT_HEADER, slots)
    c = table(CLASS_HEADER, cells)
    require(
        len(slots) == 3072
        and len(cells) == 3168
        and len({tuple(r[:6]) for r in slots}) == len(slots),
        "full registration",
    )
    tested = {str(k): stimuli(k)[1] for k in (0, 1)}
    require(sum(tested.values()) == 4096, "common panel")
    return (
        {
            "schema": "sv-carry-pin-support-1",
            "plan": logic.PROTOCOL,
            "plan_sha256": logic.PLAN,
            "replies_zip_sha256": audit.ARCHIVE,
            "input_sha256": digest(BASE.read_bytes()),
            "path_rows_sha256": digest(s),
            "class_rows_sha256": digest(c),
            "logic_sha256": d.lib_hash("tt"),
            "population": str(population.TOTAL),
            "sample_per_carry": tested,
            "anchors_per_carry": 99,
            "reference_sha256": digest(population.input_bytes()),
            "layouts": cases,
            "evidence": "settled_boolean_support_on_extracted_paths",
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        },
        s,
        c,
    )


def check(record=False, install=None):
    meta, s, c = generate(install)
    root = logic.HOME
    if record:
        design.write(
            root,
            {
                "support.json": formatted(meta),
                "paths.csv.z": zlib.compress(s, 9),
                "classes.csv.z": zlib.compress(c, 9),
            },
        )
    require(
        (root / "support.json").read_bytes() == formatted(meta)
        and zlib.decompress((root / "paths.csv.z").read_bytes()) == s
        and zlib.decompress((root / "classes.csv.z").read_bytes()) == c,
        "logic replay",
    )
    print(
        "3072 routed paths. All 792 class cells and the common stream checked. No measured timing. HOLD."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    parser.add_argument(
        "--libraries",
        type=Path,
        help="Installed local SG13CMOS5L PDK for a clean project.",
    )
    args = parser.parse_args()
    check(args.record, args.libraries)
