"""Read a separate timing experiment and verify the Boolean pin certificates.

The arithmetic endpoint independently bounds its allowed population. The
path counts remain conditional on the selected traces and ideal gate model.
"""

import argparse
import json
import re
from collections import Counter
from itertools import product
from pathlib import Path

from asic.carryline import assess, verify_support
from asic.recurrence import archives
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import assay, delivery, masking, stage

ROOT = delivery.RECORDS / "masking"
JOB = "feedback-carry-mask"
RUN = "50598060604"
ARCHIVE = "011c5d4ba05cebeaa955368d961d74346650fd13"
SOURCE = "f34397b857137f656250218de8ce38288c31e119"
PIN = "4d0439c02d4ccb575ad45030ba81967c69563614517e223644209118213b6bd5"
VIEWS = ("arithmetic", "bypass")
TOTAL = 1 << 64
WORD = 1 << 32
SIGNS = {"rise": 0, "fall": 1}


def endpoint_mask(bit, launch, initial):
    """A transition through bit j needs all lower XORs high.

    The first value at bit j is XOR(A_j, Q_j, launch). This fixes the
    remaining low bit. The upper bits remain free.
    """
    require(0 <= bit < 32 and launch in (0, 1) and initial in (0, 1), "endpoint")
    return ((launch ^ initial) << bit) | ((1 << bit) - 1)


def consistent(a, q, bit, launch, initial):
    # Use integer addition to check the independently computed input class.
    mask = endpoint_mask(bit, launch, initial)
    xor = (a ^ q) % (2 << bit)
    before = ((a + q + launch) >> bit) & 1
    after = ((a + q + 1 - launch) >> bit) & 1
    require(
        (xor == mask) == (before == initial and before != after), "signed transition"
    )
    return xor == mask


def value(kind, u, v, x):
    # Hand-written truth tables independent of Liberty's expression parser.
    if kind == "sg13cmos5l_a21oi_1":
        return 1 - ((u & v) | x)
    if kind == "sg13cmos5l_a21o_1":
        return (u & v) | x
    if kind == "sg13cmos5l_o21ai_1":
        return 1 - ((u | v) & x)
    raise ValueError("unexamined arc " + kind)


def check_arc(arc):
    side = arc["side"]
    before = arc["input_initial"]
    target = arc["output_initial"]
    require(
        set(arc)
        == {
            "side",
            "input_initial",
            "output_initial",
            "on_pin",
            "instance",
            "kind",
            "compatible_rejects",
        }
        and set(side) == {"A1", "A2"}
        and arc["on_pin"] == "B1"
        and re.fullmatch("_[0-9]+_", arc["instance"])
        and tuple(side.values()).count(None) == 1
        and all(x is None or (type(x) is int and x in (0, 1)) for x in side.values())
        and all(type(x) is int and x in (0, 1) for x in (before, target)),
        "pin identity",
    )
    legal = [
        (u, v)
        for u, v in product((0, 1), repeat=2)
        if side["A1"] in (None, u) and side["A2"] in (None, v)
    ]
    bad = sum(
        any(value(arc["kind"], u, v, before ^ e) != (target ^ e) for e in (0, 1))
        for u, v in legal
    )
    require(
        arc["compatible_rejects"] == bad == 0 and len(legal) == 2, "uncertified arc"
    )
    return arc["kind"].split("_")[1]


def cardinality(column):
    require(
        isinstance(column, list)
        and len(column) == 3
        and all(
            type(s) is str and re.fullmatch("0|[1-9][0-9]{0,19}", s) for s in column
        ),
        "decimal populations",
    )
    d, s, m = map(int, column)
    require(s <= m <= d <= TOTAL, "support nesting")
    return d, s, m


def frame(group, mode, corner):
    key = mode + "-" + corner
    if group == "original":
        pin = json.loads((assess.PANEL / (assess.JOB + ".json")).read_bytes())
        index = archives.check(pin, assess.JOB)
        require(
            pin["pin"]["commit"] == assess.ARCHIVE
            and pin["pin"]["run"] == assess.RUN
            and index["head_sha"] == assess.REVISION,
            "baseline timing",
        )
        original = verify_support.BASE / (key + "-support.json")
        folder = assess.PANEL
    else:
        _, pin = assay.receipt(group)
        index = pin["manifest"]
        original = delivery.RECORDS / "paths" / (key + "-paths.json")
        folder = assay.ROOT
    raw = original.read_bytes()
    ref = json.loads(raw)
    timed = (folder / (key + ".rpt")).read_bytes()
    expected = index["files"][assay.PREFIX + key + ".rpt"]
    require(
        digest(timed) == expected == ref.get("summary", ref.get("summary_sha256"))
        and not ref["physical"]
        and ref["corner"] == corner
        and ref.get("mode", ref.get("layout")) == mode,
        "path record",
    )
    data = index["files"][assay.PREFIX + key + ".json"]
    meta = {
        "schema": "sv-carry-cofactor-1",
        "plan": masking.PLAN,
        "registered_rule": False,
        "physical": False,
        "approved": False,
        "group": group,
        "layout": mode,
        "corner": corner,
        "gate_sha256": ref["net_sha256"],
        "prior": digest(raw),
        "data": data,
    }
    return meta, ref, json.loads(timed)


def compare_prior(group, ref, sign, j, a, b, p):
    if group == "original":
        for view, column in zip(VIEWS, (a, b), strict=True):
            source = ref["conditions"][view + "-" + sign]["rows"][j]
            require(
                source["end"] == j
                and tuple(
                    int(source[field]["count"]) for field in ("settled", "robust")
                )
                == column[:2],
                "original rule",
            )
    else:
        source = ref["signs"][sign]["rows"][j]
        require(
            (str(a[0]), str(b[0]))
            == (source["arithmetic_directions"], source["copy_directions"])
            and [str(col[1]) for col in (a, b, p)]
            == [source[v]["population"] for v in (*VIEWS, "paired")],
            "registered rule",
        )


def sign_check(group, ref, timed, sign, obs):
    n = 128 if group == "span" else 256
    require(
        len(obs["rows"]) == n and set(obs) == {"details", "joint", "rows"},
        "missing endpoint",
    )
    counts = Counter()
    details = {(v["index"], v["view"]): v for v in obs["details"]}
    require(len(details) == len(obs["details"]), "duplicate detail")
    masks = []
    high = []
    for j, entry in enumerate(obs["rows"]):
        a, b, p = map(cardinality, entry)
        bit = j % 32
        start = SIGNS[sign]
        left, right = [timed[v][sign][j] for v in VIEWS]
        initial = int(left["end_direction"])
        require(
            left["end"] == right["end"] == j and int(right["end_direction"]) == start,
            "endpoint order",
        )
        mask = endpoint_mask(bit, start, initial)
        require(
            a[0] == a[2] == p[0] == p[2] == (TOTAL >> (1 + bit))
            and b[0] == b[2] == TOTAL,
            "cofactor and analytic signed populations disagree",
        )
        compare_prior(group, ref, sign, j, a, b, p)
        if bit == 31:
            masks.append(f"{mask:08x}")
            high.append(p[1])
        for v, col in zip((*VIEWS, "paired"), (a, b, p), strict=True):
            if v == "paired":
                for l, r, z in zip(a, b, p, strict=True):
                    require(max(0, l + r - TOTAL) <= z <= min(l, r), "intersection")
            for suffix in [""] + (["_high"] if bit == 31 else []):
                name = v + suffix
                counts[name + "_cases"] += 1
                counts[name + "_empty"] += int(col[1] == 0)
                counts[name + "_larger"] += int(col[2] > col[1])
                counts[name + "_restored"] += int(col[1] == 0 < col[2])
            if v == "paired" or col[1] == col[2]:
                continue
            item = details.pop((j, v))
            require(
                item["excluded"] is None and item["new"] is not None, "missing example"
            )
            witness = item["new"]
            u, w = witness["operands"]
            require(
                all(type(x) is int and 0 <= x < WORD for x in (u, w))
                and (v == "bypass" or consistent(u, w, bit, start, initial)),
                "bad example",
            )
            (arc,) = witness["arcs"]
            counts["arc_" + check_arc(arc)] += 1
    require(not details, "extra explanation")
    d, s, r = cardinality(obs["joint"])
    require(
        d == r == (WORD if len(set(masks)) == 1 else 0)
        and s == (d if all(high) else 0)
        and set(high) <= {0, WORD},
        "incompatible signed masks",
    )
    if group != "original":
        prior = ref["signs"][sign]
        require(
            prior["masks"] == masks and prior["joint_bit31"]["population"] == str(s),
            "prior intersection",
        )
    else:
        rows = json.loads((assess.RECORDS / "common.json").read_bytes())
        locked = rows["settings"][ref["layout"] + "-" + ref["corner"]][sign]
        require(
            locked["per_lane_xor"] == masks
            and locked["per_lane_paired"] == high
            and locked["all_arithmetic_and_all_bypass"] == s,
            "original paired counts",
        )
    counts["broadcast_cases"] = 1
    counts["registered_broadcast"] = int(bool(s))
    counts["masked_broadcast"] = int(bool(r))
    return counts, {"masks": masks, "registered": s, "cofactor": r}


def records(raw=False, fetch=False, local=None):
    files = [
        f"{m}-{c}-cofactors.json"
        for modes in masking.GROUPS.values()
        for m, c in product(modes, CORNERS)
    ]
    docs, pin = archives.read(JOB, files, prefix=assay.PREFIX, root=ROOT)
    require(
        pin["pin"]["commit"] == ARCHIVE
        and pin["pin"]["run"] == RUN
        and pin["manifest"]["head_sha"] == SOURCE
        and set(pin["manifest"]["files"]) == {assay.PREFIX + n for n in files}
        and digest(formatted(pin)) == PIN
        and digest((stage.HERE / "masking.md").read_bytes()) == masking.PLAN,
        "run or plan changed",
    )
    if raw or fetch:
        archives.raw(pin, JOB, fetch)
    if local:
        require(
            set(local.glob("*-cofactors.json")) == {local / n for n in files},
            "local omissions",
        )
        for name, data in docs.items():
            require(
                (local / name).read_bytes() == formatted(data),
                "independent replay " + name,
            )
        print("Compared", len(docs), "locally regenerated reports byte for byte.")
    return docs


def audit(docs):
    counts = {}
    broadcasts = {}
    for group, modes in masking.GROUPS.items():
        total = Counter()
        for mode, c in product(modes, CORNERS):
            stem = mode + "-" + c
            record = docs[stem + "-cofactors.json"]
            meta, ref, timed = frame(group, mode, c)
            require(
                {k: v for k, v in record.items() if k != "signs"} == meta
                and set(record["signs"]) == set(SIGNS),
                "changed provenance " + stem,
            )
            broadcasts[stem] = {}
            for sign in SIGNS:
                n, s = sign_check(group, ref, timed, sign, record["signs"][sign])
                total.update(n)
                broadcasts[stem][sign] = s
        counts[group] = dict(total)
        print(
            group,
            total["paired_cases"],
            "pairs.",
            total["paired_empty"],
            "empty under the registered rule.",
            total["paired_restored"],
            "recovered under the cofactor rule.",
            "All-lane broadcast",
            total["registered_broadcast"],
            "to",
            total["masked_broadcast"],
            "of",
            total["broadcast_cases"],
        )
    return {
        "schema": "sv-carry-mask-readout-1",
        "physical": False,
        "approved": False,
        "prospective": False,
        "pin": PIN,
        "counts": counts,
        "broadcasts": broadcasts,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--local", type=Path)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    data = audit(records(args.raw, args.fetch, args.local))
    summary = ROOT / "support.json"
    if args.record:
        require(args.raw and args.local, "compare both hosts before recording")
        with summary.open("xb") as out:
            out.write(formatted(data))
    require(summary.read_bytes() == formatted(data), "different summary")
    print("Only a Boolean criterion. The registered score is unchanged.")
