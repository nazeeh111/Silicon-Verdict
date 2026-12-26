"""Compare two requested placements with the original, preserving exact repeats."""

import argparse
import csv
import io
import json
import zlib
from collections import Counter

from asic.carryjoint.trials import PREFIX, put
from asic.carryspan import timing
from asic.recurrence import archives
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.devices.sources import GDS, PNL
from manufacturing.records import digest, formatted, norm, normalize_gds, require, tree

from .. import audit as baseline
from .. import delivery as original
from .. import judge
from . import delivery

PIN = {
    "run": "51940851539",
    "commit": "594431c28f327fce9cba45e9ad88399a99dbff73",
    "manifest_sha256": "8bc515955d9f2aaf8654cb89c645be84e542653edc85cd14e5453f15eb53874c",
}
SHA = "53736748b99f9d4b5f033be53eb5ac20c920021d"
SIGNS = ("rise", "fall")
KINDS = ("arithmetic", "bypass")
METHODS = ("default", "skip8")


def inputs(pair, pin, source, raw, fetch):
    stage = pair.stage
    folder = stage.HERE / "records"
    receipt = json.loads((folder / "receipt.json").read_bytes())
    job = f"feedback-density{stage.TARGET}"
    doc = archives.check(receipt, job)
    names = [f"{m}-{k}.json" for m in stage.MODES for k in ("delivery", "logic")]
    names += [
        f"{m}-{c}.{ext}"
        for m in stage.MODES
        for c in CORNERS
        for ext in ("json", "rpt")
    ]
    require(
        receipt["pin"] == pin
        and doc["head_sha"] == source
        and digest(formatted(doc)) == pin["manifest_sha256"]
        and set(doc["files"]) == {PREFIX + n for n in names},
        "wrong timing receipt",
    )
    files = archives.raw(receipt, job, fetch) if raw else {}

    def take(name):
        payload = zlib.decompress((folder / (name + ".z")).read_bytes())
        key = PREFIX + name
        require(
            digest(payload) == doc["files"][key] and (not raw or payload == files[key]),
            "bad evidence " + name,
        )
        return json.loads(payload)

    return take, files


def proof(doc, logic, mode, pair, mapped):
    stage = pair.stage
    pair.validate(mode, doc["pin"])
    require(
        doc["physical"]
        is doc["approved_for_submission"]
        is doc["qualified_for_hardware"]
        is False
        and doc["decision"] == "HOLD"
        and doc["schema"] == "sv-carrytile-delivery-1"
        and doc["mode"] == mode
        and doc["kit_sha256"] == pair.KITS[mode]
        and doc["target_density"] == stage.TARGET
        and doc["plan"] == stage.PLAN
        and doc["gate_result"] == stage.SIGNATURE
        and doc["projects"] == pair.LOCK
        and doc["applied_max_fanout"] == 10
        and doc["electrical_exception"] is False
        and doc["fanout"]["violations"] == 0
        and len(doc["prechecks"]) == 10
        and len(doc["placement"]["state_origins_nm"]) == 142
        and len(doc["placement"]["calibration_origins_nm"]) == 143
        and doc["placement"]["extent_nm"] == [202080, 154980],
        "layout admission",
    )
    require(
        all(doc["sdf_records"][k][2:] == [284, 284] for k in CORNERS)
        and doc["setup_slack_ns"] > 0
        and doc["hold_slack_ns"] > 0,
        "SDF or slack",
    )
    rel = doc["relation"]
    require(
        logic["physical"] is logic["approved"] is False
        and logic["schema"] == f"sv-{stage.TARGET}-logic-1"
        and logic["manifest"] == pair.LOCK
        and logic["mode"] == mode
        and logic["routed"] == {**rel, "topology": doc["registers"]}
        and len(rel["mutants"]) == 9
        and (rel["registers"], rel["free"], rel["outputs"]) == (142, 161, 24)
        and rel["net"] == doc["net_sha256"]
        and rel["mode"] == mode
        and all(
            logic[k] == mapped[k]
            for k in ("program", "liberty", "relation", "mapped_um2")
        )
        and logic["tests"]
        == [*mapped["tests"], baseline.test("routed", "routed.v", rel["net"])]
        and len(logic["tests"]) == 4,
        "different logic, proof or scoreboard",
    )


def motion(points, reference):
    moves = []
    flips = 0
    changed = 0
    for (a, b, o), (x, y, p) in zip(points, reference, strict=True):
        delta = abs(a - x) + abs(b - y)
        moves.append(delta)
        flips += int(o != p)
        changed += int(o != p or delta > 0)
    return {
        "count": len(points),
        "changed": changed,
        "orientation_changes": flips,
        "moved": sum(v > 0 for v in moves),
        "total_l1_nm": sum(moves),
        "max_l1_nm": max(moves),
    }


def geometry(new, old):
    a, b = new["placement"], old["placement"]
    require(
        new["methods"] == old["methods"] and set(new["methods"]) == set(METHODS),
        "method order",
    )
    x, y = a["calibration_origins_nm"], b["calibration_origins_nm"]
    require(x.keys() == y.keys(), "calibration identity")
    out = {
        "def_equal": a["def_sha256"] == b["def_sha256"],
        "state": motion(a["state_origins_nm"], b["state_origins_nm"]),
        "calibration": motion([x[k] for k in sorted(x)], [y[k] for k in sorted(x)]),
        "gate_netlist_equal": new["net_sha256"] == old["net_sha256"],
        "gds_bytes_equal": new["gds_sha256"] == old["gds_sha256"],
        "warnings": new["reported_warning_codes"],
        "prechecks": len(new["prechecks"]),
    }
    for k in ("logic_cells", "signal_route_um", "cell_utilization"):
        out[k] = [old[k], new[k]]
    out["repair_delays"] = [obj["registers"]["repair_delays"] for obj in (old, new)]
    out["distinct_placement"] = out["state"]["changed"] > 0
    return out


def streams(mode, doc, pair, fetch):
    previous = original.read(mode, fetch)
    current, files = pair.inspect(mode, fetch)
    require(formatted(current[0]) == formatted(doc), "routed replay")
    first = tree(previous[0]["pin"]["evidence"])
    require(
        digest(first[GDS]) == previous[0]["gds_sha256"]
        and digest(files[GDS]) == doc["gds_sha256"],
        "GDS source",
    )
    result = {"powered_netlist_equal": files[PNL] == first[PNL]}
    for label, before, after in [
        ("tile.gds", first[GDS], files[GDS]),
        ("tile.spef", previous[3], current[3]),
        *[
            (corner + ".sdf", previous[4][corner], current[4][corner])
            for corner in CORNERS
        ],
    ]:
        left, right = norm(label, before), norm(label, after)
        result[label] = {
            "equal_ignoring_dates": left == right,
            "exact": before == after,
            "normalized_sha256": [digest(left), digest(right)],
        }
    result["gds_date_records"] = [
        normalize_gds(body)[1] for body in (first[GDS], files[GDS])
    ]
    return result


def context(mode, c, doc, frame, ref, stats):
    data = frame["unrestricted"]
    require(
        data["rest"] == 142
        and data["echo"] == 2
        and not data["fanout_violations"]
        and min(data["hold_slack_fs"], data["setup_slack_fs"]) > 0,
        "clock or hold violation",
    )
    methods = doc["methods"]
    now = {s: judge.view(methods, frame, s, stats) for s in SIGNS}
    past = {s: judge.view(methods, ref, s, Counter()) for s in SIGNS}
    row = {
        "mode": mode,
        "corner": c,
        "same_frame": int(frame == ref),
        "hold_fs": data["hold_slack_fs"],
        "setup_fs": data["setup_slack_fs"],
        "control_fs": data["control_fs"],
    }
    for s in SIGNS:
        for field in ("first_fs", "last_fs", "min_step_fs"):
            row[f"{s}_{field}"] = now[s][field]
        for k in KINDS:
            for m in METHODS:
                key = f"{s}_{k}_{m}"
                result = now[s][k][m]
                row[key + "_fs"] = result["peak_fs"]
                row[key + "_change_fs"] = result["peak_fs"] - past[s][k][m]["peak_fs"]
                row[key + "_margin_fs"] = result["margin_fs"]
                row[key + "_bits"] = " ".join(map(str, result["peak_bits"]))
    for method in METHODS:
        latest, original_peak = [
            max(table[s]["arithmetic"][method]["peak_fs"] for s in SIGNS)
            for table in (now, past)
        ]
        row[method + "_fs"] = latest
        row[method + "_change_fs"] = latest - original_peak
    row["direct_minus_skip8_fs"] = row["default_fs"] - row["skip8_fs"]
    row["gap_change_fs"] = row["default_change_fs"] - row["skip8_change_fs"]
    row["prediction_met"] = int(row["direct_minus_skip8_fs"] > 50000)
    return row


def compare(pair, pin, source, *, raw=False, fetch=False, record=False):
    require(not fetch or raw, "use --raw with --fetch")
    if raw:
        verify(fetch)
    stage = pair.stage
    take, files = inputs(pair, pin, source, raw, fetch)
    prior, _ = baseline.summaries("carrybase", raw=raw, fetch=fetch)
    logic, _ = baseline.evidence(
        "logic",
        [m + "-logic.json" for m in baseline.stage.MODES] + ["tile-screen.json"],
        raw=raw,
        fetch=fetch,
    )
    rows = []
    stats = Counter()
    places = {}
    for mode in stage.MODES:
        doc = take(mode + "-delivery.json")
        proof(doc, take(mode + "-logic.json"), mode, pair, logic(mode + "-logic.json"))
        places[mode] = geometry(doc, baseline.document(mode))
        print(mode, places[mode], flush=True)
        if raw:
            results = streams(mode, doc, pair, fetch)
            print(mode, "normalized", results, flush=True)
            if stage.TARGET == 78:
                require(
                    all(
                        results[k]["equal_ignoring_dates"]
                        for k in ("tile.gds", "tile.spef", "ff.sdf", "tt.sdf", "ss.sdf")
                    )
                    and results["powered_netlist_equal"],
                    "unexpected stream change",
                )
        for c in CORNERS:
            stem = f"{mode}-{c}"
            frame = take(stem + ".rpt")
            if raw:
                actual = timing.decode(
                    json.loads(files[PREFIX + stem + ".json"]), mode, c, doc
                )
                require(formatted(actual) == formatted(frame), "raw timing mismatch")
            row = context(mode, c, doc, frame, prior[mode][c], stats)
            print(
                mode, c, row["direct_minus_skip8_fs"], row["gap_change_fs"], flush=True
            )
            rows.append(row)
    require(
        len(rows) == 6
        and stats["views"] == 12
        and stats["arithmetic_maxima"] == stats["bypass_maxima"] == 24,
        "partial panel",
    )
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    data = buf.getvalue().encode("ascii")
    report = {
        "schema": "sv-placement-comparison-1",
        "plan": stage.PLAN,
        "receipt": pin,
        "target": stage.TARGET,
        "baseline": 76,
        "placements": places,
        "contexts": digest(data),
        "counts": dict(stats),
        "over_50ps": sum(r["prediction_met"] for r in rows),
        "identical_frames": sum(r["same_frame"] for r in rows),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    for name, payload in (
        ("contexts.csv", data),
        ("comparison.json", formatted(report)),
    ):
        put(stage.HERE / "records" / name, payload, record)
    print(dict(stats), report["over_50ps"], "of six. HOLD.")
    return report


def main(pair, pin, source):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    compare(pair, pin, source, **vars(cli.parse_args()))


if __name__ == "__main__":
    main(delivery, PIN, SHA)
