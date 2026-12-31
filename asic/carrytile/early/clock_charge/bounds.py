"""Bound a matched change in charge subject to a fixed input-pin reading.

All coefficients are exact rational multiples of 10^-24 F. The unknowns
describe changes in endpoint voltage normalized to the clock step. They
are shared by both extractions. No propagation model is assumed.
"""

import argparse
import csv
import hashlib
import io
import json
import zlib
from collections import Counter, defaultdict
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODES = ("carrytile-b108", "carryfliptile-b108", "carrytile-b112", "carryfliptile-b112")
TARGET = HERE / "bounds.csv"
INDEX = HERE / "summary.json"
LIMITS = ("bare", "initial", "revised")
HOLD = {
    "decision": "HOLD",
    "physical": False,
    "measurements": 0,
    "approved": False,
    "integrated": False,
}
FF = 10**9
FIELDS = (
    "layout",
    "comparison",
    "scope",
    "wire",
    "receivers",
    "center_ff",
    "at_pin_low_ff",
    "at_pin_high_ff",
    "free_low_ff",
    "free_high_ff",
    "fixed_pin",
    "free",
    "radius_removed_ppm",
)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(x):
    return hashlib.sha256(x).hexdigest()


def dot(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum((a[k] * b[k] for k in a.keys() & b.keys()), start=Q(0))


def radius(target, observed):
    """Primal and dual witnesses for max t·x, subject to |x|<=1 and r·x=0.

    For every lambda, the answer is bounded by sum |t-lambda*r|. A weighted
    median of t/r with weights |r| permits a matching feasible primal point.
    Coordinates absent in both rows never enter the calculation.
    """
    total = sum(map(abs, observed.values()), start=Q(0))
    values = sorted((Q(target.get(j, 0), v), abs(v)) for j, v in observed.items() if v)
    before = 0
    scale = Q(0)
    for ratio, weight in values:
        before += weight
        if before * 2 >= total:
            scale = ratio
            break
    chosen = {}
    ties = {}
    upper = Q(0)
    for j in target.keys() | observed.keys():
        r = observed.get(j, 0)
        term = target.get(j, 0) - scale * r
        upper += abs(term)
        if term:
            chosen[j] = 1 if term > 0 else -1
        elif r:
            ties[j] = 1 if r > 0 else -1
    gap = -dot(chosen, observed)
    capacity = dot(ties, observed)
    require(abs(gap) <= capacity, "median did not admit a tie allocation")
    if ties:
        chosen.update({j: sgn * gap / capacity for j, sgn in ties.items()})
    verify(target, observed, upper, scale, chosen)
    return upper, scale, chosen


def verify(target, observed, value, scale, chosen):
    require(all(abs(x) <= 1 for x in chosen.values()), "invalid voltage step")
    require(dot(observed, chosen) == 0, "pin constraint violated")
    require(dot(target, chosen) == value, "incorrect primal objective")
    dual = sum(
        (
            abs(target.get(j, 0) - scale * observed.get(j, 0))
            for j in target.keys() | observed.keys()
        ),
        start=Q(0),
    )
    require(dual == value, "nonmatching dual")
    require(value <= sum(map(abs, target.values())), "constraint widened the box")


def read_model(raw, tree):
    clocks = raw["clocks"]
    require(clocks == sorted(tree) and len(raw["fixed"]) == len(tree), "clock order")
    coeffs = {k: {} for k in clocks}
    center = {k: Q(f) for k, f in zip(clocks, raw["fixed"], strict=True)}
    count = 0
    for i, (n, values) in enumerate(raw["columns"]):
        require(type(n) is int and n > 0 and values, "invalid multiplicity")
        count += n
        last = -1
        for slot, token in values:
            factor = Q(token)
            require(
                type(slot) is int and last < slot < len(tree) and factor,
                "invalid column",
            )
            name = clocks[slot]
            coeffs[name][i] = n * factor
            center[name] += n * factor
            last = slot
    require(count == raw["moving"] and count <= raw["terminals"], "terminal count")
    return center, coeffs


def combine(table, keys):
    sums = defaultdict(Q)
    for key in keys:
        for j, v in table[key].items():
            sums[j] += v
    return {j: v for j, v in sums.items() if v}


def classify(value, extent):
    if not extent and not value:
        return "zero"
    if abs(value) < extent:
        return "both"
    if abs(value) == extent:
        return "nonnegative" if value > 0 else "nonpositive"
    return "positive" if value > 0 else "negative"


def display(value, side=0):
    # Nine decimal places in fF. Round lower and upper bounds outwards.
    raw = value // 1 if side < 0 else -((-value) // 1) if side > 0 else round(value)
    a, b = divmod(abs(raw), FF)
    return ("-" if raw < 0 else "") + f"{a}.{b:09}"


def validate_tree(tree):
    require("clk" in tree and tree["clk"]["parent"] is None, "clock root")
    sinks = []
    dummies = []
    for k, record in tree.items():
        history = set()
        node = k
        while node != "clk":
            require(node in tree and node not in history, "missing parent or cycle")
            history.add(node)
            node = tree[node]["parent"]
        sinks.extend(record["sinks"])
        dummies.extend(record["loads"])
    require(len(sinks) == len(set(sinks)) == 142, "clock coverage")
    require(
        len(dummies) == len(set(dummies)) and not set(sinks) & set(dummies),
        "load census",
    )
    return len(dummies)


def result(model, view, scope, name, receivers, center, couplings, root):
    fixed, scale, x = radius(couplings, root)
    free = sum(map(abs, couplings.values()), start=Q(0))
    # Evaluate both extremes independently of the sign classification.
    require(
        center - dot(couplings, x) == center - fixed
        and center + dot(couplings, x) == center + fixed,
        "extremes",
    )
    values = (
        display(center),
        display(center - fixed, -1),
        display(center + fixed, 1),
        display(center - free, -1),
        display(center + free, 1),
    )
    status = classify(center, fixed)
    any_state = classify(center, free)
    ppm = round((free - fixed) * 1000000 / free) if free else ""
    row = (model, view, scope, name, receivers, *values, status, any_state, ppm)
    return row, {
        "quiet": classify(center, 0),
        "fixed_pin": status,
        "free": any_state,
        "changed_columns": len(couplings),
        "lambda": str(scale),
        "radius_removed_ppm": ppm,
        "range_ff": list(values),
    }


def report(model, view, data, writer):
    tree = data["tree"]
    center, coeff = read_model(data["changes"][view], tree)
    root = coeff["clk"]
    leaves = sorted(k for k in tree if tree[k]["sinks"])
    groups = {"tree": sorted(tree), "receivers": leaves}
    outcomes = {}
    for k, entry in sorted(tree.items()):
        tag = "pin" if k == "clk" else "sink" if entry["sinks"] else "internal"
        row, item = result(
            model, view, tag, k, len(entry["sinks"]), center[k], coeff[k], root
        )
        writer.writerow(row)
        outcomes[k] = item
        if tag == "pin":
            pin = item
            require(
                row[6] == display(center[k], -1) and row[7] == display(center[k], 1),
                "pin conditioning",
            )
    summary = {"pin": pin}
    for tag, ids in groups.items():
        row, item = result(
            model,
            view,
            "total",
            tag,
            142,
            sum(center[k] for k in ids),
            combine(coeff, ids),
            root,
        )
        writer.writerow(row)
        summary[tag] = item
    # One row per wire. Repeated fanout only enters the counts by receiver.
    for group, keys in (("all_wires", sorted(tree)), ("sink_wires", leaves)):
        table = {
            label: Counter()
            for label in ("quiet", "fixed_pin", "free", "sinks_at_fixed_pin")
        }
        for k in keys:
            one = outcomes[k]
            for field in ("quiet", "fixed_pin", "free"):
                table[field][one[field]] += 1
            if tree[k]["sinks"]:
                table["sinks_at_fixed_pin"][one["fixed_pin"]] += len(tree[k]["sinks"])
        summary[group] = table
    return summary


def analyze(model, writer):
    blob = (HERE / (model + ".json.z")).read_bytes()
    raw = zlib.decompress(blob)
    data = json.loads(raw)
    require(
        data["schema"] == "sv-clock-response-1"
        and data["mode"] == model
        and data["evidence"] == "isolated_capacitor_model"
        and all(data[k] == v and type(data[k]) is type(v) for k, v in HOLD.items()),
        "evidence mismatch",
    )
    tree = data["tree"]
    dummy = validate_tree(tree)
    require(data["negative_steps"] == dummy + len(tree) - 1, "inverters")
    repaired = model == "carryfliptile-b108"
    views = (
        {"initial-bare", "revised-initial", "revised-bare"}
        if repaired
        else {"initial-bare"}
    )
    require(set(data["changes"]) == views, "comparison set")
    require(
        set(data["extractions"]) == set(LIMITS if repaired else LIMITS[:2]),
        "missing extraction",
    )
    body = {
        "sha256": sha(raw),
        "wires": len(tree),
        "sinks": sum(bool(row["sinks"]) for row in tree.values()),
        "dummy": dummy,
        "contrasts": {},
    }
    for view in sorted(views):
        info = report(model, view, data, writer)
        body["contrasts"][view] = info
        print(
            model,
            view,
            "root",
            info["pin"]["range_ff"][0],
            "tree",
            *info["tree"]["range_ff"][:3],
            "receiving",
            dict(info["sink_wires"]["fixed_pin"]),
            flush=True,
        )
    return body


def run(save=False):
    if save:
        require(
            not any(p.exists() or p.is_symlink() for p in (INDEX, TARGET)),
            "preserve previous results",
        )
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(FIELDS)
    layouts = {mode: analyze(mode, writer) for mode in MODES}
    table = buf.getvalue().encode()
    record = {
        "schema": "sv-clock-pin-bounds-1",
        "evidence": "isolated_capacitor_model",
        **HOLD,
        "table_sha256": sha(table),
        "layouts": layouts,
    }
    for p, v in [
        (TARGET, table),
        (INDEX, (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()),
    ]:
        if save:
            with p.open("xb") as dest:
                dest.write(v)
        require(p.read_bytes() == v, "changed " + p.name)
    print(len(table), "CSV bytes", sha(table))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    run(parser.parse_args().save)
