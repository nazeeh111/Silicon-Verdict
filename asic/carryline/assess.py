"""Recover the registered timing questions from the six extracted views."""

import argparse
import csv
import json
from io import StringIO
from itertools import combinations, pairwise

from asic.recurrence import archives
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from . import timing as t
from .delivery import RECORDS, RUNS
from .stage import PROGRAMS as METHODS
from .stage import digest, require

PANEL = RECORDS / "timing"
JOB = "feedback-carryline"
ARCHIVE = "392a5ae5426a65833d4a0592c31e70f2a0e9ef60"
RUN = "50569833263"
REVISION = "2f475399e119d3356e7b6107c7d32de7a38ba5e6"
PREFIX = "audit/carryline-reports/"
RADIUS = 25_000


def filenames():
    return [f"{m}-{c}.rpt" for m in RUNS for c in CORNERS]


def archive(record, raw, fetch):
    if record or raw or fetch:
        from characterization.library import verify

        verify(fetch)
    if record:
        receipt, data = archives.seal(RUN, ARCHIVE, JOB)
        reports = {name: json.loads(data[PREFIX + name]) for name in filenames()}
    else:
        reports, receipt = archives.read(JOB, filenames(), prefix=PREFIX, root=PANEL)
        data = archives.raw(receipt, JOB, fetch) if raw or fetch else {}
    require(
        receipt["pin"]["commit"] == ARCHIVE
        and receipt["pin"]["run"] == RUN
        and receipt["manifest"]["head_sha"] == REVISION
        and set(receipt["manifest"]["files"])
        == {PREFIX + k[:-4] + e for k in filenames() for e in (".rpt", ".json")},
        "wrong observation archive",
    )
    groups = {}
    for mode in RUNS:
        doc = json.loads((RECORDS / (mode + ".json")).read_bytes())
        groups[mode] = {}
        for corner in CORNERS:
            key = f"{mode}-{corner}.rpt"
            details = reports[key]
            if data:
                original = json.loads(data[PREFIX + key[:-4] + ".json"])
                require(
                    t.decode(original, mode, corner, doc) == details,
                    "different raw interpretation",
                )
            groups[mode][corner] = details
    if record:
        archives.retain(receipt, JOB, data, filenames(), prefix=PREFIX, root=PANEL)
    return groups


def endpoint(rows, i):
    v = rows[i]
    require(
        v["end"] == i and type(v["period_fs"]) is int and 0 < v["period_fs"] < t.PERIOD,
        "invalid endpoint",
    )
    return v


def winner(cost):
    return sorted(k for k, v in cost.items() if v == min(cost.values()))


def contrast(cost):
    return {a + "/" + b: cost[b] - cost[a] for a, b in combinations(METHODS, 2)}


def compare_costs(values, radius=RADIUS):
    require(
        set(values) == set(METHODS) and all(type(u) is int for u in values.values()),
        "cost census",
    )
    best = min(values.values())
    gap = contrast(values)
    return {
        "cost_fs": values,
        "winners": winner(values),
        "excess_fs": {m: v - best for m, v in values.items()},
        "gap_fs": gap,
        "opposing_radius_fs": radius,
        "strict": {k: abs(v) > 2 * radius for k, v in gap.items()},
        "can_win": sorted(k for k, v in values.items() if v <= best + 2 * radius),
    }


def reversals(first, second):
    a, b = first["gap_fs"], second["gap_fs"]
    return {
        k: {
            "first_fs": a[k],
            "second_fs": b[k],
            "strict": first["strict"][k] and second["strict"][k],
        }
        for k in a
        if a[k] * b[k] < 0
    }


def score(data, methods):
    require(
        len(methods) == 8 and all(methods.count(m) == 2 for m in METHODS),
        "unbalanced layout",
    )
    base = data["unrestricted"]
    exported = []
    signs = {}
    for edge in t.DIRECTIONS:
        main, ctrl = data["arithmetic"][edge], data["bypass"][edge]
        require(
            len(main) == len(ctrl) == 272
            and main[256:] == ctrl[256:]
            and [k["end"] for k in main[256:]] == list(range(298, 314)),
            "tap correspondence",
        )
        taps = [q["period_fs"] for q in main[256:]]
        bad = [k + 110 for k, (u, v) in enumerate(pairwise(taps)) if u >= v]
        fork = {s["last_stage_fs"] for b in [main, ctrl] for s in b[:256]}
        branch = {s["branch_fs"] for b in [main, ctrl] for s in b[:256]}
        require(len(fork) == len(branch) == 1, "unmatched prefix")
        fork, branch = fork.pop(), branch.pop()
        require(0 < fork < branch, "wrong fork transit")
        local = []
        for i in range(256):
            x, y = endpoint(main, i), endpoint(ctrl, i)
            a, b = x["period_fs"], y["period_fs"]
            local.append(
                {
                    "edge": edge,
                    "lane": i // 32,
                    "bit": i % 32,
                    "method": methods[i // 32],
                    "arithmetic_fs": a,
                    "bypass_fs": b,
                    "paired_fs": a - b,
                    "fork_fs": fork,
                    "branch_fs": branch,
                    "residual_fs": a - fork,
                    "arithmetic_holds": len(x["hold_cells"]),
                    "bypass_holds": len(y["hold_cells"]),
                    "arithmetic_edge": "rise" if x["end_direction"] == "0" else "fall",
                    "bypass_edge": "rise" if y["end_direction"] == "0" else "fall",
                    "arithmetic_sha256": x["path"],
                    "bypass_sha256": y["path"],
                }
            )
        exported.extend(local)

        def high(field, bit=None, subset=local):
            return {
                k: max(
                    q[field]
                    for q in subset
                    if q["method"] == k and (bit is None or q["bit"] == bit)
                )
                for k in METHODS
            }

        bit31 = compare_costs(high("arithmetic_fs", 31))
        line = compare_costs(high("bypass_fs", 31))
        corrected = compare_costs(high("paired_fs", 31), 2 * RADIUS)
        separate = compare_costs(
            {k: bit31["cost_fs"][k] - line["cost_fs"][k] for k in METHODS}, 2 * RADIUS
        )
        require(
            all(separate["cost_fs"][k] <= corrected["cost_fs"][k] for k in METHODS),
            "unpaired bound",
        )
        signs[edge] = {
            "fork_fs": fork,
            "branch_fs": branch,
            "taps_fs": taps,
            "nonascending_after": bad,
            "full": compare_costs(high("arithmetic_fs")),
            "after_fork": compare_costs(high("residual_fs")),
            "bit31": bit31,
            "bypass_bit31": line,
            "paired": corrected,
            "separate": separate,
            "raw_vs_paired": reversals(bit31, corrected),
            "separate_vs_paired": reversals(separate, corrected),
        }

    def worst(field):
        return compare_costs(
            {k: max(v[field] for v in exported if v["method"] == k) for k in METHODS}
        )

    primary = worst("arithmetic_fs")
    levels = primary["cost_fs"]
    top, best = max(levels.values()), min(levels.values())
    primary["ratio_to_min"] = {k: v / best for k, v in levels.items()}
    primary["regret"] = {k: (v - best) / best for k, v in levels.items()}
    primary["positive_excess_bounds_fs"] = {
        k: [
            max(0, v - min(w for key, w in levels.items() if key != k) - 2 * RADIUS),
            max(0, v - min(w for key, w in levels.items() if key != k) + 2 * RADIUS),
        ]
        for k, v in levels.items()
    }
    primary["maximizers"] = {
        k: [
            [r["edge"], r["lane"], r["bit"]]
            for r in exported
            if r["method"] == k and r["arithmetic_fs"] == levels[k]
        ]
        for k in METHODS
    }
    residual = worst("residual_fs")
    return {
        "full": primary,
        "after_fork": residual,
        "fork_changes": reversals(primary, residual),
        "signs": signs,
        "controls": base,
        "max_fs": top,
        "band": 20_000_000 <= top <= 100_000_000 and base["control_fs"] < top,
        "over_controls_fs": top - base["control_fs"],
        "neural_slower": levels["neural"] > levels["skip8"],
        "direct_minus_stagger_fs": levels["default"] - levels["stagger"],
    }, exported


def assess(groups):
    rows = []
    require(set(groups) == set(RUNS), "layouts")
    out = {
        "schema": "sv-carryline-assessment-1",
        "physical": False,
        "approved": False,
        "status": "HOLD",
        "timing_source": ARCHIVE,
        "radius_fs": RADIUS,
        "layouts": {},
    }
    for m, views in groups.items():
        desc = json.loads((RECORDS / (m + ".json")).read_bytes())
        require(set(views) == set(CORNERS), "incomplete corners")
        rec = {"fanout": desc["fanout"], "corners": {}}
        for c in CORNERS:
            v, r = score(views[c], desc["methods"])
            require(
                len(v["controls"]["fanout_violations"]) == desc["fanout"]["violations"],
                "fanout exception changed",
            )
            rec["corners"][c] = v
            rows.extend({"layout": m, "corner": c, **u} for u in r)
        out["layouts"][m] = rec
    first, second = [v["corners"] for v in out["layouts"].values()]
    allviews = [v for x in (first, second) for v in x.values()]
    signs = [s for v in allviews for s in v["signs"].values()]
    require(
        len(rows) == 3072 and len(signs) == 12 and len(allviews) == 6,
        "wrong design count",
    )
    count = sum(bool(r["nonascending_after"]) for r in signs)
    out["hypotheses"] = {
        "skip8_typical": all(
            "skip8" in x["tt"]["full"]["winners"] for x in (first, second)
        ),
        "neural_slower_all": all(v["neural_slower"] for v in allviews),
        "band_and_controls": all(v["band"] for v in allviews),
        "under_seven": count < 7,
    }
    out["nonascending"] = count
    out["contrasts"] = {
        k: sum(len(s[k]) for s in signs)
        for k in ("raw_vs_paired", "separate_vs_paired")
    }
    out["layout_reversals"] = {
        c: reversals(first[c]["full"], second[c]["full"]) for c in CORNERS
    }
    out["max_both_layouts"] = {
        c: compare_costs(
            {
                k: max(first[c]["full"]["cost_fs"][k], second[c]["full"]["cost_fs"][k])
                for k in METHODS
            }
        )
        for c in CORNERS
    }
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = stream.getvalue().encode()
    out["csv_sha256"] = digest(raw)
    return out, raw


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    choice.add_argument("--raw", action="store_true")
    choice.add_argument("--fetch", action="store_true")
    opts = cli.parse_args()
    summary, table = assess(archive(opts.record, opts.raw, opts.fetch))
    for name, body in (
        ("assessment.json", formatted(summary)),
        ("endpoint_pairs.csv", table),
    ):
        path = RECORDS / name
        if opts.record:
            with path.open("xb") as stream:
                stream.write(body)
        require(path.read_bytes() == body, "different assessment " + name)
    print("Static model", summary["hypotheses"], "HOLD")
    for mode, result in summary["layouts"].items():
        tt = result["corners"]["tt"]["full"]
        print(
            mode,
            tt["cost_fs"],
            tt["winners"],
            result["fanout"]["violations"],
            "fanout exceptions",
        )
    print("Rechecked 3,072 endpoint pairs", summary["csv_sha256"])
