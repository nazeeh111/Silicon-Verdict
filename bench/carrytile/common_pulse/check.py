"""Check model inputs, arithmetic and integer-grid proofs without importing the planner."""

import csv
from hashlib import sha256
from itertools import pairwise, product
import json
from pathlib import Path
import zlib

HERE = Path(__file__).resolve().parent
RECORDS = HERE.parents[2] / "asic/carrytile/bypass/records"
PLAN = "736ebe7edd97c024d15dff9b8251303102b1e0e050deaf2db4d309a82b0ec12c"
SOURCE = "50f85a4924fee80706437636790894a6ad83d00dd30c9c28d1ee82452c81beca"
MASKS = "57889090daf6330e86637393bf05e905355eca7211619c486acba40b77d7eaf3"
MODES = ("carrytile-matched", "carryfliptile-matched")
CORNERS = ("tt", "ff", "ss")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def trusted(path, digest, *, packed=False):
    b = path.read_bytes()
    if packed:
        b = zlib.decompress(b)
    check(sha256(b).hexdigest() == digest, "unrecognized input " + path.name)
    return b


def tables():
    body = trusted(RECORDS / "timing/endpoints.csv.z", SOURCE, packed=True)
    menu = json.loads(trusted(RECORDS / "schedules.json", MASKS))["portable"]
    lanes = {}
    for t in csv.DictReader(body.decode("ascii").splitlines()):
        if t["mode"] not in MODES or t["query"] != "arithmetic-0":
            continue
        run = (t["mode"], t["corner"], ("rise", "fall").index(t["launch"]))
        entries = lanes.setdefault(run, [[], []])
        entries[int(t["lane"])].append(
            (int(t["period_fs"]), int(t["bit"]), int(t["end_initial"]))
        )
    check(len(lanes) == 12, "corner inventory")
    for group in lanes.values():
        for lane in group:
            check(sorted(p[1] for p in lane) == list(range(32)), "missing output")
    return lanes, menu


def choose(lanes, x, q, carry):
    before, after = x + q + carry, x + q + (1 - carry)
    picks = []
    for lane in lanes:
        matches = [
            (fs, bit, old)
            for fs, bit, old in lane
            if (before >> bit) & 1 == old and (after >> bit) & 1 != old
        ]
        if not matches:
            return []
        picks.append(max(matches))
    return picks


def visible(picks, q):
    return all((q >> bit) & 1 == initial for _, bit, initial in picks)


def designed(lanes, carry, menu):
    # Enumerate the lane endpoint directions from two actual sums.
    best = []
    for k in range(33):
        pair = choose(lanes, (1 << k) - 1, 0, carry)
        if not pair:
            continue
        loss = [max(lane)[0] - peak[0] for lane, peak in zip(lanes, pair, strict=True)]
        best.append((max(loss), sum(loss), k, pair))
    _, _, k, pair = min(best)
    bits = sum((carry ^ p[2]) << n for n, p in enumerate(pair))
    for flip in (0, 0xFFFFFFFF):
        for setting, value in menu[k]:
            q = value ^ flip
            if setting == bits and visible(pair, q):
                return [q ^ ((1 << k) - 1), q, carry]
    raise ValueError("missing targeted control")


def inputs():
    for i in range(64):
        h = sha256(f"sv-visible-reference-v1/{i}".encode()).digest()
        yield [int.from_bytes(h[:4], "big"), int.from_bytes(h[4:8], "big"), h[8] & 1]


def independently_read():
    models, menu = tables()
    for name, corner in product(MODES, CORNERS):
        original = name == MODES[0]
        data = [designed(models[name, corner, c], c, menu) for c in (0, 1)]
        for i, (x, q, c) in enumerate([*data, *inputs()]):
            pair = choose(models[name, corner, c], x, q, c)
            complete = pair and visible(pair, q)
            if not original:
                pair.reverse()
            ordinal = None
            if complete:
                delta = pair[0][0] - pair[1][0]
                ordinal = int(delta > 50000) - int(delta < -50000)
            yield {
                "layout": name,
                "corner": corner,
                "case": 10000 + i,
                "arm": "targeted" if i < 2 else "reference",
                "inputs": [x, q, c],
                "bits": [p[1] for p in pair] if pair else [None, None],
                "threshold_fs": [p[0] for p in pair] if pair else [None, None],
                "eligibility": "visible" if complete else ("hidden" if pair else "unranked"),
                "ordinal": ordinal,
            }


def certificate(spans, separation, lower, levels, proof):
    """Each directed arc is a true lower bound on a difference of counts."""
    if not spans:
        check(levels == [] and proof == [], "empty experiment")
        return
    final = max(r for l, r, d in spans) + separation
    check(type(proof) is list and proof, "missing proof")
    start = here = proof[0][0]
    value = 0
    for pos, end, step in proof:
        check(all(type(x) is int for x in (pos, end, step)), "noninteger proof")
        check(
            pos == here and lower - 1 <= pos <= final and lower - 1 <= end <= final,
            "broken proof chain",
        )
        if end > pos:
            check(
                step == 0
                or (pos, end, step) == (lower - 1, final, 2)
                or (pos + 1, end, step) in spans,
                "false demand",
            )
        else:
            check(
                pos > end and step == -1 - (pos - end - 1) // separation,
                "false packing bound",
            )
        value += step
        here = end
    if levels is None:
        check(here == start and value > 0, "missing contradiction")
        return
    check(
        type(levels) is list and value == len(levels) >= 2
        and start == lower - 1 and here == final,
        "unproved minimum",
    )
    check(all(type(v) is int and lower <= v <= final for v in levels), "invalid setting")
    check(all(b - a >= separation for a, b in pairwise(levels)), "overlap")
    for a, b, demand in spans:
        check(sum(a <= v <= b for v in levels) >= demand, "unsatisfied interval")


def recount(rows, g, a, copies, needed, doc):
    step = 2 * g + 1
    selected, spans = [], set()
    for j, item in enumerate(rows):
        if item["ordinal"] not in (-1, 1):
            continue
        faster, slower = sorted(item["threshold_fs"])
        # Test integers against the original, unrounded inequalities.
        def separates(x):
            return (
                (x - g) * 1000 >= faster + 1000 * a
                and (x + g) * 1000 < slower - 1000 * a
            )

        points = [x for x in range(faster // 1000, slower // 1000 + 1) if separates(x)]
        if not points or points[-1] - points[0] < (copies - 1) * step:
            continue
        check(points[-1] - points[0] + 1 == len(points), "not an interval")
        selected.append(j)
        spans.add((points[0], points[-1], needed))
    counts = {kind: sum(rows[i]["arm"] == kind for i in selected)
              for kind in ("targeted", "reference")}
    levels = doc["levels_ps"]
    certificate(spans, step, g + 1, levels, doc["proof"])
    if levels is None:
        state, cost = "incompatible", None
    elif levels:
        pulses = 66 * 6 * 2 * len(levels)
        state = "minimum" if pulses <= 100000 else "over_budget"
        cost = pulses + 2 * (4 + 66 * 6) + 2
    else:
        state, cost = "empty", 0
    expected = dict(
        admitted=selected, counts=counts, outcome=state, events_per_pretest=cost,
        levels_ps=levels, proof=doc["proof"],
    )
    check(canonical(doc) == canonical(expected), "scope or totals")


def verify(doc):
    trusted(HERE / "plan.md", PLAN)
    meta = {
        "schema": "sv-common-period-study-1", "status": "HOLD",
        "device_tested": False, "approved": False,
        "evidence": "archived_asic_model", "plan_sha256": PLAN, "table_sha256": SOURCE,
    }
    check(canonical(doc) == canonical({**meta, "rows": doc["rows"], "scenarios": doc["scenarios"]}),
          "source, scope or approval")
    rows = list(independently_read())
    check(canonical(rows) == canonical(doc["rows"]), "case population changed")
    sizes = product((5, 10, 25, 50, 100, 250, 650), (0, 25, 50))
    for (clock, model), item in zip(sizes, doc["scenarios"], strict=True):
        check(
            set(item) == {"clock_ps", "model_ps", "shared", "closed", "same_cases"}
            and type(item["clock_ps"]) is int and type(item["model_ps"]) is int
            and (item["clock_ps"], item["model_ps"]) == (clock, model),
            "scenario mismatch",
        )
        recount(rows, clock, model, 1, 1, item["shared"])
        recount(rows, clock, model, 2, 2, item["closed"])
        recount(rows, clock, model, 2, 1, item["same_cases"])


def read():
    raw = (HERE / "periods.json").read_bytes()
    doc = json.loads(raw)
    check(raw == (canonical(doc) + "\n").encode(), "noncanonical record")
    verify(doc)
    return doc


if __name__ == "__main__":
    study = read()
    print(len(study["rows"]), "cases and", 3 * len(study["scenarios"]),
          "grid decisions verified from raw tables. No device result.")
