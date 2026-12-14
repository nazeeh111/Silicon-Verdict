"""Re-evaluate the same one-tile choices without modifying the original design."""

import argparse
import json
import subprocess
from pathlib import Path

from asic.accumulator.evidence import record
from asic.accumulator.stage import BASE, ROOT
from asic.accumulator.timing import query, view
from characterization.library import verify
from characterization.toggle.run import run_batch
from manufacturing.comparison import ARMS, CORNERS
from manufacturing.records import digest, formatted, require

from .spef import CASES, NOMINAL, key, transform

HERE = Path(__file__).resolve().parent
DEST = ROOT / "build/wire-study"
PLAN = "660ba836e36a7e9b7a5182bc18000c39b2132937475ea5b3b6b0d18481fa43b1"
DECISIONS = "cafa15e99160c8e53ab212706a0b451ad1340afe5f1b4f600bfe31a2676128c4"
PIN = {
    "area": "6d1fd94b59617cc0943f47ee150e8b79965230f897b2abbf64fce334b31e2a53",
    "area1": "e8902e85784d3c4a724468b34bfcb9621a78ae43c19f8f0c4df9160031b9ec91",
    "area2": "c2bc8c7682f6f2affdbfe321783533e4b2e1203938fa1e0fec7899b332b0d867",
    "area3": "24f5026434092031fbfc68c2e203092c72ba59b8fe1a5436d66ddd4d68690b11",
    "clock35": "35b4219e6b9643e48b5871455ae182adcf6fa1045ab0c997b5f78fbd54cf686a",
}


def panel(mode):
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN, "different stress protocol"
    )
    lock = (BASE / "lock.json").read_bytes()
    require(digest(lock) == DECISIONS, "different trial lock")
    trials = json.loads(lock)["trials"]
    folder = BASE / mode
    manifest = (folder / "manifest.json").read_bytes()
    require(digest(manifest) == PIN[mode], "uncertified source")

    def get(name):
        raw = (folder / (name + ".json")).read_bytes()
        require(
            digest(raw) == json.loads(manifest)["files"]["audit/" + name + ".json"],
            "changed source record",
        )
        return json.loads(raw)

    data = get("selection")
    chip = get("design")
    require(
        chip["stage"] == mode == data["mode"]
        and chip["gds_sha256"] == data["gds_sha256"]
        and chip["electrically_eligible"] is True
        and data["physical"] is data["approval"] is False,
        "wrong endpoint",
    )
    group = data["outcomes"]["development" if mode == "area" else "prospective"]
    selected = {
        name: (group[name]["selected"] if mode == "area" else group[name])
        for name in ARMS
    }
    batch = {}
    for name, item in selected.items():
        require(
            all(
                trials[name][k] == item[k] for k in ("direction", "target", "stimulus")
            ),
            "changed stimulus",
        )
        if not item["available"]:
            require(
                "queries" not in item and "score_fs" not in item,
                "score without a joint witness",
            )
            continue
        require(
            [p["lane"] for p in item["paths"]] == list(ARMS[name]), "different copies"
        )
        for path, tags in zip(item["paths"], item["queries"], strict=True):
            for c in CORNERS:
                cmd = query(path, c)
                require(
                    digest(cmd.encode()) == tags[c], "conditional constraints changed"
                )
                previous = batch.setdefault(tags[c], (path, cmd))
                require(
                    previous[0]["path"] == path["path"] and previous[1] == cmd,
                    "ambiguous request",
                )
    require(
        len(batch) == sum(it["available"] for it in selected.values()) * 12,
        "unexpected duplicate endpoint",
    )
    return chip, selected, batch, get("paths")


def scores(selected, ceilings, paths, eligible):
    answers = {}
    for arm, item in selected.items():
        if not item["available"]:
            answers[arm] = {"status": "unavailable"}
            continue
        if any(
            paths[tag[c]]["status"] != "exact"
            for tag in item["queries"]
            for c in CORNERS
        ):
            answers[arm] = {"status": "path mismatch"}
            continue
        signs = []
        clearance = []
        for c in CORNERS:
            times = [paths[t[c]]["required_fs"] for t in item["queries"]]
            for i in (0, 1):
                gap = times[i + 2] - times[i]
                signs.append(gap if item["direction"] == "direct" else -gap)
            clearance.extend(t - ceilings[c] for t in times)
        margin = min(min(signs), min(clearance))
        opposite = min(-max(signs), min(clearance))
        answers[arm] = {
            "status": "eligible" if eligible else "electrical failure",
            "gap_fs": min(signs),
            "signed_gaps_fs": signs,
            "reference_fs": min(clearance),
            "score_fs": margin,
            "opposite_score_fs": opposite,
            "pass": eligible and margin > 50000,
            "opposite_pass": eligible and opposite > 50000,
        }
    return answers


def reduce_controls(folder, reference, files, corner, sta):
    try:
        data, body = view(sta, folder, files, corner)
        issues = []
    except ValueError as exc:
        # Keep an actual engineering failure, never convert one into a pass.
        # Parser, annotation and solver errors must stop extraction.
        if not str(exc).startswith(("failed limits", "failed fanout", "failed setup")):
            raise
        from asic.accumulator.timing import summarize

        body = {
            p.name: p.read_text()
            for p in folder.iterdir()
            if p.suffix in (".json", ".rpt")
        }
        data = summarize(files[1].decode(), body)
        issues = [s for s in ("limits", "fanout", "setup") if body[s + ".rpt"].strip()]
        require(issues, "unexplained qualification")
    if not issues:
        for tag in ("library_sha256", "dummy_outputs", "tcl_sha256"):
            require(data[tag] == reference[tag], "unexpected timing setup")
    endpoints = [
        {v["endpoint"] for v in data[t].values()}
        == {v["endpoint"] for v in reference[t].values()}
        for t in ("select_max", "select_min", "reg_max", "reg_min")
    ]
    require(all(endpoints), "lost endpoint")
    stats = {
        "reference_ceiling_fs": data["reference_ceiling_fs"],
        "issues": issues,
        "max_min_slack_fs": {
            tag: min(x["slack_fs"] for x in data[tag].values())
            for tag in ("reg_max", "reg_min")
        },
        "sha256": {k: digest(v.encode()) for k, v in body.items()},
    }
    # Keep the full UI0 setup report, all qualification text and every raw
    # conditional report. Larger static register reports are hash commitments.
    selected = {
        k: v for k, v in body.items() if k.endswith(".rpt") or k == "select_max.json"
    }
    return stats, selected


def scenario(sta, jobs, mode, parts, choices, factors, output):
    chip, selected, batch, reference = choices
    folder = DEST / mode / key(factors)
    folder.mkdir(parents=True, exist_ok=False)
    changed, ledger = transform(parts[3], factors)
    files = (*parts[:3], changed, parts[4])
    controls = {}
    electrical = {}
    for c in CORNERS:
        controls[c], electrical[c] = reduce_controls(
            folder / c, chip["timing"][c], files, c, sta
        )
    paths, raw = run_batch(folder, sta, files, batch, jobs)
    ceilings = {c: v["reference_ceiling_fs"] for c, v in controls.items()}
    good = not any(v["issues"] for v in controls.values())
    reduced = scores(selected, ceilings, paths, good)
    if factors == NOMINAL:
        require(
            good
            and ceilings
            == {c: chip["timing"][c]["reference_ceiling_fs"] for c in CORNERS},
            "nominal controls",
        )
        require(
            all(paths[k] == reference[k] for k in batch), "nominal conditional reports"
        )
        for arm, item in selected.items():
            if item["available"]:
                r = reduced[arm]
                require(
                    (r["score_fs"], r["gap_fs"], r["reference_fs"])
                    == (item["score_fs"], item["gap_fs"], item["control_gap_fs"]),
                    "nominal score drift",
                )
    result = {
        "base_gds": chip["gds_sha256"],
        "physical": False,
        "postfill": False,
        "approval": False,
        "mode": mode,
        "plan": PLAN,
        "source": PIN[mode],
        "ledger": ledger,
        "controls": controls,
        "paths": paths,
        "decisions": reduced,
    }
    record_path = output / (mode + "-" + key(factors) + ".json")
    combined = {"result": result, "conditional": raw, "electrical": electrical}
    record_path.write_bytes(formatted(combined))
    print(
        "WIRE",
        record_path.name,
        digest(record_path.read_bytes()),
        record_path.stat().st_size,
        [x.get("score_fs", x["status"]) for x in reduced.values()],
        flush=True,
    )
    return result


def run(sta, jobs, fetch, check):
    verify()
    output = DEST / "records"
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    missing = []
    for mode in PIN:
        parts = record(mode, fetch)
        choices = panel(mode)
        for field in (
            "gds_sha256",
            "netlist",
            "spef_sha256",
            "sdc_sha256",
            "kit_sha256",
        ):
            require(choices[0][field] == parts[0][field], "source " + field)
        results[mode] = {}
        for case in CASES:
            try:
                result = scenario(sta, jobs, mode, parts, choices, case, output)
                results[mode][key(case)] = result
            except (ValueError, subprocess.SubprocessError, OSError) as exc:
                print("UNSCORED", mode, key(case), str(exc)[-440:], flush=True)
                missing.append((mode, key(case)))
    require(not missing, "incomplete study " + str(missing))
    raw = formatted(results)
    (output / "summary.json").write_bytes(raw)
    print("RESULT", digest(raw), len(raw))
    if check:
        require(
            (HERE / "summary.json").read_bytes() == raw, "new wire analysis differs"
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sta", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=3, choices=(1, 2, 3, 4))
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--check", action="store_true")
    o = p.parse_args()
    run(o.sta.resolve(strict=True), o.jobs, o.fetch, o.check)
