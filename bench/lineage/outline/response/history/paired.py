"""Collect JSON and expanded reports for the same pin chain in a fresh STA per request."""

import argparse
import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import probe as paths
from .. import run, study
from . import probe as source

PLAN = "02988588fe9ab7f5369fa379438ec524b4e50c630fbc78db6b5b0669336b8d5e"
STAGE = "feedback-pinbuilds"
OUTPUT = source.p.REPORT / "pinbuilds"


def extend(query):
    lines = query.splitlines(keepends=True)
    (original,) = [t for t in lines if t.startswith("report_checks ")]
    tag = " -format json > result.json\n"
    require(
        original.endswith(tag)
        and original.count("-digits 8 ") == 1
        and lines[-1] == 'puts "END_PROBE"\n',
        "unrecognized signed report command",
    )
    more = original[: -len(tag)].replace("-digits 8 ", "-digits 9 ")
    return (
        query
        + more
        + " -no_line_splits -fields {input_pin} -format full_clock_expanded > precise.rpt\n"
        + 'puts "BUILD_COMPLETE"\n'
    )


def roster():
    require(
        digest((source.HERE / "transfer.md").read_bytes()) == PLAN,
        "different transfer target",
    )
    _, _, query = paths.roster()
    scripts = {k: extend(v[1]) for k, v in query.items()}
    require(
        len(scripts) == len(set(scripts.values())) == 690
        and all(
            digest(s.encode()) == k and scripts[k].startswith(s)
            for k, (_, s, _) in query.items()
        ),
        "query mismatch",
    )
    return scripts


def inputs(source_dir, net):
    raw = (source_dir / "source.json").read_bytes()
    require(digest(raw) == paths.PIN, "network input identity")
    meta = json.loads(raw)
    files = {}
    for fname, stored, sha in [
        ("chip.v", "chip.v", meta["inputs"]["chip.v"]),
        ("chip.sdc", "chip.sdc", meta["inputs"]["chip.sdc"]),
        ("chip.spef", net + ".spef", meta["inputs"][net]),
        *((k + ".lib", k + ".lib", v) for k, v in meta["libraries"].items()),
    ]:
        blob = (source_dir / stored).read_bytes()
        require(digest(blob) == sha, "different input " + fname)
        files[fname] = blob
    return files


def run_case(sta, prefix, scripts):
    def collect(k):
        folder = prefix / k
        folder.mkdir()
        (folder / "query.tcl").write_text(scripts[k])
        info = run.execute(
            [sta, "-no_init", "-no_splash", "-exit", "query.tcl"],
            folder,
            "BUILD_COMPLETE",
        )
        return (
            k,
            (folder / "result.json").read_text(),
            (folder / "precise.rpt").read_text(),
            info["warnings"],
        )

    paths_json, text, warnings = {}, {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for key, j, t, w in pool.map(collect, sorted(scripts)):
            paths_json[key] = j
            text[key] = t
            if w:
                warnings[key] = w
            if len(paths_json) % 100 == 0:
                print(len(paths_json), "of", len(scripts), "queries", flush=True)
    require(set(scripts) == set(paths_json) == set(text), "partial paths")
    return run.pack({"json": formatted(paths_json), "text": formatted(text)}), warnings


def main(version, sta):
    if version == "image":
        require(sta is None, "must use fixed image")
        sta = shutil.which("sta")
        require(
            sta
            and subprocess.check_output([sta, "-version"], text=True).strip()
            == "3.1.0",
            "different image STA",
        )
    else:
        require(
            version == "instrumented"
            and sta
            and digest(sta.read_bytes()) == study.BINARY,
            "different instrumented STA",
        )
        sta = str(sta.resolve())
    scripts = roster()
    dest = OUTPUT / version
    dest.mkdir(parents=True, exist_ok=False)
    warnings = {}
    for net in source.NETWORKS:
        work = source.p.BUILD / ("transfer-" + version + "-" + net)
        work.mkdir(exist_ok=False)
        for filename, data in inputs(source.DEST, net).items():
            (work / filename).write_bytes(data)
        pair, warnings[net] = run_case(sta, work, scripts)
        run.publish(dest, net, pair)
        print(net, len(warnings[net]), "queries with diagnostics", flush=True)
    run.publish(
        dest,
        "execution",
        {
            "plan": PLAN,
            "physical": False,
            "decision": "HOLD",
            "approved": False,
            "inputs": paths.PIN,
            "version": version,
            "image": source.p.IMAGE,
            "detailed_sta": study.BINARY,
            "query_sha256": digest(formatted(scripts)),
            "warnings": warnings,
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("version", choices=source.VERSIONS)
    cli.add_argument("--sta", type=Path)
    args = cli.parse_args()
    main(args.version, args.sta)
