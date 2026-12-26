"""Publish verified CI outputs in independent, append-only Git trees.

Only dispatch from the public project's trusted main branch. No build outputs
are executed or unpacked on disk. No PR jobs or raw build logs.
"""
import hashlib
import io
import json
import os
from pathlib import PurePosixPath
import re
import stat
import subprocess
import zipfile

REPO = "nazeeh111/Silicon-Verdict"
BUILD = {".github/workflows/gds.yaml", ".github/workflows/phase.yaml",
         ".github/workflows/counter.yaml", ".github/workflows/matrix.yaml",
         ".github/workflows/toggle.yaml", ".github/workflows/round-chip.yml", ".github/workflows/calibration-layout.yml",
         ".github/workflows/monitor-layout.yml", ".github/workflows/outline.yml",
         ".github/workflows/accumulator.yaml", ".github/workflows/recurrence.yaml"}
AUDIT = ".github/workflows/reproduce.yml"
EXERCISE = ".github/workflows/exercise.yml"
FOOTPRINT = ".github/workflows/footprint.yml"
PEX = ".github/workflows/metal-pex.yml"
RAW_PEX = ".github/workflows/pex-pack.yml"
CAPACITORS = "2b69d5e1d00214430b86a12923ed8ce34be86abdc1d4c2ed587d6ee5e4815c6b"
MIRROR = ".github/workflows/mirror.yml"
LINEAGE = ".github/workflows/lineage.yml"
ANALYSIS = ".github/workflows/calibration-check.yml"
MONITORS = ".github/workflows/monitor-check.yml"
STORED = ".github/workflows/stored.yml"
PULSE = ".github/workflows/pulses.yml"
PULSE_RECORDS = {
    "audit/" + key + "-" + kind + ".json"
    for key in ("calibration", "later") for kind in ("timing", "paths")
}
PERIOD = ".github/workflows/period.yml"
PERIOD_RECORDS = {
    "audit/" + key + "-" + kind + ".json"
    for key in ("calibration", "later") for kind in ("periods", "paths")
}
MONITOR_DEVICES = ".github/workflows/monitor-devices.yml"
MONITOR_DEVICES_REPORTS = {
    "audit/monitor_" + key + "/" + name + ".json"
    for key in ("calibration", "later")
    for name in ("inventory", "bound", "deep", "drc", "density", "rectangles", "comparisons")
}
MONITOR_EXERCISE = ".github/workflows/monitor-exercise.yml"
MONITOR_EXERCISE_REPORTS = {
    "audit/" + member + "-" + driver + ".json"
    for member in ("calibration", "later") for driver in ("binary", "johnson")
}
CALIBRATION_FILL = ".github/workflows/calibration-fill.yml"
CALIBRATION_LVS = ".github/workflows/calibration-devices.yml"
CALIBRATION_REPORTS = {"audit/" + part + ".json" for part in ("inventory", "deep", "drc", "bound")}
LINEAGE_FILES = {
    "audit/paired-calibration/build/verify/verification.json",
    "audit/practice-ihp/build/verify/verification.json",
    "audit/lineage-demo/example-hashes.json",
    "audit/lineage-demo/sealed/model.json",
    "audit/lineage-demo/sealed/prediction.json",
    "audit/lineage-demo/result.json",
}
ANALYSIS_FILES = {
    "audit/experiments/practice_calibration/" + c + "/" + k
    for c in ("tt", "ff", "ss") for k in (
        "annotation.rpt", "fanout.rpt", "held_max.json", "held_min.json", "limits.rpt",
        "pulse.rpt", "reg_max.json", "reg_min.json", "setup.rpt")
} | {"audit/paired-calibration/reports/implementation.json"}
MONITOR_FILES = {
    item.replace("practice_calibration", "monitor_" + key).replace(
        "paired-calibration", "monitor-study/" + key)
    for key in ("calibration", "later") for item in ANALYSIS_FILES
} | {"audit/monitor-study/" + k + "/verification.json" for k in ("calibration", "later")} | {
    "audit/monitor-study/study.json"}
OUTLINE_CHECK = ".github/workflows/outline-check.yml"
OUTLINE_DEVICES = ".github/workflows/outline-devices.yml"
OUTLINE_PEX = ".github/workflows/outline-pex.yml"
THERMAL = ".github/workflows/thermal.yml"
CAPS_FILES = {"audit/" + k + ".json" for k in ("response", "bare", "filler", "drawing")}
# Only this new outline has a digital template in the locked support tree.
OUTLINES = ("2x2",)
OUTLINE_TIMES = {
    item.replace("practice_calibration", "outline_" + shape).replace(
        "paired-calibration", "outline-study/" + shape)
    for shape in OUTLINES for item in ANALYSIS_FILES
} | {"audit/outline-study/" + k + "/reports/" + item + ".json"
     for k in OUTLINES for item in ("timing", "paths")}
OUTLINE_FILES = {
    "audit/outline_" + k + "/" + name + ".json"
    for k in OUTLINES
    for name in ("inventory", "deep", "bound", "drc", "density", "rectangles", "comparisons")
}
ADAPTIVE = ".github/workflows/adaptive.yml"
REMEDY = ".github/workflows/remedy.yml"
REMEDY_FILES = {"audit/remedy.json"} | {
    "audit/" + policy + "_" + method + ".json"
    for policy in ("base", "thin", "via", "both", "spread", "dense")
    for method in ("direct", "binary", "signed", "skew", "shared", "joint")
}
WIRES = ".github/workflows/wires.yml"
DSP_LAYER = ".github/workflows/fill-demo.yml"
PAIRED = ".github/workflows/paired.yml"
TOGGLE = ".github/workflows/stimulus.yml"
ACCUMULATOR = ".github/workflows/accumulator-study.yml"
CELL_AUDIT = ".github/workflows/accumulator-devices.yml"
CROSSMAP = ".github/workflows/crossmap.yml"
CONTROLCASE = ".github/workflows/controlcase.yml"
DEVICES = ".github/workflows/devices.yml"
BLOCK = ".github/workflows/block-drc.yml"
PROBE = ".github/workflows/probe.yml"
TIMING = ".github/workflows/timing.yml"
CHIP = "tt_um_silicon_verdict"
LIMIT = 64 * 1024 * 1024


def execute(*argv, src=None):
    return subprocess.run(argv, input=src, stdout=subprocess.PIPE, check=True).stdout


def api(path):
    return execute("gh", "api", "repos/" + REPO + "/actions/" + path)


def key(path):
    if (not re.fullmatch(r"[A-Za-z0-9_,+@=-][A-Za-z0-9_. /+,=@-]*", path)
            or any(p.startswith(".") or not p or p.endswith(" ") for p in path.split("/"))
            or len(path) > 300):
        raise ValueError("unsafe output path")
    return path


PEX_REPORTS = frozenset(("macro.json", "probe.json", "stack.json"))


def select(name, path):
    """Returns destination or None. Zip paths may have a common prefix."""
    p = PurePosixPath(path)
    suffix = p.suffix.lower()
    if name == "timing-diagnostics" and suffix in {".json", ".rpt", ".csv"}:
        return key("timing/" + path)
    if name.startswith("probe-demo-") and path in {
            "summary.json", "route.json", "frames.jsonl", "icetime.rpt", "silicon-verdict-probe.bin"}:
        return key("demo/"+path)
    if name.startswith("audit-product-board-") and path in {
            "fpga-product/frames.jsonl", "fpga-product/rtl-simulate.log", "fpga-product/decoded-simulate.log"}:
        return key("audit/"+path)
    if name.startswith("audit-paired-sweep-") and path in {
            "dual-uart/" + side + "-" + host + "/cycles.txt.gz"
            for side in ("mixed", "swapped")
            for host in ("rtl", "linux-x64", "darwin-arm64")}:
        return key("audit/"+path)
    if name.startswith("audit-paired-board-") and path in {
            "fpga-mixed/" + side + "/" + filename
            for side in ("mixed", "swapped")
            for filename in ("frames.jsonl", "rtl-simulate.log", "decoded-simulate.log")}:
        return key("audit/"+path)
    if name.startswith("audit-matched-board-") and path in {
            "fpga-matched/base/frames.jsonl", "fpga-matched/exchange/frames.jsonl"}:
        return key("audit/"+path)
    if name.startswith("audit-snapshot-board-") and path in {
            "fpga-snapshot/legacy/frames.jsonl", "fpga-snapshot/dsp/frames.jsonl"}:
        return key("audit/"+path)
    if name.startswith("audit-accumulator-board-") and path=="fpga-accumulator/frames.jsonl":
        return key("audit/"+path)
    if name.startswith("probe-data-") and path in PEX_REPORTS | {"repeat.json"}:
        return key("audit/" + path)
    if name.startswith("audit-capacitors-"):
        return "audit/capacitors.zip" if path == "capacitors.zip" else None
    if name.startswith("audit-"):
        if suffix in {".csv", ".json", ".bin", ".png", ".spef", ".gds", ".rpt"}:
            return key("audit/" + path)
    if name == "tt_submission":
        tail = path.removeprefix("tt_submission/")
        if tail in {"commit_id.json", "pdk.json", "resolved.json",
                    "stats/metrics.csv", "stats/synthesis-stats.txt",
                    *(CHIP + ext for ext in (".gds", ".oas", ".v", ".lef", ".nom.spef"))}:
            return key("submission/" + tail)
    if name == "precheck_reports" and suffix in {".xml", ".rpt", ".txt", ".lyrdb", ".json"}:
        return key("precheck/" + path)
    if name == "gds_render" and suffix == ".png":
        return key("render/" + path)
    if name == "gatelevel_test_results" and suffix == ".xml":
        return key("gatelevel/" + path)
    if name == "GDS_logs":
        rel = path.removeprefix("runs/wokwi/").removeprefix("wokwi/")
        if rel.startswith("final/") and suffix in {
                ".def", ".sdc", ".lib", ".sdf", ".json", ".v", ".spice", ".odb"}:
            return key(rel)
        if re.match(r"^\d+-(openroad-stapostpnr|netgen-lvs|magic-drc|klayout-drc|"
                    r"openroad-checkantennas|openroad-irdropreport|"
                    r"openroad-detailedrouting|openroad-rcx)/", rel):
            if suffix in {".rpt", ".sdc", ".lyrdb", ".csv"} or p.name in {
                    "lvs.netgen.json", "lvs.netgen.txt", "metrics.json"}:
                return key("reports/" + rel)
    return None


def archive_limit(name):
    # Paired 83 ns waveforms at 2 ps each. Keep the original member and expanded limits.
    if re.fullmatch(r"audit-transient-refine-[0-9a-f]{40}", name):
        return 3 * LIMIT
    # High-resolution panels record up to 253 voltages at 4 ps steps.
    # Per-file and expanded bounds stay fixed, including for the pulse rerun.
    panel = re.fullmatch(r"audit-transient-(?:capture|cascade|aperture|prime|stored|spacing|headroom|words|width|transport|preload)-[0-9a-f]{40}", name)
    # 396 independent maps and complete proof and solver logs per batch.
    full = re.fullmatch(r"audit-budget-(?:amber|blue|north|south)-(?:prepare|left|right)-[0-9a-f]{40}", name)
    return 2 * LIMIT if panel or full else LIMIT


def compressed_limit(artifact):
    # Some 334-register carry layouts exceed 64 MiB as downloaded.
    # Only these exact reports qualify. Expanded and per-file bounds stay fixed.
    carry = {
        (17369741675, "sha256:5d3883e7d475d2ea1868e98f7501c4876060cea91844e20b80f197a3ea6e7c25"): 69611010,
        (17370006541, "sha256:eed7df2cd42e7f6551677f8689d4f5922847251500873490970e998d34698321"): 71665076,
        (17368373158, "sha256:ad5e0bb231537dda146048b069bc1fe1116262884c0e29907ac066ef1e12f704"): 69906077,
        (17368516844, "sha256:7f18f7e9d1a6175a5c17793468e4ba3c077b932c22c2c246c269528b99a99326"): 71719051,
        (17343469434, "sha256:89c3593972abde83e624a759bd02e66e4a3e912f323938819e65b5bae423d21a"): 70443578,
        (17343564912, "sha256:dd30249a987acf6a873f9799165ba089ecd2d18e146e359f04eea1684d7a795f"): 70351517,
        (17343058070, "sha256:c6649216a59de03707f00e6534e01a24b53ec8b15f6d049f3c30906c4b6d3417"): 71467053,
        (17342909914, "sha256:9f80f77cfeb4b64622c315a6223836364034515f9946f2d06039b36d9b7f5085"): 71406425,
        (17342050537, "sha256:527ff87075853c6ce0f1efccc5c0fb3af7a5aea9d3d963aebb27971bb2e71847"): 70310623,
        (17342200110, "sha256:e4b747bd6a4657e8eb49915d384950e19be9810f9f6d9581d7e7a6f5e41f54f9"): 70312781,
    }
    name = artifact["name"]
    pair = (artifact["id"], artifact["digest"])
    if name == "GDS_logs" and carry.get(pair) == artifact["size_in_bytes"]:
        return carry[pair]
    return archive_limit(name)


def collect(artifact, kit=False):
    name = artifact["name"]
    if not 0 < artifact["size_in_bytes"] <= compressed_limit(artifact) or artifact["expired"]:
        raise ValueError("artifact unavailable")
    raw = api("artifacts/%d/zip" % artifact["id"])
    if ("sha256:" + hashlib.sha256(raw).hexdigest() != artifact["digest"]
            or len(raw) != artifact["size_in_bytes"]):
        raise ValueError("archive integrity failure")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        total = 0
        for item in z.infolist():
            if item.is_dir():
                continue
            if kit:
                path = key(item.filename)
                if not (name == "tt_submission" and
                        (path in {"LICENSE", "info.yaml"} or
                         path.startswith(("src/", "tt_submission/", "docs/"))) and
                        (path == "LICENSE" or PurePosixPath(path).suffix in {
                          ".json", ".csv", ".txt", ".gds", ".oas", ".v", ".lef", ".spef",
                          ".md", ".html", ".css", ".js", ".svg", ".png", ".yaml", ".sdc"})):
                    raise ValueError("unexpected file in official submission archive " + path)
                dest = path
            else:
                dest = select(name, item.filename)
            if not dest:
                continue
            total += item.file_size
            if (item.file_size > LIMIT or total > LIMIT * 7 or
                    stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError("invalid size or link")
            data = z.read(item)
            if re.search(rb"gh[pousr]_[A-Za-z0-9]{32,}|github_pat_|-----BEGIN [A-Z ]*PRIVATE KEY|"
                         rb"https?://[^\s]+[?&]sig=|x-access-token:", data):
                raise ValueError("unexpected sensitive content")
            if not kit:
                yield dest, data
        if kit:
            if not {"tt_submission/" + CHIP + ".gds", "src/project.v", "docs/info.md",
                    "info.yaml", "LICENSE"} <= set(z.namelist()):
                raise ValueError("missing project inputs")
            yield "tt_submission.zip", raw


def adaptive_inventory(summary):
    methods = {"direct", "binary", "signed", "skew", "shared", "joint"}
    doc = json.loads(summary)
    groups = doc["groups"]
    if (doc["schema"] != "mirror-adaptive-2" or doc["evidence"] != "asic_model"
            or doc["device_tested"] is not False or doc["manufacture"] is not False or len(groups) != 51):
        raise ValueError("wrong adaptive endpoint")
    want = {"audit/adaptive.json"}
    for task, trial in groups.items():
        requested = trial["executed"]
        rejected = trial["unavailable"]
        if (not re.fullmatch(r"k[0-3][0-9]x[0-3][0-9]", task) or not requested
                or len(set(requested)) != len(requested) or not set(requested) <= methods
                or set(requested) != set(trial["checks"])
                or {m for m in requested if trial["checks"][m]["eligible"] is True} != set(trial["observed_fs"])):
            raise ValueError("unplanned adaptive route")
        if rejected is None:
            if (set(requested) != set(trial["observed_fs"]) or
                    set(requested) != set(trial["baseline"]["completed"] + trial["learned"]["completed"])):
                raise ValueError("mismatched decisions")
        elif (trial["baseline"] is not None or trial["learned"] is not None
              or requested[-1] != rejected or trial["checks"][rejected]["eligible"] is not False
              or set(requested[:-1]) != set(trial["observed_fs"])):
            raise ValueError("inconsistent rejection")
        want.update(f"audit/{task}_{m}.json" for m in requested)
    return want


CARRIER27 = "audit-process-carrier27-"
CARRIER27_FILES = frozenset("audit/carrier27/process/reports/" + k + ".json" for k in (
    "bare", "filler", "drawing", "bare-checks", "filler-checks", "comparison"))


def audit_name(name, sha):
    if name in {f"audit-process-sparse-route{p}-" + sha for p in range(4)}:
        return True
    if name in {"audit-feedback-density78-" + sha, "audit-feedback-density82-" + sha}:
        return True
    if name in {"audit-feedback-joint60-logic-" + sha, "audit-feedback-joint60-timing-" + sha}:
        return True
    return name == CARRIER27 + sha or bool(re.fullmatch(r"audit-[a-z-]+-" + sha, name))


def publish(run_id):
    base = "runs/" + run_id
    run = json.loads(api(base))
    incomplete_adaptive = (run_id == "49237423049" and run["path"] == ADAPTIVE
                           and run["head_sha"] == "2077d0e865ad98f92a8f21f5ad9726cf9d202513"
                           and run["conclusion"] == "failure" and run["run_attempt"] == 1)
    if not (run["head_repository"]["full_name"] == run["repository"]["full_name"] == REPO
            and run["head_branch"] == "main" and run["status"] == "completed"
            and run["actor"]["login"] == "nazeeh111" and run["event"] in {"push", "workflow_dispatch"}
            and run["path"] in BUILD | {AUDIT, TIMING, EXERCISE, PAIRED, FOOTPRINT, PEX, RAW_PEX, WIRES, DSP_LAYER, MIRROR, LINEAGE, ANALYSIS, MONITORS, OUTLINE_CHECK, OUTLINE_DEVICES, OUTLINE_PEX, THERMAL, PULSE, STORED, PERIOD, MONITOR_EXERCISE, MONITOR_DEVICES, CALIBRATION_LVS, CALIBRATION_FILL, ADAPTIVE, REMEDY, TOGGLE, ACCUMULATOR, CELL_AUDIT, CROSSMAP, CONTROLCASE, DEVICES, BLOCK, PROBE} and not run["repository"]["private"]
            and (run["path"] == AUDIT or run["conclusion"] == "success" or incomplete_adaptive)):
        raise ValueError("not a completed trusted build")
    kit = os.environ.get("KIT_ONLY") == "true"
    if kit and run["path"] not in BUILD:
        raise ValueError("kits require physical verification")
    meta = {k: run[k] for k in ("html_url", "head_sha", "path", "run_attempt", "conclusion",
                                "created_at", "updated_at")}
    meta.update(artifacts=[], files={})
    index = os.path.join(os.environ["RUNNER_TEMP"], "sv-index-" + run_id)
    os.environ["GIT_INDEX_FILE"] = index
    execute("git", "read-tree", "--empty")

    def insert(dest, data):
        oid = execute("git", "hash-object", "-w", "--stdin", src=data).decode().strip()
        execute("git", "update-index", "--add", "--cacheinfo", "100644", oid, dest)

    adaptive_expected = None
    for a in json.loads(api(base + "/artifacts"))["artifacts"]:
        if a["workflow_run"]["head_sha"] != run["head_sha"]:
            raise ValueError("wrong commit")
        if (run["path"] in BUILD and a["name"] not in {
                "tt_submission", "GDS_logs", "gds_render", "precheck_reports", "gatelevel_test_results"}
                or run["path"] == TIMING and a["name"] != "timing-diagnostics"
                or run["path"] == PROBE and a["name"] != "probe-demo-" + run["head_sha"]
                or run["path"] == CONTROLCASE and a["name"] != "audit-references-" + run["head_sha"]
                or run["path"] == DEVICES and a["name"] != "audit-devices-" + run["head_sha"]
                or run["path"] == BLOCK and a["name"] != "audit-drc-" + run["head_sha"]
                or run["path"] == CROSSMAP and a["name"] != "audit-crossmap-" + run["head_sha"]
                or run["path"] == CELL_AUDIT and a["name"] != "audit-accumulator-devices-" + run["head_sha"]
                or run["path"] == ACCUMULATOR and a["name"] != "audit-accumulator-" + run["head_sha"]
                or run["path"] == TOGGLE and a["name"] != "audit-toggle-" + run["head_sha"]
                or run["path"] == FOOTPRINT and a["name"] != "audit-footprint-" + run["head_sha"]
                or run["path"] == REMEDY and a["name"] != "audit-remedy-" + run["head_sha"]
                or run["path"] == ADAPTIVE and a["name"] != "audit-adaptive-" + run["head_sha"]
                or run["path"] == LINEAGE and a["name"] != "audit-lineage-" + run["head_sha"]
                or run["path"] == CALIBRATION_FILL and a["name"] != "audit-calibration-fill-" + run["head_sha"]
                or run["path"] == CALIBRATION_LVS and a["name"] != "audit-calibration-devices-" + run["head_sha"]
                or run["path"] == STORED and a["name"] != "audit-stored-" + run["head_sha"]
                or run["path"] == PULSE and a["name"] != "audit-pulses-" + run["head_sha"]
                or run["path"] == PERIOD and a["name"] != "audit-period-" + run["head_sha"]
                or run["path"] == THERMAL and a["name"] != "audit-thermal-" + run["head_sha"]
                or run["path"] == OUTLINE_PEX and a["name"] != "audit-outline-pex-" + run["head_sha"]
                or run["path"] == OUTLINE_CHECK and a["name"] != "audit-outline-check-" + run["head_sha"]
                or run["path"] == OUTLINE_DEVICES and a["name"] != "audit-outline-devices-" + run["head_sha"]
                or run["path"] == MONITOR_DEVICES and a["name"] != "audit-monitor-devices-" + run["head_sha"]
                or run["path"] == MONITOR_EXERCISE and a["name"] != "audit-monitor-exercise-" + run["head_sha"]
                or run["path"] == MONITORS and a["name"] != "audit-monitors-" + run["head_sha"]
                or run["path"] == ANALYSIS and a["name"] != "audit-calibration-" + run["head_sha"]
                or run["path"] == MIRROR and a["name"] not in {
                    "audit-mirror-" + phase + "-" + run["head_sha"] for phase in ("prepare", "left", "right")}
                or run["path"] == DSP_LAYER and a["name"] != "audit-dsp-density-" + run["head_sha"]
                or run["path"] == WIRES and a["name"] != "audit-wires-" + run["head_sha"]
                or run["path"] == RAW_PEX and a["name"] != "audit-capacitors-" + run["head_sha"]
                or run["path"] == PEX and a["name"] != "probe-data-" + run["head_sha"]
                or run["path"] == PAIRED and a["name"] != "audit-paired-" + run["head_sha"]
                or run["path"] == EXERCISE and a["name"] != "audit-exercise-" + run["head_sha"]
                or run["path"] == AUDIT and not audit_name(a["name"], run["head_sha"])):
            continue
        if kit and a["name"] != "tt_submission":
            continue
        receipt = {k: a[k] for k in ("id", "name", "digest", "size_in_bytes")}
        count = 0
        for dest, content in collect(a, kit):
            if dest == "audit/capacitors.zip" or run["path"] == RAW_PEX:
                if (run["path"] != RAW_PEX or dest != "audit/capacitors.zip" or
                        len(content) != 23963086 or hashlib.sha256(content).hexdigest() != CAPACITORS):
                    raise ValueError("unrecognized original extraction ZIP")
            if run["path"] == REMEDY and dest not in REMEDY_FILES:
                raise ValueError("unexpected recovery study member")
            if run["path"] == ADAPTIVE:
                if dest == "audit/adaptive.json":
                    adaptive_expected = adaptive_inventory(content)
                elif not re.fullmatch(r"audit/k[0-3][0-9]x[0-3][0-9]_(?:direct|binary|signed|skew|shared|joint)\.json", dest):
                    raise ValueError("unexpected adaptive file")
            if run["path"] == MIRROR and not re.fullmatch(
                    r"audit/(?:k[0-3][0-9]x[0-3][0-9]_(?:direct|binary|signed|skew|shared|joint)\.json|"
                    r"(?:prepare|left|right|fpga)\.json|fpga\.csv)", dest):
                raise ValueError("unexpected mirror study record")
            if run["path"] == DSP_LAYER and dest not in {
                    "audit/density.json", "audit/rectangles.json", "audit/comparisons.json"}:
                raise ValueError("unexpected DSP density file")
            if run["path"] == WIRES and not re.fullmatch(
                    r"audit/(summary|(?:area[123]?|clock35)(?:-(?:9|10|11)){3})\.json",dest):
                raise ValueError("unexpected wire sensitivity artifact")
            if run["path"] == BLOCK and not re.fullmatch(
                    r"audit/(?:sv1|counter_two|dual|toggle_area|toggle_delay|practice|plain|ring|phase_two|phase_four_area|phase_four)\.json",dest):
                raise ValueError("unexpected block comparison file")
            if run["path"] == DEVICES and dest not in {
                    "audit/sv1/labels.json","audit/top_labels/flat.json","audit/top_labels/inventory.json"
                    } and not re.fullmatch(
                    r"audit/(?:(?:sv1|counter_two|dual|toggle_area|toggle_delay|practice|plain|ring|phase_two|phase_four_area|phase_four)/)?(?:inventory|deep|flat)\.json", dest):
                raise ValueError("unexpected device report")
            if run["path"] == CONTROLCASE and dest not in {
                    "audit/references.json", "audit/scores.csv", "audit/summary.json"}:
                raise ValueError("unexpected reference study artifact")
            if run["path"] == CROSSMAP and not re.fullmatch(
                    r"audit/((classes|summary|(area|delay)-(paths|measurements|reports-[0-9]{3}))\.json|scores\.csv)", dest):
                raise ValueError("unexpected common-choice artifact")
            if run["path"] == CELL_AUDIT and dest not in {"audit/inventory.json","audit/deep.json","audit/drc.json"}:
                raise ValueError("unexpected one-tile LVS or DRC file")
            if run["path"] == ACCUMULATOR and not re.fullmatch(
                    r"audit/(design|trials|reports|selection|paths)\.json",dest):
                raise ValueError("unexpected accumulator audit file")
            if run["path"] == TOGGLE and not re.fullmatch(
                    r"audit/(implementation|selection|paths|trials|reports|gates)\.json", dest):
                raise ValueError("unexpected perturbation file")
            if run["path"] == FOOTPRINT and dest != "audit/replay.json" and not re.fullmatch(
                    r"audit/(separate|common)-phase_(two|four_area)/(add|fir)_(draw|search)-(ff|tt|ss)-[01][0-9]\.json", dest):
                raise ValueError("unexpected footprint report")
            if run["path"] == PAIRED and dest != "audit/replay.json" and not re.fullmatch(
                    r"audit/(period/(reference|dual|counter_two)|lead/dual)/(add|fir)_(draw|search)-(ff|tt|ss)-[01][0-9]\.json", dest):
                raise ValueError("unexpected timed path")
            if run["path"] == EXERCISE and dest not in {
                    "audit/polarity.json", "audit/summary.json", "audit/paths.csv", "audit/gates.json",
                    "audit/all-pairs.json", "audit/all-pairs.csv", "audit/supplement.json",
                    "audit/diagnostic.json"}:
                raise ValueError("unexpected path audit output")
            if dest in meta["files"]:
                raise ValueError("duplicate destination")
            insert(dest, content)
            meta["files"][dest] = hashlib.sha256(content).hexdigest()
            count += 1
        print(a["name"], count, "files", flush=True)
        meta["artifacts"].append(dict(receipt, selected=count))
    if (any(a["name"] == CARRIER27 + run["head_sha"] for a in meta["artifacts"])
            and (len(meta["artifacts"]) != 1 or set(meta["files"]) != CARRIER27_FILES)):
        raise ValueError("unexpected carrier process comparison")
    if run["path"] == LINEAGE and set(meta["files"]) != LINEAGE_FILES:
        raise ValueError("unexpected two-vehicle evidence")
    if run["path"] == CALIBRATION_FILL and set(meta["files"]) != {
            "audit/density.json", "audit/comparisons.json", "audit/rectangles.json"}:
        raise ValueError("unexpected practice layout diagnostic")
    if run["path"] == CALIBRATION_LVS and set(meta["files"]) != CALIBRATION_REPORTS:
        raise ValueError("unexpected first-vehicle device evidence")
    if run["path"] in (PULSE, STORED) and set(meta["files"]) != PULSE_RECORDS:
        raise ValueError("incomplete pulse comparison")
    if run["path"] == PERIOD and set(meta["files"]) != PERIOD_RECORDS:
        raise ValueError("incomplete period comparison")
    if run["path"] == THERMAL and set(meta["files"]) not in (
            {"audit/frame.json"}, {"audit/issue.json"}, {"audit/assessment.json"}):
        raise ValueError("publish exactly one aggregate temperature report")
    if run["path"] == OUTLINE_PEX and set(meta["files"]) != CAPS_FILES:
        raise ValueError("missing outline capacitor outputs")
    if run["path"] == OUTLINE_CHECK and set(meta["files"]) != OUTLINE_TIMES:
        raise ValueError("missing outline timing reports")
    if run["path"] == OUTLINE_DEVICES and set(meta["files"]) != OUTLINE_FILES:
        raise ValueError("missing outline device reports")
    if run["path"] == MONITOR_DEVICES and set(meta["files"]) != MONITOR_DEVICES_REPORTS:
        raise ValueError("incomplete monitor-devices comparison")
    if run["path"] == MONITOR_EXERCISE and set(meta["files"]) != MONITOR_EXERCISE_REPORTS:
        raise ValueError("incomplete monitor-exercise comparison")
    if run["path"] == MONITORS and set(meta["files"]) != MONITOR_FILES:
        raise ValueError("incomplete paired monitor comparison")
    if run["path"] == ANALYSIS and set(meta["files"]) != ANALYSIS_FILES:
        raise ValueError("unexpected first-vehicle timing evidence")
    if run["path"] == REMEDY and set(meta["files"]) != REMEDY_FILES:
        raise ValueError("incomplete recovery experiment")
    if incomplete_adaptive:
        with open("benchmark/mirror/incomplete/requests.json") as fp:
            request = json.load(fp)
        if (len(request["successful"]) != 64 or request["source"] != run["head_sha"]
                or request["interrupted"] != "k27x31_signed" or request["claims"]):
            raise ValueError("different incomplete panel")
        adaptive_expected = {"audit/" + k + ".json" for k in request["successful"] + [request["interrupted"]]}
    if run["path"] == ADAPTIVE and set(meta["files"]) != adaptive_expected:
        raise ValueError("adaptive coverage mismatch")
    if run["path"] == MIRROR:
        artifact, = meta["artifacts"]
        stage = artifact["name"].split("-")[2]
        groups = {k.split("_")[0] for k in meta["files"] if "_" in k}
        files = {f"{k}_{m}.json" for k in groups
                 for m in ("direct", "binary", "signed", "skew", "shared", "joint")}
        files.add(f"audit/{stage}.json")
        if stage == "prepare":
            files.update(["audit/fpga.json", "audit/fpga.csv"])
        if len(groups) != 51 or set(meta["files"]) != files:
            raise ValueError("incomplete mirror study")
    if run["path"] == DSP_LAYER and len(meta["files"]) != 3:
        raise ValueError("incomplete DSP density audit")
    if run["path"] == FOOTPRINT and len(meta["files"]) != 193:
        raise ValueError("missing footprint reports")
    if run["path"] == PEX:
        core = {"audit/" + k for k in PEX_REPORTS}
        if set(meta["files"]) not in (core, core | {"audit/repeat.json"}):
            raise ValueError("missing extraction summaries")
    if run["path"] == CELL_AUDIT and len(meta["files"]) != 3:
        raise ValueError("missing one-tile LVS or DRC result")
    if run["path"] == ACCUMULATOR and len(meta["files"]) != 5:
        raise ValueError("incomplete accumulator study")
    if run["path"] == CONTROLCASE and len(meta["files"]) != 3:
        raise ValueError("incomplete reference study")
    if run["path"] == DEVICES:
        dirs = {k.rsplit("/", 1)[0] for k in meta["files"]}
        if not dirs or any(d+"/inventory.json" not in meta["files"] or
                           not any(d+"/"+m+".json" in meta["files"] for m in ("deep","flat"))
                           for d in dirs):
            raise ValueError("missing device verification results")
    if run["path"] == CROSSMAP:
        want = {"audit/classes.json","audit/summary.json","audit/scores.csv"}
        for m in ("area", "delay"):
            want.update(f"audit/{m}-{n}.json" for n in ("paths", "measurements", "reports-000"))
        if not want <= meta["files"].keys():
            raise ValueError("incomplete common-choice audit")
    if run["path"] == PROBE and len(meta["files"]) != 5:
        raise ValueError("probe demo incomplete")
    if not meta["files"] or (not kit and run["path"] in BUILD and "submission/" + CHIP + ".gds" not in meta["files"]):
        raise ValueError("required artifacts absent")
    insert("manifest.json", (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode())
    insert("README.md", ("# Silicon Verdict build record\n\n[Original workflow](" +
                         run["html_url"] + ") concluded **" + run["conclusion"] +
                         "**. Check manifest.json for provenance and hashes. "
                         "No fabricated device or hardware measurements are implied. "
                         "[Sources, license and notices](https://github.com/" + REPO +
                         "/tree/" + run["head_sha"] + ").\n").encode())
    tree = execute("git", "write-tree").decode().strip()
    commit = execute("git", "commit-tree", tree, "-m", "Archive outputs of build " + run_id).decode().strip()
    # Parentless commit and ordinary push. An existing branch cannot be overwritten.
    prefix = "kit-" if kit else "evidence-"
    execute("git", "push", "origin", commit + ":refs/heads/codex/" + prefix + run_id)
    print(run_id, commit, flush=True)


if __name__ == "__main__":
    ids = os.environ["RUN_IDS"].split()
    if len(ids) not in range(1, 9) or any(not re.fullmatch(r"\d{8,14}", i) for i in ids):
        raise SystemExit("invalid run IDs")
    for identifier in ids:
        publish(identifier)
