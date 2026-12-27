"""Reconcile the uniform-operand study with the two end directions at every bit."""

import argparse
import csv
import io
import json
import zlib
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache

from manufacturing.records import digest, formatted, require

from . import design, review
from . import direction_audit as audit
from . import directional as d
from . import population as pop

TABLE = "b3479999fc9d973020a91026cb5386c00d87e8a930ea12739484df5bb2ad2327"
BASE = review.HOME / "population"
FIELDS = [
    "layout",
    "corner",
    "carry",
    "k",
    "total",
    "bit0",
    "start0",
    "period0_fs",
    "bit1",
    "start1",
    "period1_fs",
    "selector",
    "visible",
    "joint",
    "old_gap_fs",
    "gap_fs",
    "old_visible",
]
MASK = (1 << 32) - 1


@lru_cache(maxsize=1)
def sources():
    """Consume this registered run only. Do not fill absent slots on a new run."""
    raw = zlib.decompress((d.HOME / "slots.csv.z").read_bytes())
    meta = json.loads((d.HOME / "review.json").read_bytes())
    require(
        digest(raw) == meta["rows_sha256"] == TABLE
        and meta["run"] == audit.RUN
        and meta["decision"] == "HOLD"
        and meta["physical"] is meta["approved"] is False
        and meta["plan"] == d.PIN
        and meta["zip_sha256"] == audit.ARCHIVE
        and digest((d.HOME / "replies.zip").read_bytes()) == audit.ARCHIVE
        and digest((design.HERE / "directions.md").read_bytes()) == d.PLAN,
        "different experiment",
    )
    cells = {}
    reader = csv.DictReader(raw.decode("ascii").splitlines())
    require(tuple(reader.fieldnames) == audit.FIELDS, "endpoint schema")
    for r in reader:
        m, t = r["layout"], r["corner"]
        mask, c, l, b, e = map(
            int, (r[x] for x in ("mask", "carry", "lane", "bit", "initial"))
        )
        x = m, t, c, l, b, e
        require(r["period_fs"] != "", "the registered complete table has changed")
        value = (int(r["period_fs"]), r["path_transitions_sha256"])
        if not mask:
            require(x not in cells, "duplicate endpoint")
            cells[x] = value
        else:
            require(cells[x] == value, "changed selector effect")
    require(len(cells) == 3072, "missing score")
    triples = (BASE / "classes.csv").read_bytes()
    first = json.loads((BASE / "summary.json").read_bytes())
    require(
        first["rows"] == digest(triples)
        and first["endpoints"] == pop.TABLE
        and first["sample"] == digest(pop.input_bytes()),
        "reference panel",
    )
    old = {
        (r["layout"], r["corner"], int(r["carry"]), int(r["k"])): r
        for r in csv.DictReader(triples.decode("ascii").splitlines())
    }
    require(len(old) == 792, "missing class")
    return cells, old, first


def trial_list():
    for a, q, c in pop.inputs():
        low = (~(a ^ q)) & MASK
        k = (low & -low).bit_length() - 1 if low else 32
        yield a, q, c, k


def sign(x):
    return (x > 0) - (x < 0)


def row(mode, t, c, k):
    data, old, _ = sources()
    # At c=0 the initial word has k trailing ones. At c=1 its next bit is one.
    before = ((1 << k) - 1 + c) & MASK
    after = ((1 << k) - c) & MASK
    active = before ^ after

    def pick(l):
        possible = []
        for i in range(32):
            if (active >> i) & 1:
                e = (before >> i) & 1
                fs = data[mode, t, c, l, i, e][0]
                possible.append((fs, i, e))
        return max(possible)

    x, y = pick(0), pick(1)
    selector = (x[2] ^ c) + 2 * (y[2] ^ c)
    require(selector == int(x[1] < k) + 2 * int(y[1] < k), "mask selection")
    for l, w in enumerate([x, y]):
        path = pop.sources()[mode, t, c, f"bypass-{selector}"][l][w[1]]
        require(path.initial == (w[2] if mode.endswith("-matched") else c), "bypass")
    n = 1 << (64 - min(k + 1, 32))
    seen = n >> (1 + (x[1] != y[1]))
    joint = seen if mode.endswith("-matched") or selector == 0 else 0
    prev = old[mode, t, c, k]
    require(int(prev["total"]) == n, "class weight")
    orient = 1 if mode.startswith("carrytile-") else -1
    prior = ""
    if prev["bit0"]:
        u, v = int(prev["period0_fs"]), int(prev["period1_fs"])
        require(x[0] >= u and y[0] >= v, "decreased old maximum")
        prior = orient * (u - v)
    else:
        require(prev["bit1"] == "" and int(prev["visible"]) == 0, "one-sided row")
    return dict(
        zip(
            FIELDS,
            [
                mode,
                t,
                c,
                k,
                n,
                *x[1:],
                x[0],
                *y[1:],
                y[0],
                selector,
                seen,
                joint,
                prior,
                orient * (x[0] - y[0]),
                int(prev["visible"]),
            ],
            strict=True,
        )
    )


def gap(table, name):
    return Fraction(table[name]["mean_gap_fs"])


def summarize(mode, t, rows):
    prior = sources()[2]["layouts"][mode][t]
    unsplit = prior["unconditional_gap_fs"]
    maxima = [max(r[f"period{j}_fs"] for r in rows) for j in (0, 1)]
    choice = (maxima[0] - maxima[1]) * (1 if mode.startswith("carrytile-") else -1)
    require(choice == unsplit, "unconditional score changed")
    scores = defaultdict(Counter)
    counts = Counter()
    cases = {}
    for r in rows:
        c, k = r["carry"], r["k"]
        cases[c, k] = r
        n, v, delta, old = r["total"], r["visible"], r["gap_fs"], r["old_gap_fs"]
        for group, w in (
            ("exact", n),
            ("equal_classes", 1),
            ("exact_visible", v),
            ("exact_joint", r["joint"]),
            ("exact_weighted", v * (2 if r["bit0"] == r["bit1"] else 4)),
        ):
            pop.add(scores[group], w, delta, choice)
        counts["ties"] += n * int(delta == 0)
        counts["positive"] += n * int(delta > 0)
        counts["negative"] += n * int(delta < 0)
        if old == "":
            pop.add(scores["recovered"], n, delta, choice)
            counts["recovered_classes"] += 1
        else:
            pop.add(scores["old"], n, old, choice)
            pop.add(scores["old_visible"], r["old_visible"], old, choice)
            pop.add(scores["same"], n, delta, choice)
            counts["changed_gap"] += n * int(old != delta)
            counts["changed_sign"] += n * int(sign(old) != sign(delta))
            counts["opposite"] += n * int(old * delta < 0)
            counts["strict"] += n * int(
                old * delta < 0 and min(abs(old), abs(delta)) > pop.MARGIN
            )
    for a, q, c, k in trial_list():
        r = cases[c, k]
        before = (a + q + c) & MASK
        after = (a + q + 1 - c) & MASK
        bits = [r["bit0"], r["bit1"]]
        require(
            all(
                (before ^ after) & (1 << j) and ((before >> j) & 1) == r[f"start{l}"]
                for l, j in enumerate(bits)
            ),
            "sample endpoints",
        )
        visible = int(all((q ^ after) & (1 << j) for j in bits))
        for key, w in (
            ("sample", 1),
            ("sample_visible", visible),
            ("sample_joint", visible * int(r["joint"] > 0)),
            ("sample_weighted", visible * (1 << len(set(bits)))),
        ):
            pop.add(scores[key], w, r["gap_fs"], choice)
    groups = {k: pop.pack(v) for k, v in scores.items()}
    require(
        groups["old"] == prior["groups"]["exact"]
        and groups["old_visible"] == prior["groups"]["exact_visible"],
        "earlier audit changed",
    )
    require(
        scores["exact"] == scores["exact_weighted"]
        and scores["exact"]["weight"] == pop.TOTAL
        and scores["sample"]["weight"] == pop.N
        and scores["recovered"]["weight"] + scores["same"]["weight"] == pop.TOTAL
        and counts["negative"] + counts["positive"] + counts["ties"] == pop.TOTAL,
        "incomplete population",
    )
    change = gap(groups, "same") - gap(groups, "old")
    entry = Fraction(scores["recovered"]["weight"], pop.TOTAL) * (
        gap(groups, "recovered") - gap(groups, "same")
    )
    require(
        change + entry == gap(groups, "exact") - gap(groups, "old"), "decomposition"
    )
    return {
        "unconditional_gap_fs": choice,
        "groups": groups,
        "counts": {k: str(v) for k, v in counts.items()},
        "change_fs": {
            "rescoring": str(change),
            "recovered_inputs": str(entry),
            "total": str(change + entry),
        },
        "strict_fraction_on_old": str(
            Fraction(counts["strict"], scores["old"]["weight"])
        ),
    }


def generate():
    dest = io.StringIO()
    writer = csv.DictWriter(dest, FIELDS, lineterminator="\n")
    writer.writeheader()
    found = {}
    for mode in d.LAYOUTS:
        found[mode] = {}
        for t in d.CORNERS:
            rows = [row(mode, t, c, k) for c in (0, 1) for k in range(33)]
            writer.writerows(rows)
            found[mode][t] = summarize(mode, t, rows)
    data = dest.getvalue().encode("ascii")
    return {
        "schema": "sv-both-end-directions-1",
        "plan": d.PIN,
        "run": audit.RUN,
        "slots_sha256": TABLE,
        "rows_sha256": digest(data),
        "sample_sha256": digest(pop.input_bytes()),
        "inputs": str(pop.TOTAL),
        "sample_size": pop.N,
        "layouts": found,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "evidence": "endpoint_direction_model",
    }, data


def display(doc):
    def ps(x):
        return round(float(Fraction(x)) / 1000, 3)

    for mode, record in doc["layouts"].items():
        for t, summary in record.items():
            g = summary["groups"]
            print(
                mode,
                t,
                "old same recovered all visible equal",
                *[
                    ps(gap(g, n))
                    for n in (
                        "old",
                        "same",
                        "recovered",
                        "exact",
                        "exact_visible",
                        "equal_classes",
                    )
                ],
                "strict%",
                round(100 * float(Fraction(summary["strict_fraction_on_old"])), 3),
                "loss",
                [
                    ps(g[n]["mean_excess_fs"])
                    for n in (
                        "exact",
                        "exact_visible",
                        "sample",
                        "sample_visible",
                        "sample_weighted",
                    )
                ],
                "vis joint%",
                *[
                    round(100 * int(g[n]["weight"]) / pop.TOTAL, 3)
                    for n in ("exact_visible", "exact_joint")
                ],
                flush=True,
            )
    print("All results are endpoint models. No device measurement. HOLD.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    findings, table = generate()
    if args.record:
        design.write(
            d.HOME, {"classes.csv": table, "population.json": formatted(findings)}
        )
    require(
        (d.HOME / "classes.csv").read_bytes() == table
        and (d.HOME / "population.json").read_bytes() == formatted(findings),
        "saved analysis changed",
    )
    display(findings)
