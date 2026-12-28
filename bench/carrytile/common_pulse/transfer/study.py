"""Score the registered query transfer and fixed-budget pulse designs."""

import argparse
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from .. import check as original, grid
from .optimize import Coverage

HERE = Path(__file__).resolve().parent
PLAN = "282ebb48c1eb460a68f2b88196cc09b03f5e18019fa223299b4b9526bd294f38"
BASE = original.RECORDS
FIXED = {
    "prior": (HERE.parent / "periods.json", "256cfefc02ec60dc2df002824da19c221617088a51c243c86349797828f827d9"),
    "one": (BASE / "population/classes.csv", "244fcc81f1d00a0a7fef13497e452246c444d64b4ddec4a97e7bcf7cb4492361"),
    "both": (BASE / "directions/classes.csv", "828c137e56e43c62608edc5ca77bda1f520b146a828514e9632618b515fc7d07"),
}
PAIRS = list(product(original.MODES, original.CORNERS))
TOTAL = 1 << 65
RECORD = HERE / "results.json"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def table(key):
    data = original.trusted(*FIXED[key])
    out = {}
    for raw in csv.DictReader(data.decode("ascii").splitlines()):
        layout, corner = raw["layout"], raw["corner"]
        if layout not in original.MODES:
            continue
        m = PAIRS.index((layout, corner))
        c, k = int(raw["carry"]), int(raw["k"])
        rankable = bool(raw["bit0"])
        methods = (1, 0) if layout.startswith("carryflip") else (0, 1)
        period = [int(raw[f"period{j}_fs"]) for j in methods] if rankable else [None, None]
        bits = [int(raw[f"bit{j}"]) for j in methods] if rankable else [None, None]
        gap = period[0] - period[1] if rankable else 0
        total, weight = int(raw["total"]), int(raw["visible"])
        require(
            weight == int(raw["joint"]) == (total >> len(set(bits)) if rankable else 0),
            "bad exposure count",
        )
        entry = {
            "arm": "reference", "config": m, "bits": bits, "threshold_fs": period,
            "ordinal": int(gap > 50000) - int(gap < -50000) if rankable else None,
            "weight": weight, "mask": int(raw["selector"]) if rankable else 0,
            "total": total,
        }
        require((m, c, k) not in out, "duplicate class")
        out[m, c, k] = entry
    require(len(out) == 396, "class set")
    return out


def cases(source, old):
    panel = []
    for prev in old["rows"]:
        a, q, c = prev["inputs"]
        m = PAIRS.index((prev["layout"], prev["corner"]))
        x = a ^ q
        k = 0
        while x & 1:
            k += 1
            x >>= 1
        entry = source[m, c, k]
        available = entry["ordinal"] is not None
        visible = available and all(
            (q >> b) & 1 == ((a + q + c) >> b) & 1 for b in entry["bits"]
        )
        kind = "visible" if visible else ("hidden" if available else "unranked")
        panel.append({
            **entry,
            "arm": prev["arm"],
            "eligibility": kind,
            "ordinal": entry["ordinal"] if visible else None,
        })
    return panel


def separated(entry, schedule, g, demand):
    span = grid.windows(entry, g, 25)
    return span is not None and sum(span[0] <= t <= span[1] for t in schedule) >= demand


def changes(one, both, mask):
    result = {}
    for kind in ("targeted", "reference"):
        ids = [i for i in mask if one[i]["arm"] == kind]
        rank = lambda rows: {i for i in ids if rows[i]["ordinal"] in (-1, 1)}
        a, b = rank(one), rank(both)
        result[kind] = {
            "count": len(ids),
            "old_ranked": len(a),
            "new_ranked": len(b),
            "new_hidden": sum(both[i]["eligibility"] == "hidden" for i in ids),
            "new_within_margin": sum(both[i]["ordinal"] == 0 for i in ids),
            "gain": len(b - a), "loss": len(a - b),
            "sign_changed": sum(one[i]["ordinal"] != both[i]["ordinal"] for i in a & b),
            "added_nominations": sum(one[i]["bits"][0] is None for i in ids),
            "renominated": sum(
                one[i]["bits"][0] is not None and one[i]["bits"] != both[i]["bits"] for i in ids
            ),
            "matching_mask": sum(one[i]["mask"] == both[i]["mask"] for i in ids),
            "ranked_matching_mask": sum(one[i]["mask"] == both[i]["mask"] for i in b),
        }
    return result


def panel_transfer(prior, one, both):
    result = {}
    for i, prev in enumerate(prior["rows"]):
        require(all(prev[k] == one[i][k] for k in (
            "ordinal", "bits", "threshold_fs", "arm", "eligibility"
        )), "prior case disagreement")
    old = prior["scenarios"][7]
    require(old["clock_ps"] == old["model_ps"] == 25, "wrong committed sweep")
    for key, demand, scope in (("same_cases", 1, 2), ("shared", 1, 1), ("closed", 2, 2)):
        points = old[key]["levels_ps"]
        # Actual exposure may exceed the design subset on the old 18-level grid.
        sets = [
            {i for i, row in enumerate(panel) if separated(row, points, 25, demand)}
            for panel in (one, both)
        ]
        a, b = sets
        same = {i for i in a & b if one[i]["ordinal"] == both[i]["ordinal"]}
        require(set(old[key]["admitted"]) <= a, "incomplete prior solution")
        result[key] = {
            "old_indices": sorted(a), "new_indices": sorted(b),
            "retained": sorted(a & b), "same_sign": sorted(same),
            "gains": sorted(b - a), "losses": sorted(a - b),
            "mask_mismatch": sorted(i for i in b if one[i]["mask"] != both[i]["mask"]),
            "new_grid": grid.make_grid(both, 25, 25, scope, demand),
        }
    return result


def rate(source, panel, points, g, demand):
    counts = [0] * 6
    for row in source.values():
        if separated(row, points, g, demand):
            counts[row["config"]] += row["weight"]
    hits = [i for i, row in enumerate(panel) if separated(row, points, g, demand)]
    return {
        "mass": str(sum(counts)), "by_configuration": list(map(str, counts)),
        "minimum": str(min(counts)), "panel_indices": hits,
    }


def limits(source, g, demand):
    count = {k: [0] * 6 for k in ("rankable", "visible", "ranked_visible", "feasible")}
    for row in source.values():
        m = row["config"]
        if row["ordinal"] is None:
            continue
        count["rankable"][m] += row["total"]
        count["visible"][m] += row["weight"]
        if not row["ordinal"]:
            continue
        count["ranked_visible"][m] += row["weight"]
        left, right = grid.windows(row, g, 25)
        if right - left >= (demand - 1) * (2 * g + 1):
            count["feasible"][m] += row["weight"]
    return {k: list(map(str, v)) for k, v in count.items()}


def problem(source, g, demand):
    windows = []
    for row in source.values():
        span = grid.windows(row, g, 25)
        if span and span[0] <= span[1]:
            windows.append((*span, row["weight"]))
    return Coverage(windows, demand, g + 1, 2 * g + 1)


def frontier(tables, panels):
    records = []
    for g, demand in product((5, 25, 50, 100, 250, 650), (1, 2)):
        profiles = {k: problem(t, g, demand) for k, t in tables.items()}
        for budget in ([2, 4, 8] if g == 25 else [4]):
            slots = {}
            for key, p in profiles.items():
                slot = {"limits": limits(tables[key], g, demand)}
                for policy in (["free", "uniform"] if budget == 4 else ["free"]):
                    reward, levels = getattr(p, policy)(budget)
                    paid = rate(tables[key], panels[key], levels, g, demand)
                    require(int(paid["mass"]) == reward, "wrong objective")
                    slot[policy] = {"levels_ps": list(levels), **paid}
                    if key == "one":
                        slot[policy]["transfer"] = rate(
                            tables["both"], panels["both"], levels, g, demand
                        )
                slots[key] = slot
            records.append({"clock_ps": g, "demand": demand, "budget": budget, **slots})
            print("Computed", g, demand, budget, flush=True)
    return records


def study():
    original.trusted(HERE / "plan.md", PLAN)
    data = json.loads(original.trusted(*FIXED["prior"]))
    original.verify(data)
    tables = {k: table(k) for k in ("one", "both")}
    panels = {k: cases(t, data) for k, t in tables.items()}
    one, both = panels.values()
    return {
        "schema": "sv-clock-query-transfer-1", "decision": "HOLD",
        "device_tested": False, "approved": False, "evidence": "archived_asic_model",
        "plan_sha256": PLAN, "order": [list(v) for v in PAIRS], "per_configuration": str(TOTAL),
        "changes": changes(one, both, range(396)),
        "prior_schedules": panel_transfer(data, one, both),
        "frontier": frontier(tables, panels),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    result = study()
    stored = encode(result)
    if args.write and not RECORD.exists():
        with RECORD.open("xb") as stream:
            stream.write(stored)
    require(RECORD.read_bytes() == stored, "prior run changed")
    print(len(stored), sha256(stored).hexdigest(), "HOLD")
