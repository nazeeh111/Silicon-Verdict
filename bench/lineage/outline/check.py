"""Audit the locked shape transfer, all signed paths, device tests and costs."""

import argparse
import gzip
import json
from decimal import Decimal
from fractions import Fraction

from manufacturing import monitor
from manufacturing import monitor_devices as md
from manufacturing.records import REPOSITORY, digest, formatted, require, tree
from scripts.archive_run import OUTLINE_FILES, OUTLINE_TIMES

from .. import endpoints, receipts, screen
from ..period import check as setup
from ..pulses import check as active
from ..stored import check as stored
from ..stored import inventory, replay
from . import devices, predict, sources, stage, templates, timing

SHAPE = "2x2"
DEST = sources.BASE / SHAPE
REV = "ae01dcae76ed78c7f6b458b002535cdb3ce79b61"
GATES = "a586b6f8ded673f312c85db3d8741d10f8c694e0764554e41d58dfe14d655557"
FORECAST = "bb7a45a3ed7b9ace5bf8f74056ee082bcf19dee3ff788fccbcadefc0dc28a5d3"
RUN = "db7706bff6032d0b1c9f3eb52d8e340c7ace0d758fd6ba12a0f2aaf2ad71c7c5"
LAYOUT = "23e47ff5223e0c4cc1e19be80d59fd1519d83ad3d8437780a79ef0493b8059fe"
REFERENCE = "cf426794227e7e40ceb09a7522e2e6d0154fbb5bc00bd6cb71ac7b42dbb781dd"
EVIDENCE = {
    "outline-check": (
        "49388904805",
        "a193a55987d375c51d68f27f9e34f9fc27fb6598",
        "6c7636b58d9ef382a131b44b281ee2553f05ab36c07f6aae5653c2219c81f2e0",
        OUTLINE_TIMES,
    ),
    "outline-devices": (
        "49388910402",
        "42a0e8fc4bcb25c24e38a7a8ff16c777d104e615",
        "09de987447ad23d33730db08642fed53e17bb28eb960dbd2b63a406a40492941",
        OUTLINE_FILES,
    ),
}


def document(path, seal):
    body = path.read_bytes()
    require(digest(body) == seal, "different " + path.name)
    return json.loads(body)


def inventory_for(label, raw=False, fetch=False):
    run, sha, seal, names = EVIDENCE[label]
    meta = document(DEST / (label + "-receipt.json"), seal)
    roster = meta["files"]
    require(
        meta["head_sha"] == REV
        and meta["path"] == ".github/workflows/" + label + ".yml"
        and meta["conclusion"] == "success"
        and meta["run_attempt"] == 1
        and roster.keys() == names
        and meta["html_url"] == REPOSITORY + "/actions/runs/" + run
        and len(meta["artifacts"]) == 1
        and meta["artifacts"][0]["selected"] == len(roster),
        "build identity",
    )
    archive = {}
    if raw or fetch:
        archive = tree(sha, fetch)
        require(
            digest(archive.pop("manifest.json")) == seal
            and archive.pop("README.md")
            and {k: digest(data) for k, data in archive.items()} == roster,
            "unrecorded artifact",
        )
    return roster, archive


def construction(raw=False, fetch=False):
    index, _ = inventory_for("outline-devices", raw, fetch)
    area = document(DEST / "layout.json", LAYOUT)
    origin = document(DEST / "run.json", RUN)
    require(
        origin["run"] == sources.RUNS[SHAPE]
        and area["run"] == REPOSITORY + "/actions/runs/" + origin["run"],
        "wrong original",
    )
    label = "outline_" + SHAPE
    folder = DEST / "devices"
    reports = {
        k: receipts.read(index, folder / (k + ".json"), label + "/" + k + ".json")
        for k in md.FILES
    }
    require(not index, "unaccounted device record")
    data = md.devices.check(area, *(reports[k] for k in md.devices.FILES), label=label)
    gds = None
    if raw or fetch:
        layout, files = sources.inspect(SHAPE, fetch)
        require(area == layout, "different layout")
        gds = files[md.devices.GDS]
    md.fill.verify_result(folder, gds, folder, label, stage.ROOT / "plan.md")
    return {
        **devices.summarize(SHAPE, reports["density"]),
        "original_markers": reports["drc"]["markers"],
        "original_calls": data["placed"],
    }


def caps(shape, plan, implementation):
    require(plan["duty_floor_fs"] == active.audit_groups(plan["logic"]), "width floor")
    hold = {}
    for c, r in implementation["timing"].items():
        t = r["held"]
        screen.signs(t)
        hold[c] = min(screen.fs(q["min"]) for q in t["paths_ps"].values()) - 1
    require(
        set(hold) == set(screen.CORNERS) and implementation["tiles"] == shape,
        "missing corner",
    )
    plan["hold_fs"] = hold


def max_delays(plan, raw):
    rows = json.loads(raw)
    _, links, queries = replay.requests(plan)
    values = {}
    for label, pair in links.items():
        text = rows[pair["max"]]
        descriptor = queries[pair["max"]][0]
        value = setup.retime(text, descriptor)
        if value["status"] == "exact":
            (row,) = json.loads(text, parse_float=Decimal)["checks"]
            relative = (
                Decimal(row["data_arrival_time"])
                - Decimal(row["target_clock_path"][-1]["arrival"])
                - Decimal(row["crpr"])
            )
            v = relative * 10**15
            require(
                abs(
                    v
                    + Decimal(row["margin"]) * 10**15
                    + active.ALLOWANCE
                    - value["required_fs"]
                )
                < 10,
                "unmatched setup",
            )
            value["arrival_fs"] = int(v.to_integral_value())
        values[label] = value
    return values


def alternative(raw, fetch):
    index, member = inventory_for("outline-check", raw, fetch)
    pre = "outline-study/" + SHAPE + "/reports/"
    plan, seal = predict.registered(SHAPE)
    require(seal == FORECAST, "changed footprint prediction")
    original = document(DEST / "layout.json", LAYOUT)
    data = receipts.read(
        index, DEST / "implementation.json", pre + "implementation.json"
    )
    checks = timing.validate_impl(SHAPE, original, data)
    ledger = receipts.read(index, DEST / "timing.json", pre + "timing.json")
    with gzip.open(DEST / "paths.json.gz", "rb") as f:
        paths = f.read(32_000_000)
    prefix = "audit/experiments/outline_" + SHAPE + "/"
    require(
        digest(paths) == index.pop("audit/" + pre + "paths.json")
        and len(index) == 27
        and all(k.startswith(prefix) for k in index),
        "path coverage",
    )
    require(
        plan["gds_sha256"] == data["gds_sha256"]
        and plan["netlist_sha256"] == data["netlist_sha256"],
        "different gates",
    )
    if raw or fetch:
        layout, files = sources.inspect(SHAPE, fetch)
        require(
            layout == original
            and checks == endpoints.recount(data, files, member, prefix, shape=SHAPE),
            "endpoint check",
        )
    pairs, counts = stored.checked_reports(
        SHAPE, plan, data["netlist_sha256"], ledger, paths, GATES, seal
    )
    caps(SHAPE, plan, data)
    return plan, pairs, counts, checks, max_delays(plan, paths)


def reference(raw, fetch):
    base, plans, ref = inventory.validate(raw, fetch)
    plan = plans["later"]
    index = receipts.sources("stored", raw, fetch)
    pairs, counts = stored.read("later", plan, index, ref["later"]["netlist_sha256"])
    with gzip.open(stored.HERE / "later-paths.json.gz", "rb") as f:
        paths = f.read(32_000_000)
    points = max_delays(plan, paths)
    plan["duty_floor_fs"] = base["later"]["duty_floor_fs"]
    for k, row in plan["comparisons"].items():
        row["evaluations"] = base["later"]["comparisons"][k]["evaluations"]
    data = monitor.validated(raw, fetch)["later"]
    caps("1x2", plan, data)
    return plan, pairs, counts, screen.outline(data), points


def contrast(plan, pairs, values, targets):
    results = {}
    for key, row in plan["comparisons"].items():
        cases = {}
        require(
            set(row["chosen"]) == set(targets[key]) == set(inventory.METHODS),
            "arm roster",
        )
        for method, entry in row["chosen"].items():
            if entry is None:
                require(row["evaluations"][method] is None, "unmatched missing chain")
                cases[method] = None
                continue
            spec = targets[key][method]
            z = row["evaluations"][method]
            require(
                z["order"] == entry["prediction"]["order"] == spec["order"]
                and row["lanes"] == spec["lanes"]
                and all(
                    entry[k] == spec[k]
                    for k in ("initial", "flipped", "output", "stimulus")
                ),
                "retuned probe",
            )
            score = inventory.compare(
                [z["sdf"]], plan["duty_floor_fs"], plan["hold_fs"], z["order"]
            )
            require(
                z.get("forecast", score) == score
                and z.get("unguarded_width_fs", score["0"]["width_fs"])
                == score["0"]["width_fs"],
                "altered forecast",
            )
            z["forecast"] = score
            interval = stored.trial(plan, key, method, entry, pairs)
            guarded = active.verdict(row, method, key, values, plan["duty_floor_fs"])
            cases[method] = {"stored": interval, "guarded": guarded}
        results[key] = cases
    require(results.keys() == targets.keys(), "unexamined task")
    return results


def totals(cases, method):
    keep = [v[method] for v in cases.values() if v[method] is not None]
    require(len(cases) == 4, "denominator")

    def count(test, view, r, g):
        return sum(
            row[test][view] is not None
            and (
                row[test][view][g]["uncertainty"][r]["passes"]
                if g
                else row[test][view]["sensitivity"][r]["qualifies"]
            )
            for row in keep
        )

    return {
        "proposed": 4,
        "proved": len(keep),
        "paired": sum(x["stored"]["joint"] is not None for x in keep),
        "views": {
            view: {
                r: {
                    g or "guarded": count("stored" if g else "guarded", view, r, g)
                    for g in ("0", "250", None)
                }
                for r in ("0", "25", "50")
            }
            for view in ("joint", "sta", "sdf")
        },
    }


def price_entry(candidates, price):
    return {
        k: {
            "successful": v,
            "per_euro": [Fraction(v, price).numerator, Fraction(v, price).denominator],
        }
        for k, v in candidates.items()
    }


def evaluate(raw=False, fetch=False):
    prior = stage.locked()
    supported = templates.verify()
    require(supported == {"1x2", "2x2"}, "matrix has changed")
    board = {}
    frozen = document(stored.HERE / "result.json", REFERENCE)
    for shape, design in prior["designs"].items():
        price = design["three_kit_estimate_eur"]
        count = dict.fromkeys(inventory.METHODS, 0)
        if shape not in supported:
            board[shape] = {
                "status": "missing_digital_template",
                "run": sources.RUNS[shape],
                "price": price,
                "score": price_entry(count, price),
            }
            continue
        if shape == "1x2":
            trial = reference(raw, fetch)
            root = monitor.STORE / "later/devices"
            fill = document(
                root / "density.json",
                "53063146d7d1435bbadb9df19e06049d232b331fc6e6060ddf9865612680843b",
            )
            density = devices.summarize(shape, fill)
        else:
            trial = alternative(raw, fetch)
            density = construction(raw, fetch)
        plan, pairs, queries, screening, points = trial
        cases = contrast(plan, pairs, points, prior["cases"])
        if shape == "1x2":
            require(
                all(
                    v["stored"] == frozen["probes"][k][m]
                    for k, items in cases.items()
                    for m, v in items.items()
                ),
                "reference mismatch",
            )
        results = {m: totals(cases, m) for m in inventory.METHODS}
        count = {m: v["views"]["joint"]["25"]["0"] for m, v in results.items()}
        limited = {
            entry["task"]: next(
                q["blocked"] for q in entry["screens"] if q["radius_ps"] == 25
            )
            for entry in screening["diagnostics"]["held"]["banks"]
        }
        board[shape] = {
            "status": "pre_fill_timing_and_separate_geometry",
            "price": price,
            "score": price_entry(count, price),
            "diagnostic": density,
            "queries": queries,
            "static_blocked_lanes_at_25ps": limited,
            "comparisons": cases,
            "methods": results,
        }
        print(
            shape,
            limited,
            count,
            "strict diagnostic",
            density["strict_construction"],
            flush=True,
        )

    def cheapest(strict):
        return next(
            (
                shape
                for shape in stage.SIZES
                if board[shape]["score"]["stored"]["successful"]
                and (not strict or board[shape]["diagnostic"]["strict_construction"])
            ),
            None,
        )

    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "registry": stage.LOCK,
        "shapes": board,
        "least_cost_prefill": cheapest(False),
        "least_cost_with_strict_copy": cheapest(True),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("raw", "fetch", "write"):
        ap.add_argument("--" + k, action="store_true")
    args = ap.parse_args()
    require(not args.write or args.raw or args.fetch, "verify raw before release")
    record = evaluate(args.raw or args.fetch, args.fetch)
    path = stage.ROOT / "result.json"
    if args.write:
        with path.open("xb") as f:
            f.write(formatted(record))
    require(path.read_bytes() == formatted(record), "changed outline result")
    print(
        "Cheapest",
        record["least_cost_prefill"],
        "with strict copy",
        record["least_cost_with_strict_copy"],
    )
