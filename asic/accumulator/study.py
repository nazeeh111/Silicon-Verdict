"""Run single-edge arithmetic in the mapped and placed designs. No hardware access."""

import argparse
from base64 import b64encode, b64decode
import json
from pathlib import Path
import subprocess
import zlib

from characterization.library import verify
from characterization.paired.replay import evaluate
from characterization.toggle.run import run_batch
from manufacturing.comparison import ARMS, CORNERS
from manufacturing.records import digest, formatted, require

from .evidence import PLAN, record
from .gates import simulate, testbench
from .paths import frame, Network, summary
from .proof import FAULTS, harness, mapping, prove
from .stage import BASE, ROOT
from .policies import STRATEGY, stage, EXTENSION, check as check_extension
from .timing import requests, summarize, tcl, view

FILES = ("design", "trials", "paths", "reports", "selection")
LEGACY = ROOT / "characterization/toggle/lock.json"


def pack(value):
    raw = (
        json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n"
    ).encode()
    return dict(
        codec="zlib+base64",
        bytes=len(raw),
        sha256=digest(raw),
        payload=b64encode(zlib.compress(raw, 6)).decode(),
    )


def unpack(target):
    require(
        target["codec"] == "zlib+base64" and 0 < target["bytes"] <= 128 * 1024**2,
        "report size",
    )
    z = zlib.decompressobj()
    data = z.decompress(
        b64decode(target["payload"], validate=True), target["bytes"] + 1
    )
    require(
        z.eof
        and not z.unused_data
        and not z.unconsumed_tail
        and len(data) == target["bytes"]
        and digest(data) == target["sha256"],
        "invalid report",
    )
    return json.loads(data)


def registration():
    area = BASE / "area"
    original = json.loads((area / "selection.json").read_bytes())
    record = json.loads((area / "design.json").read_bytes())
    chosen = {}
    for key, value in original["outcomes"]["development"].items():
        c = value["selected"]
        chosen[key] = (
            None
            if not c
            else {
                k: c[k]
                for k in ("stimulus", "target", "direction", "score_fs", "clears_25ps")
            }
        )
    require(
        set(chosen) == set(ARMS)
        and original["mode"] == "area"
        and record["stage"] == "area"
        and original["gds_sha256"] == record["gds_sha256"],
        "not a development run",
    )
    return dict(
        schema="sv-accumulator-forecast-v1",
        gds_sha256=record["gds_sha256"],
        endpoint="direct_input_lead_ps",
        comparison="DELAY 4",
        approval=False,
        physical=False,
        tiles="1x1",
        plan_sha256=digest(PLAN.read_bytes()),
        legacy_sha256=digest(LEGACY.read_bytes()),
        files={key: digest((area / (key + ".json")).read_bytes()) for key in FILES},
        trials=chosen,
    )


def prior(mode):
    if mode == "area":
        return None
    lock = registration()
    require(
        formatted(lock) == (BASE / "lock.json").read_bytes()
        and (mode == "delay" or mode in EXTENSION),
        "unregistered evaluation",
    )
    if mode in EXTENSION:
        check_extension()
    return lock["trials"]


def selection(design, panels, paths, lock):
    controls = {key: design["timing"][key]["reference_ceiling_fs"] for key in CORNERS}
    results = summary(panels, controls, paths, lock)
    return dict(
        schema="sv-accumulator-1",
        mode=design["stage"],
        gds_sha256=design["gds_sha256"],
        direction_note="smaller_required_UI0_to_clock_lead",
        physical=False,
        approval=False,
        plan_sha256=digest(PLAN.read_bytes()),
        legacy_sha256=digest(LEGACY.read_bytes()),
        prior_sha256=digest(formatted(lock)) if lock is not None else None,
        reference_fs=controls,
        queries=len(paths),
        exact=sum(p["status"] == "exact" for p in paths.values()),
        outcomes=results,
    )


def display(data):
    print(
        data["mode"],
        "exact",
        data["exact"],
        "/",
        data["queries"],
        "references",
        data["reference_fs"],
    )
    for stage, questions in data["outcomes"].items():
        for label in ARMS:
            row = questions[label]
            if stage == "development":
                row = row["selected"] or {}
            print(
                stage,
                label,
                row.get("status", row.get("direction", "none")),
                row.get("stimulus"),
                row.get("target"),
                row.get("score_fs"),
                row.get("clears_25ps"),
                row.get("sdf_clears_25ps"),
            )


def exhaustive(dest):
    path = dest / "test"
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "all.vvp",
            "../src/project.v",
            "tb.sv",
        ],
        check=True,
        cwd=path,
        timeout=300,
    )
    res = subprocess.run(
        ["vvp", "all.vvp", "+n=65536"],
        cwd=path,
        timeout=1500,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    )
    require(
        "PASS trials=65540 checks=2097280 guards=37" in res.stdout,
        "incomplete RTL sweep",
    )
    return dict(
        trials=65540,
        checks=2097280,
        guard_checks=37,
        independent_preloads=4,
        population=65536,
    )


def run(mode, sta, jobs, fetch):
    lock = prior(mode)
    verify()
    physical = record(mode, fetch)
    chip, net = physical[:2]
    require(chip["electrically_eligible"] and mode in STRATEGY, "excluded build")
    dest = stage(mode)
    print("Verified", chip["run"], chip["gds_sha256"], flush=True)
    chip["transition"] = prove(net.decode(), dest / "route-proof")
    chip["mapping_proof"] = mapping(dest)
    chip["rtl_sweep"] = exhaustive(dest)
    print("Both formal proofs and full operand sweep passed", flush=True)
    chip["timing"] = {}
    electrical = {}
    for c in CORNERS:
        timing, reports = view(sta, dest / "views" / c, physical, c)
        chip["timing"][c] = timing
        electrical[c] = reports
    rows, chip["overlap"] = frame(physical, lock)
    queue = requests(rows)
    print(
        "Queries",
        len(queue),
        ", classes",
        {k: len(v["classes"]) for k, v in rows.items()},
        flush=True,
    )
    chip["gate_replay"] = simulate(dest / "gates", net, rows, lock)
    print("Gate replay", chip["gate_replay"], flush=True)
    paths, raw = run_batch(dest, sta, physical, queue, jobs)
    result = selection(chip, rows, paths, lock)
    values = dict(
        design=chip,
        trials=pack(rows),
        paths=paths,
        reports=pack(dict(sta=raw, electrical=electrical)),
        selection=result,
    )
    folder = dest / "records"
    folder.mkdir(exist_ok=False)
    for name, v in values.items():
        f = folder / (name + ".json")
        f.write_bytes(formatted(v))
        print(name, digest(f.read_bytes()), f.stat().st_size)
    display(result)
    return folder


def audit(mode, folder, design_files=None):
    lock = prior(mode)
    get = lambda n: json.loads((folder / (n + ".json")).read_bytes())
    chip = get("design")
    require(
        chip["stage"] == mode
        and chip["physical"] is False
        and chip["approved_for_submission"] is False
        and chip["electrically_eligible"] is True
        and chip["tiles"] == "1x1"
        and len(chip["prechecks"]) == 10
        and chip["setup_slack_ns"] > 0
        and chip["hold_slack_ns"] > 0,
        "design evidence",
    )
    require(
        chip["plan"] == digest(PLAN.read_bytes())
        and chip["rtl_sha256"] == digest((stage(mode) / "src/project.v").read_bytes()),
        "plan or source",
    )
    for key in ("transition", "mapping_proof"):
        pf = chip[key]
        require(
            pf["arbitrary_prior_bits"] == 124
            and pf["next_state"] == pf["outputs_and_control"] == "proved"
            and pf["faults_rejected"] == list(FAULTS),
            "missing proof controls",
        )
    require(
        chip["netlist"]
        == chip["transition"]["layout_netlist"]
        == chip["gate_replay"]["netlist_sha256"]
        and chip["mapping_proof"]["source"] == chip["rtl_sha256"],
        "netlist mismatch",
    )
    require(
        chip["rtl_sweep"]
        == dict(
            trials=65540,
            checks=2097280,
            guard_checks=37,
            independent_preloads=4,
            population=65536,
        )
        and chip["gate_trials"] == 260
        and chip["checks"] == 8320
        and chip["guard_checks"] == 37,
        "incomplete tests",
    )
    data = unpack(get("reports"))
    panels = unpack(get("trials"))
    queue = requests(panels)
    gates, receipt = testbench(panels, lock)
    expected = dict(
        receipt,
        bench_sha256=digest(gates.encode()),
        fault_detected=receipt["pin_checks"] > 0,
        netlist_sha256=chip["netlist"],
        kind="functional_gate_simulation",
    )
    require(expected == chip["gate_replay"], "incomplete functional replay")
    require(get("trials")["sha256"] == pack(panels)["sha256"], "stale query identities")
    paths = get("paths")
    require(set(queue) == set(paths) == set(data["sta"]), "incomplete STA coverage")
    for key, (path, script) in queue.items():
        raw = data["sta"][key].encode()
        require(
            key == digest(script.encode())
            and paths[key]
            == dict(evaluate("lead", path, raw), report_sha256=digest(raw)),
            "changed pin or timing report",
        )
    for c in CORNERS:
        timing = chip["timing"][c]
        reports = data["electrical"][c]
        require(
            timing["tcl_sha256"] == digest(tcl().encode()) and timing["corner"] == c,
            "different controls",
        )
        require(
            all(not reports[k + ".rpt"].strip() for k in ("limits", "setup", "fanout"))
            and "slack (MET)" in reports["pulse.rpt"],
            "electrical veto",
        )
        for group in ("reg", "select"):
            for kind in ("min", "max"):
                name = group + "_" + kind
                raw = json.loads(reports[name + ".json"])["checks"]
                require(
                    set(x["endpoint"] for x in raw)
                    == {x["endpoint"] for x in timing[name].values()}
                    and len(raw)
                    == len(timing[name])
                    >= (124 if group == "reg" else 99),
                    "missing checks",
                )
        ceiling = max(
            x["interval_fs"]
            for k, x in timing["select_max"].items()
            if int(k) // 8 in (0, 1, 14)
        )
        require(ceiling == timing["reference_ceiling_fs"], "wrong reference")
    if design_files:
        original, net, *_ = design_files
        require(
            all(chip[k] == v for k, v in original.items())
            and digest(harness(net.decode()).encode()) == chip["transition"]["harness"],
            "different layout",
        )
        require(
            formatted(Network(net).overlap()) == formatted(chip["overlap"]),
            "changed graph",
        )
        for c in CORNERS:
            exact = summarize(net.decode(), data["electrical"][c])
            require(
                all(chip["timing"][c][k] == v for k, v in exact.items()),
                "timing table mismatch",
            )
    calculated = selection(chip, panels, paths, lock)
    require(
        formatted(calculated) == (folder / "selection.json").read_bytes(),
        "decision reproducibility",
    )
    display(calculated)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=STRATEGY)
    parser.add_argument("--sta", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=2)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--lock", action="store_true")
    args = parser.parse_args()
    source = BASE / args.mode
    folder = source
    if args.sta:
        folder = run(args.mode, args.sta.resolve(), args.jobs, args.fetch)
    audit(
        args.mode,
        folder,
        record(args.mode, args.fetch and not args.sta)
        if args.fetch or args.raw
        else None,
    )
    if args.check or not args.sta:
        manifest = json.loads((source / "manifest.json").read_bytes())
        require(
            manifest["conclusion"] == "success"
            and manifest["path"] == ".github/workflows/accumulator-study.yml"
            and set(manifest["files"]) == {"audit/" + key + ".json" for key in FILES},
            "unpublished study",
        )
        for key in FILES:
            name = key + ".json"
            original = (source / name).read_bytes()
            require(
                manifest["files"]["audit/" + name] == digest(original),
                "manuscript receipt differs",
            )
            value = (folder / name).read_bytes()
            if value != original:
                require(
                    key in ("reports", "trials")
                    and unpack(json.loads(value)) == unpack(json.loads(original)),
                    "changed " + key,
                )
    if args.lock:
        require(
            not args.sta and args.mode == "area",
            "only the published development panel may be locked",
        )
        with (BASE / "lock.json").open("xb") as f:
            f.write(formatted(registration()))
