"""Two complementary preloads with separate timing and visibility evidence.

The same named result bit may see different input-dependent delays on the
two arms. Never combine successful reads into an inferred timing threshold.
"""

from collections import Counter, defaultdict
from functools import lru_cache

from bench.model import digest, require

from .. import analysis, paired
from .. import protocol as p
from . import design, vectors

SETTING = p.COMPLEMENT
ARMS = p.PRELOADS
FREEZE = "2de548a6c972ba054af8a57df9f2c090e79bd8ea31e553139e92b5abc2bab158"


@lru_cache(1)
def _table():
    require(digest(design.PATH.read_bytes()) == vectors.TABLE, "operand table")
    return design.load()


def program(index, arm):
    require(arm in ARMS, "unknown complementary preload")
    return vectors.program(_table(), index, arm == "second")


def expected(index, arm):
    return vectors.oracle(index, program(index, arm))[:2]


def forecasts(plan):
    _table.cache_clear()
    require(vectors.verify() == FREEZE, "unregistered complementary inputs")
    programs = {}
    cases = {}
    for name, row in plan["predictions"]["cases"].items():
        i = int(name)
        masks = {}
        variants = {}
        for arm in ARMS:
            for index in p.controls(i).values():
                sequence = program(index, arm)
                text = "".join(u.encode() for u in sequence)
                programs[f"{arm}.{index}"] = digest(text.encode("ascii"))
            pre, post = expected(i, arm)
            a, q = design.values(_table(), i, arm == "second")
            result = int.from_bytes(post[:4], "little")
            copy = int.from_bytes(expected(i + 2, arm)[1][:4], "little")
            require(
                pre[:4] == q.to_bytes(4, "little")
                and result == (a + q + 1 - row["carry"]) % 2**32
                and copy == (1 - row["carry"]) * (2**32 - 1),
                "wrong expected state",
            )
            changed = {"addition": result ^ q, "bypass": copy ^ q}
            targets = {}
            for lane in row["lanes"]:
                bits = lane["target_bits"]
                masks[lane["lane"]] = sum(1 << j for j in bits)
                targets[lane["method"]] = {
                    branch: [j for j in bits if (mask >> j) & 1]
                    for branch, mask in changed.items()
                }
            variants[arm] = {
                "a": a,
                "q": q,
                "sum": result,
                "copy": copy,
                "changed_mask": changed,
                "exposed_targets": targets,
            }
        first, second = (variants[k] for k in ARMS)
        require(
            all((first[z] ^ second[z]) == 0xFFFFFFFF for z in ("a", "q"))
            and all(not m & ~vectors.targets(_table(), i) for m in masks.values()),
            "wrong complementary inputs or targets",
        )
        for branch in ("addition", "bypass"):
            every = first["changed_mask"][branch] ^ second["changed_mask"][branch]
            require(
                all((m & every) == m for m in masks.values()), "unresolved exposure"
            )
        cases[name] = variants
    return {
        **plan,
        "schema": "sv-complement-pretest-1",
        "comparison": {
            "policies": list(ARMS),
            "freeze": FREEZE,
            "table_sha256": vectors.TABLE,
            "cases": cases,
            "target": "selected-bit readout separately by input and lane",
            "contrast": "second minus first",
            "persistent_retention_only": True,
        },
        "procedure": programs,
    }


def _bit(rows, lane, j):
    # Recompute every event from the complete bit mask, even in a tie set.
    bit_rows = [
        {**r, "target_failed": [bool(x & (1 << j)) for x in r["word_xor"]]}
        for r in rows
    ]
    return analysis.interval(bit_rows, lane, "selected")


def _observations(groups, case, variants, index):
    evidence = {}
    counts = Counter()
    for lane in case["lanes"]:
        pos = lane["lane"]
        method = lane["method"]
        cells = {}
        for branch in ("addition", "bypass"):
            for j in lane["target_bits"]:
                tests = {}
                for arm in ARMS:
                    active = groups[arm][index, branch]
                    exposed = j in variants[arm]["exposed_targets"][method][branch]
                    mismatch = sum(
                        bool(row["word_xor"][pos] & (1 << j)) for row in active
                    )
                    counts["exposed" if exposed else "aliased"] += len(active)
                    counts["exposed_errors" if exposed else "aliased_errors"] += (
                        mismatch
                    )
                    tests[arm] = {
                        "exposed": exposed,
                        "mismatches": mismatch,
                        "readout": _bit(active, pos, j),
                    }
                require(
                    sum(v["exposed"] for v in tests.values()) == 1, "paired contrast"
                )
                counts["positions"] += 1
                cells[f"{branch}.{j}"] = tests
        evidence[method] = cells
    return evidence, counts


def summarize(plan, rows):
    cfg = plan["config"]
    require(
        cfg["preload_comparison"] == SETTING
        and plan["schema"] == "sv-complement-pretest-1"
        and plan["comparison"]["freeze"] == FREEZE
        and plan["events"]
        == list(paired.schedule(cfg, p.select(cfg["sample_count"]), ARMS)),
        "different complementary plan",
    )
    groups = {arm: defaultdict(list) for arm in ARMS}
    bitmaps = {arm: Counter() for arm in ARMS}
    for row in rows:
        kind, index, label, _, _ = row["event"]
        if kind == "sample":
            arm, branch = paired.identify(label)
            groups[arm][index, branch].append(row)
            bitmaps[arm][f"{row['reference']:04X}"] += 1
    stats = {}
    counts = {arm: {} for arm in ARMS}
    for arm in ARMS:
        stats[arm], _ = analysis.groups_report(cfg, plan["predictions"], groups[arm])
    comparisons = {}
    totals = Counter()
    for key, case in plan["predictions"]["cases"].items():
        variants = plan["comparison"]["cases"][key]
        idx = int(key)
        observed, ct = _observations(groups, case, variants, idx)
        totals.update(ct)
        for arm in ARMS:
            selected = stats[arm][key]["endpoints"]["selected"]
            current = variants[arm]["exposed_targets"]
            available = all(lane["target_bits"] for lane in case["lanes"])
            visible = available and all(
                lane["target_bits"] == current[lane["method"]]["addition"]
                for lane in case["lanes"]
            )
            status = (
                "fully_exposed"
                if visible
                else "retention_alias"
                if available
                else "no_selected_path"
            )
            # Keep the logical readout comparison. Withhold a contrast-
            # qualified rank if either lane can alias an untoggled bit.
            selected["visibility"] = status
            selected["qualified_decision"] = (
                selected["decision"] if visible else "unresolved"
            )
            counts[arm].setdefault(case["arm"], Counter())[
                selected["qualified_decision"]
            ] += 1
        x, y = (stats[arm][key] for arm in ARMS)
        comparisons[key] = {
            "arm": case["arm"],
            "by_bit": observed,
            "selected_by_lane": paired.matched_readings(
                groups["first"][idx, "addition"], groups["second"][idx, "addition"]
            ),
            "rail": {
                branch: paired.rail_shift(x["rail"][branch], y["rail"][branch])
                for branch in ("addition", "bypass")
            },
            "word_shifts": {
                k: paired.compare_endpoints(x["endpoints"][k], y["endpoints"][k])
                for k in ("word", "bypass")
            },
        }
    return {
        "schema": "sv-complement-analysis-1",
        "source": cfg["source"],
        "decision": "HOLD",
        "approved": False,
        "device_verified": False,
        "physical_claim": False,
        "layout": cfg["layout"],
        "chip": cfg["device_id"],
        "condition": cfg["condition_id"],
        "pretest": digest(p.canonical(plan)),
        "events": len(rows),
        "counts": counts,
        "retention": dict(totals),
        "policies": stats,
        "contrasts": comparisons,
        "reference_bitmaps": {k: dict(v) for k, v in bitmaps.items()},
        "notes": [
            "Counts require a visible before/after change on both lanes for every selected bit on that input.",
            "Individual intervals concern logical readback. A retained value can match the correct output.",
            "No common timing threshold is inferred from the two different stimuli.",
            "Only a single-bit retention that persists across both arms is guaranteed detectable.",
            "Whole-rail contrasts include all trials. They cannot identify a lane's energy.",
        ],
    }
