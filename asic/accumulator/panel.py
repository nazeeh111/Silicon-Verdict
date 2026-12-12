"""Recompute signed decisions and export the locked, paired implementation study."""

import argparse
from contextlib import redirect_stdout
import csv
import io
import json
import sys

from manufacturing.comparison import ARMS, CORNERS
from manufacturing.records import digest, formatted, require, tree
from . import study, devices, placement
from .paths import legacy
from .policies import check, EXTENSION
from .stage import BASE, ROOT


def read(path):
    return json.loads((BASE / path).read_bytes())


def first_reports(fetch=False):
    corrections = read("correction.json")
    require(set(corrections) == set(EXTENSION), "reporting erratum coverage")
    changed = 0
    for key, receipt in corrections.items():
        folder = BASE / key
        published = read(key + "/manifest.json")
        result = read(key + "/selection.json")
        require(
            published["files"]["audit/selection.json"] == receipt["new_sha256"],
            "wrong reporting revision",
        )
        if fetch is not None:
            original = tree(receipt["archive"], fetch)
            d = json.loads(original["manifest.json"])
            require(
                d["html_url"] == receipt["source"]
                and d["head_sha"] == receipt["revision"]
                and receipt["old_sha256"] == digest(original["audit/selection.json"]),
                "different initial records",
            )
            for name in ("design", "trials", "paths", "reports"):
                first = original["audit/" + name + ".json"]
                later = (folder / (name + ".json")).read_bytes()
                if first != later:
                    require(
                        name in ("trials", "reports")
                        and study.unpack(json.loads(first))
                        == study.unpack(json.loads(later)),
                        "changed physical or path result",
                    )
        for arm in receipt["corrected"]:
            r = result["outcomes"]["prospective"][arm]
            require(
                set(r) == {"available", "status", "stimulus", "target", "direction"}
                and r["status"] == "no_joint_witness"
                and r["available"] is False,
                "erratum scope",
            )
            for metric in ("score_fs", "clears_25ps"):
                r[metric] = read("lock.json")["trials"][arm][metric]
            changed += 1
        require(
            receipt["old_sha256"] == digest(formatted(result)),
            "more than the reported fields changed",
        )
    return changed


def result(mode, arm, question, item, trial, paths, limits, cell_set):
    target = {k: trial[k] for k in ("stimulus", "target", "direction")}
    for k, v in target.items():
        require(item[k] == v, "changed test identity")
    row = dict(**target, available=item["available"], stage=question, arm=arm)
    if not item["available"]:
        require(
            not set(item)
            & {"clears_25ps", "score_fs", "gap_fs", "control_gap_fs", "sdf_pair_fs"},
            "copied scores on unsupported path",
        )
        return dict(row, status=item["status"], strict_pass=False, sdf_pass=False)
    lane_ids = ARMS[arm]
    require([p["lane"] for p in item["paths"]] == list(lane_ids), "different lanes")
    cones = [[s[3].split("/")[0] for s in p["path"]] for p in item["paths"]]
    require(all(set(cells) <= cell_set for cells in cones), "missing gate in layout")
    query = item["queries"]
    direct = trial["direction"] == "direct"
    signs = []
    ctrl = []
    sdf_pairs = []
    sdf_controls = []
    times = {}
    excess = []
    for c in CORNERS:
        require(all(paths[k[c]]["status"] == "exact" for k in query), "non-exact query")
        t = [paths[k[c]]["required_fs"] for k in query]
        times[c] = t
        start = 0 if direct else 2
        model = [p["timing"][c]["lead_ps"] for p in item["paths"]]
        ctrl += [v - limits[c] for v in t]
        sdf_controls += [round(lower * 1000) - limits[c] for lower, upper in model]
        for j in range(2):
            pick, rest = start + j, 2 - start + j
            signed = t[rest] - t[pick]
            signs.append(signed)
            sdf_pairs.append(
                round(model[rest][0] * 1000) - round(model[pick][1] * 1000)
            )
            excess.append(max(0, -signed))
    require(
        [min(signs), min(ctrl), min(sdf_pairs), min(sdf_controls)]
        == [
            item[k]
            for k in ("gap_fs", "control_gap_fs", "sdf_pair_fs", "sdf_control_fs")
        ],
        "margin mismatch",
    )
    gap = min(signs)
    guard = min(ctrl)
    score = min(gap, guard)
    conservative = min(min(sdf_pairs), min(sdf_controls))
    require(
        score == item["score_fs"]
        and (score > 50000) == item["clears_25ps"]
        and (conservative > 50000) == item["sdf_clears_25ps"],
        "strict sensitivity rule",
    )
    status = (
        "retained"
        if score > 50000
        else "control_veto"
        if guard <= 50000
        else "opposite_sign"
        if max(signs) < 0
        else "sign_conflict"
        if gap < 0 < max(signs)
        else "insufficient_margin"
    )
    return dict(
        row,
        status=status,
        strict_pass=score > 50000,
        sdf_pass=conservative > 50000,
        leads_fs=times,
        gap_fs=gap,
        guard_fs=guard,
        sdf_pair_fs=min(sdf_pairs),
        sdf_guard_fs=min(sdf_controls),
        paths=cones,
        largest_loss_fs=max(excess),
        largest_loss_bounds_fs=[max(0, -gap - 50000), max(0, -gap + 50000)],
    )


def describe(key):
    design = read(key + "/design.json")
    data = read(key + "/selection.json")
    paths = read(key + "/paths.json")
    coords = placement.read(key)
    cells = {v[0] for v in coords["cells"]}
    device = read("silicon-checks/" + key + ".json")
    rules = read("silicon-checks/" + key + "/drc.json")
    with redirect_stdout(sys.stderr):
        devices.audit(key)
    require(
        device["gds"] == data["gds_sha256"] == design["gds_sha256"] == coords["gds"]
        and design["netlist"] == coords["net"]
        and rules["decision"] == "HOLD",
        "different physical design",
    )
    locked = read("lock.json")["trials"]
    old = legacy()
    outcomes = {}
    for question, trial in (("carry", old), ("frozen", locked)):
        stage = (
            "carry"
            if question == "carry"
            else "development"
            if key == "area"
            else "prospective"
        )
        decisions = {}
        for arm in ARMS:
            pick = data["outcomes"][stage][arm]
            if stage == "development":
                pick = pick["selected"]
            decisions[arm] = result(
                key, arm, question, pick, trial[arm], paths, data["reference_fs"], cells
            )
        outcomes[question] = decisions
    return dict(
        mode=key,
        rule=design["mapping"],
        pitch=35 if key == "clock35" else 45,
        gds=coords["gds"],
        net=coords["net"],
        rtl=design["rtl_sha256"],
        build=design["run"],
        timing=read(key + "/manifest.json")["html_url"],
        electrical=design["electrically_eligible"],
        setup_ns=design["setup_slack_ns"],
        hold_ns=design["hold_slack_ns"],
        total_instances=coords["total"],
        logic=len(cells),
        shared=len(design["overlap"]["shared"]),
        transistors=sum(device["devices"].values()),
        markers=rules["markers"],
        device_check=read("silicon-checks/" + key + "/manifest.json")["html_url"],
        controls_fs=data["reference_fs"],
        exact=data["exact"],
        queries=data["queries"],
        questions=outcomes,
        cells=coords["cells"],
    )


def write(data):
    s = io.StringIO(newline="")
    w = csv.writer(s, lineterminator="\n")
    w.writerow(
        (
            "evidence",
            "mode",
            "set",
            "arm",
            "direction",
            "a0",
            "b0",
            "a1",
            "b1",
            "target",
            "status",
            "through_25ps",
            "gap_fs",
            "guard_fs",
            "sdf_through_25ps",
            "sdf_pair_fs",
            "sdf_guard_fs",
            "max_modeled_excess_fs",
            "max_excess_low_fs",
            "max_excess_high_fs",
            "gds_sha256",
        )
    )
    for key, r in data["layouts"].items():
        for group, items in r["questions"].items():
            for arm in ARMS:
                row = items[arm]
                w.writerow(
                    [
                        "asic_timing_model",
                        key,
                        group,
                        arm,
                        row["direction"],
                        *row["stimulus"],
                        row["target"],
                        row["status"],
                        int(row["strict_pass"]),
                        row.get("gap_fs"),
                        row.get("guard_fs"),
                        int(row["sdf_pass"]),
                        row.get("sdf_pair_fs"),
                        row.get("sdf_guard_fs"),
                        row.get("largest_loss_fs"),
                        *row.get("largest_loss_bounds_fs", ["", ""]),
                        r["gds"],
                    ]
                )
    return s.getvalue().encode()


def calculate(args):
    check()
    fixed = first_reports(args.fetch if args.fetch or args.raw else None)
    panel = {}
    for name in placement.LAYOUTS:
        if args.deep or args.fetch or args.raw:
            with redirect_stdout(sys.stderr):
                study.audit(
                    name,
                    BASE / name,
                    study.record(name, args.fetch) if args.fetch or args.raw else None,
                )
        item = describe(name)
        require(
            name == "area" or item["rtl"] == panel["area"]["rtl"], "changed arithmetic"
        )
        panel[name] = item
    require(len({x["gds"] for x in panel.values()}) == len(panel), "duplicate layout")
    attempted = read("input/delay-failure.json")
    require(
        attempted["timed_contrasts"] is None
        and attempted["precheck"] == "skipped"
        and "105.512" in str(attempted["diagnostics"]),
        "missing failure",
    )
    result = dict(
        evidence="asic_timing_model",
        physical_observations=0,
        authorized=False,
        layouts=panel,
        lane_ids=ARMS,
        commitment=digest((BASE / "lock.json").read_bytes()),
        untimed=attempted,
        corrected=fixed,
        protocol="single_edge_input_lead",
        sensitivity_ps=25,
    )
    for name, r in panel.items():
        print(
            name,
            "retained",
            sum(x["strict_pass"] for x in r["questions"]["frozen"].values()),
            "of 4",
            "SDF",
            sum(x["sdf_pass"] for x in r["questions"]["frozen"].values()),
            "carry",
            sum(x["strict_pass"] for x in r["questions"]["carry"].values()),
        )
    payload = (
        "window.SV_TILE="
        + json.dumps(result, separators=(",", ":"), sort_keys=True, allow_nan=False)
        + ";\n"
    )
    files = {
        BASE / "outcomes.csv": write(result),
        ROOT / "docs/tile/data.js": payload.encode(),
    }
    for name, raw in files.items():
        if args.write:
            name.parent.mkdir(exist_ok=True, parents=True)
            name.write_bytes(raw)
        require(name.read_bytes() == raw, "stale projection " + str(name))
    print("Verified", fixed, "unavailable row corrections. Timing models only.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--deep", action="store_true")
    calculate(p.parse_args())
