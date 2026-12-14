"""Intersect all eight routed copies on identical, single-launch commands."""

import argparse
import gzip
import json
from functools import lru_cache

from asic.recurrence import expand, paths
from characterization.library import verify
from manufacturing.comparison import CORNERS, fs
from manufacturing.records import digest, formatted, require

from . import audit, delivery, panel, recount

PLAN = "44e6d490e59e6edf0424e30dffbd09b54a75407ca43a8d1620acdf03b6346f4a"
OUTPUT = panel.RECORDS / "shared.json"
FRAME = panel.RECORDS / "shared-frame.json.gz"
PIN = "8dc000c55b10b25c0c192b3b332867611a241b581aa5255034ab5f2ab822221d"


def priority(arm, bit, word):
    return digest(f"cross-layout|{arm}|{bit}|{word}".encode()), bit, word


def copies(arm, side):
    block = 2 + panel.ARMS.index(arm) * 4
    offsets = (0, 3, 1, 2) if side == "base" else (1, 2, 0, 3)
    return [block + i for i in offsets]


def network(side, fetch):
    files = delivery.record(side, fetch)
    report, raw = files[:2]
    require(
        report == recount.read(delivery.ROOT / (side + "-report.json")),
        "different integrated layout",
    )
    study = recount.read(panel.RECORDS / side / "study.json")
    require(
        study["gds"] == report["gds_sha256"]
        and study["side"] == side
        and digest(formatted(study))
        == recount.read(panel.RECORDS / side / ("feedback-" + side + ".json"))[
            "manifest"
        ]["files"][audit.PREFIX + "study.json"],
        "control reference",
    )
    net = paths.Network(raw)
    net.overlap()
    tables = {k: paths.Delays(net, files[4][k]) for k in CORNERS}
    return net, tables, {k: study["corners"][k]["ceiling_fs"] for k in CORNERS}


def support(group):
    active = group[0][1]
    keep = active
    for records, changes in group:
        require(active == changes, "inconsistent function")
        union = 0
        for path, *_ in records:
            require(not path.mask & union, "overlap")
            union |= path.mask
        keep &= union
    return keep


def rank(row, w):
    return (-min(row["control"], row["margin"][w]), w, row["bit"], row["word"])


def best(rows):
    return min((rank(r, w) for r in rows for w in (0, 1)), default=None)


def panel_counts(arms, arm, graphs):
    xy = arms[arm]["coefficients"]
    lanes = {k: copies(arm, k) for k in graphs}
    models = {}
    for k, (net, tables, _) in graphs.items():
        roles = panel.assignments(arms, k)
        require(
            [(roles[i]["role"], roles[i]["copy"]) for i in lanes[k]]
            == [("first", 1), ("first", 2), ("second", 1), ("second", 2)],
            "corresponding lanes",
        )
        models[k] = [paths.bank(net, tables, i, tuple(xy)) for i in lanes[k]]
    samples = {}
    summaries = []
    bundles = []
    for bit in range(8):
        first = [p[bit] for p in models["base"]]
        second = [p[bit] for p in models["exchange"]]
        changed = first[0][1]
        a, b = support(first), support(second)
        both = a & b
        mask = 0
        for shared, octet in paths.groups([r[0] for r in first + second]):
            require(shared & mask == 0 and shared & both == shared, "class overlap")
            mask |= shared
            points = [
                paths.margins(group, graphs[k][2])
                for group, k in zip((octet[:4], octet[4:]), panel.SIDES, strict=True)
            ]
            ctrl = min(x[0] for x in points)
            pair = [min(x[1][j] for x in points) for j in (0, 1)]
            bundles.append((shared, octet))
            for word in expand.indices(shared):
                samples[bit, word] = {
                    "bit": bit,
                    "word": word,
                    "control": ctrl,
                    "margin": pair,
                    "individual": points,
                    "class": len(bundles) - 1,
                }
        require(changed == second[0][1] and mask == both, "incomplete overlap")
        measures = {
            "changed": changed,
            "base": a,
            "exchange": b,
            "common": both,
            "lost": a & ~b,
            "gained": b & ~a,
        }
        summaries.append({"bit": bit, **{k: signed(v) for k, v in measures.items()}})
    rows = list(samples.values())
    optimum = best(rows)
    chosen = sorted(samples, key=lambda key: priority(arm, *key))[:8]

    def get(key):
        row = samples[key]
        bit, word = key
        shared, octet = bundles[row["class"]]
        a, b = word % 256, word // 256
        states = [b]
        for _ in range(2):
            states.append((a * xy[0] + states[-1] * xy[1]) % 256)
        require(
            (states[0] ^ states[1]).bit_count() == 1
            and (states[1] ^ states[2]) >> bit & 1,
            "wrong stimulus",
        )
        scored = {}
        for n, k in enumerate(panel.SIDES):
            group = octet[4 * n : 4 * n + 4]
            record = paths.describe_group(
                graphs[k][0], lanes[k], bit, shared, group, graphs[k][2], word, xy
            )
            require(
                record["states"] == states and record["ab"] == [a, b],
                "command identity",
            )
            scored[k] = record["paths"]
        win = min((0, 1), key=lambda j: rank(row, j))
        return {
            **row,
            "lanes": lanes,
            "ab": [a, b],
            "states": states,
            "launch": (states[0] ^ states[1]).bit_length() - 1,
            "paths": scored,
            "winner": win,
            "score_fs": -rank(row, win)[0],
        }

    totals = {
        k: sum(v[k]["count"] for v in summaries) for k in summaries[0] if k != "bit"
    }
    require(
        totals["common"] == len(rows)
        and totals["base"] - totals["lost"] == totals["common"]
        and totals["exchange"] - totals["gained"] == totals["common"],
        "cohort accounting",
    )
    target = get((optimum[2], optimum[3])) if optimum else None
    result = {
        "coefficients": xy,
        "methods": arms[arm]["methods"],
        "classes": len(bundles),
        "totals": totals,
        "by_bit": summaries,
        "target": target,
        "draw": [get(k) for k in chosen],
        "overlap": bool(optimum and optimum[2:] in chosen),
        "eligible": sum(
            min(row["control"], max(row["margin"])) > 50000 for row in rows
        ),
    }
    return result, [samples[k] for k in sorted(samples)]


def signed(x):
    return {"count": x.bit_count(), "mask": digest(x.to_bytes(8192, "little"))}


def compute(fetch=False):
    verify(fetch)
    recount.check()
    arms = recount.read(panel.PANEL)["arms"]
    graphs = {s: network(s, fetch) for s in panel.SIDES}
    layout = {
        s: recount.read(delivery.ROOT / (s + "-report.json"))["gds_sha256"]
        for s in panel.SIDES
    }
    out = {
        "schema": "sv-shared-stimuli-1",
        "physical": False,
        "approved": False,
        "plan": PLAN,
        "gds": layout,
        "controls_fs": {k: v[2] for k, v in graphs.items()},
        "arms": {},
    }
    frame = {}
    for arm in panel.ARMS:
        out["arms"][arm], frame[arm] = panel_counts(arms, arm, graphs)
        print(arm, out["arms"][arm]["totals"], flush=True)
    data = formatted(frame)
    out["population"] = digest(data)
    return formatted(out), data


def verify_row(name, group, rows):
    choices = group["draw"]
    goal = best(rows)
    indices = sorted(rows, key=lambda r: priority(name, r["bit"], r["word"]))[:8]
    require(
        len(rows)
        == len({(q["word"], q["bit"]) for q in rows})
        == group["totals"]["common"]
        and len(choices) == len(indices)
        and bool(group["target"]) == bool(rows)
        and sum(min(r["control"], max(r["margin"])) > 50000 for r in rows)
        == group["eligible"],
        "frame",
    )
    checks = list(zip(choices, indices, strict=True))
    if goal:
        target = group["target"]
        require(
            goal == rank(target, target["winner"])
            and group["overlap"] is (target in choices),
            "target",
        )
        checks.append(
            (
                target,
                next(
                    r
                    for r in rows
                    if r["word"] == target["word"] and r["bit"] == target["bit"]
                ),
            )
        )
    for record, source in checks:
        require(
            all(record[k] == v for k, v in source.items())
            and record["score_fs"] == -rank(record, record["winner"])[0]
            and record["winner"] == min((0, 1), key=lambda w: rank(record, w)),
            "wrong request",
        )
        edges = record["states"]
        require(
            record["word"] == record["ab"][0] + 256 * record["ab"][1]
            and edges[0] == record["ab"][1]
            and edges[0] ^ edges[1] == 1 << record["launch"]
            and (edges[1] ^ edges[2]) >> record["bit"] & 1,
            "wrong transition",
        )
        for n, k in enumerate(panel.SIDES):
            probes = record["paths"][k]
            require(
                record["lanes"][k] == copies(name, k) == [p["lane"] for p in probes],
                "copy order",
            )
            verify_margins(record, n, k, probes)


@lru_cache(maxsize=2)
def corners(k):
    return recount.read(panel.RECORDS / k / "study.json")["corners"]


def verify_margins(record, n, k, probes):
    ref = corners(k)
    terms = [[], []]
    overhead = []
    for c in CORNERS:
        r = [tuple(map(fs, q["timing"][c]["period_ps"])) for q in probes]
        overhead.append(min(x[0] for x in r) - ref[c]["ceiling_fs"])
        for i in (0, 1):
            terms[0].append(r[i + 2][0] - r[i][1])
            terms[1].append(r[i][0] - r[i + 2][1])
    require(
        [min(overhead), list(map(min, terms))] == record["individual"][n],
        "wrong path budget",
    )


def check(live=False, fetch=False, issue=False):
    require(digest((panel.BASE / "shared.md").read_bytes()) == PLAN, "plan identity")
    if live or fetch or issue:
        doc, grid = compute(fetch)
        if issue:
            require(not OUTPUT.exists() and not FRAME.exists(), "selection sealed")
            with FRAME.open("xb") as f:
                f.write(gzip.compress(grid, mtime=0))
            with OUTPUT.open("xb") as f:
                f.write(doc)
        require(
            doc == OUTPUT.read_bytes() and grid == gzip.decompress(FRAME.read_bytes()),
            "selection changed",
        )
    raw = OUTPUT.read_bytes()
    rows = gzip.decompress(FRAME.read_bytes())
    require(digest(raw) == PIN or (issue and PIN is None), "study digest")
    result = json.loads(raw)
    require(
        result["physical"] is result["approved"] is False
        and result["population"] == digest(rows)
        and result["plan"] == PLAN
        and set(result["arms"]) == set(panel.ARMS),
        "source class",
    )
    frame = json.loads(rows)
    for name in panel.ARMS:
        group = result["arms"][name]
        verify_row(name, group, frame[name])
        print(
            name,
            group["totals"],
            group["eligible"],
            group["target"] and group["target"]["score_fs"],
        )
    print("SELECTION", digest(raw))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("live", "fetch", "issue"):
        p.add_argument("--" + flag, action="store_true")
    a = p.parse_args()
    check(a.live, a.fetch, a.issue)
