"""Select public main-run files in memory. Never execute an artifact or change a ref."""

import argparse
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path

from manufacturing.records import digest, require

from . import delivery as d
from . import stage

SOURCE = "e6c1069bb6f2680db10296b8e1aed13950b11c5b"
ARTIFACTS = ("tt_submission", "GDS_logs", "precheck_reports", "gatelevel_test_results")
SCOPE = re.compile(
    r"ABC: Error: The network is combinational\.|\+ global_placement -density |GPL-(?:0023|1004|0063|0057|0302)\]"
)
LIMIT = 64 * 1024 * 1024


def api(path):
    require(
        re.fullmatch(
            r"(?:runs/[0-9]+(?:/jobs|/artifacts)?|jobs/[0-9]+/logs|artifacts/[0-9]+/zip)",
            path,
        ),
        "only project run evidence",
    )
    cmd = ["gh", "api", f"repos/{d.REPO}/actions/" + path]
    if path.endswith("/logs"):
        # Some gh versions block even piped, colorized logs. Never display
        # that stream. Retain only printable, bounded placement lines below.
        probe = subprocess.run(
            ["gh", "api", "--allow-escape-sequences", "--help"],
            capture_output=True,
            check=False,
            timeout=20,
        )
        if probe.returncode == 0:
            cmd.append("--allow-escape-sequences")
    return subprocess.check_output(cmd, timeout=300)


def select(z, original):
    hits = [x for x in z.infolist() if x.filename == original]
    require(
        len(hits) == 1
        and 0 < hits[0].file_size <= 4_000_000
        and hits[0].compress_type in (0, 8)
        and not hits[0].flag_bits & 1,
        "missing, duplicate or oversized member " + original,
    )
    return z.read(hits[0])


def download(mode, run, revision=SOURCE):
    stage.split(mode)
    require(type(run) is int and run > 0 and revision == SOURCE, "unregistered source")
    return read_run(mode, run, revision, d.FREEZE, d.audit_sources)


def read_run(mode, run, revision, freeze, audit_sources):
    """Read the existing public single-tile jobs with a project-specific source lock."""
    require(
        type(run) is int
        and run > 0
        and re.fullmatch("[0-9a-f]{40}", revision)
        and re.fullmatch("[0-9a-f]{40}", freeze),
        "revision or run",
    )
    url = f"runs/{run}"
    data = json.loads(api(url))
    require(
        data["repository"]["full_name"]
        == data["head_repository"]["full_name"]
        == d.REPO
        and data["repository"]["private"] is False
        and data["head_branch"] == "main"
        and data["head_sha"] == revision
        and data["event"] == "workflow_dispatch"
        and data["html_url"] == d.ROOT_URL + str(run)
        and data["path"] == ".github/workflows/recurrence.yaml"
        and data["status"] == "completed"
        and data["conclusion"] == "success"
        and data["run_attempt"] == 1,
        "not a completed first main build",
    )
    jobs = json.loads(api(url + "/jobs"))["jobs"]
    require(
        len(jobs) == 3
        and all(x["conclusion"] == "success" and x["run_id"] == run for x in jobs),
        "job failure",
    )
    ids = {x["name"]: x["id"] for x in jobs}
    require(set(ids) == {"gds", "precheck", "gl_test"}, "unexpected jobs")
    log = api(f"jobs/{ids['gds']}/logs").decode("utf-8", errors="replace")
    log = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", log)
    require(
        any(line.rstrip().endswith(f"DESIGN: {mode}") for line in log.splitlines()),
        "different requested mode",
    )
    lines = [line.rstrip() for line in log.splitlines() if SCOPE.search(line)]
    require(
        lines
        and all(
            len(line) < 550 and line.isascii() and line.isprintable() for line in lines
        ),
        "bad placement observations",
    )
    files = {"placement.txt": ("\n".join(lines) + "\n").encode()}
    artifacts = json.loads(api(url + "/artifacts"))["artifacts"]
    require(
        len(artifacts) == 5
        and {a["name"] for a in artifacts} == set(ARTIFACTS) | {"gds_render"},
        "unexpected outputs",
    )
    meta = {
        "mode": mode,
        "branch": "main",
        "sha": revision,
        "freeze": freeze,
        "run": run,
        "jobs": ids,
        "attempt": 1,
        "workflow": data["path"],
        "repository": d.REPO,
        "artifacts": {},
        "created": data["created_at"],
        "finished": data["updated_at"],
    }
    for name in ARTIFACTS:
        a = next(x for x in artifacts if x["name"] == name)
        require(
            not a["expired"]
            and 0 < a["size_in_bytes"] < LIMIT
            and re.fullmatch("sha256:[0-9a-f]{64}", a["digest"]),
            "artifact identity",
        )
        raw = api(f"artifacts/{a['id']}/zip")
        require(
            len(raw) == a["size_in_bytes"] and "sha256:" + digest(raw) == a["digest"],
            "changed ZIP",
        )
        meta["artifacts"][name] = {
            "sha256": digest(raw),
            "id": a["id"],
            "size": len(raw),
        }
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if name == "tt_submission":
                require(
                    {
                        s
                        for s in z.namelist()
                        if s.startswith("tt_submission/") and not s.endswith("/")
                    }
                    == {"tt_submission/" + k for k in d.SUBMISSION},
                    "submission inventory",
                )
                for k in d.SOURCE:
                    files[k] = select(z, k)
                audit_sources(mode, files)
                for k in d.SUBMISSION:
                    files["submission/" + k] = select(z, "tt_submission/" + k)
            elif name == "GDS_logs":
                for k in (*d.REPORTS, d.LVS, *d.CHECKS):
                    files[k] = select(z, "runs/wokwi/" + k.removeprefix("reports/"))
                for key, suffix in (
                    (d.SPEF, "spef/nom/" + d.TOP + ".nom.spef"),
                    (d.NET, "nl/" + d.TOP + ".nl.v"),
                ):
                    require(
                        files[key] == select(z, "runs/wokwi/final/" + suffix),
                        "cross-artifact mismatch",
                    )
            elif name == "precheck_reports":
                for k in d.PRECHECK:
                    files["precheck/" + k] = select(z, k)
            else:
                files["gatelevel/results.xml"] = select(z, "results.xml")
        print(mode, name, len(raw), digest(raw), flush=True)
    return meta, files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=stage.MODES)
    parser.add_argument("run", type=int)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--collect-only",
        action="store_true",
        help="record exact public members before interpreting a new netlist",
    )
    args = parser.parse_args()
    path = args.out / args.mode
    if (path / "delivery.json").is_file():
        old = d.package(args.mode, args.out, prove=True)[0]
        require(old["run_data"]["run"] == args.run, "wrong existing run")
        print(args.mode, "previously checked", old["archive_sha256"])
        return
    if path.exists():
        stamp = json.loads((path / "capture.json").read_bytes())
        meta = stamp["run_data"]
        packet = (path / "delivery.tar.xz").read_bytes()
        require(
            meta["mode"] == args.mode
            and meta["run"] == args.run
            and meta["sha"] == SOURCE
            and digest(packet) == stamp["archive_sha256"]
            and stamp["approved"] is stamp["physical"] is False
            and stamp["decision"] == "HOLD",
            "unaligned capture",
        )
        files = d.recover(packet)
    else:
        meta, files = download(args.mode, args.run)
        packet = d.archive(files)
        require(d.recover(packet) == files, "capture readback")
        stamp = {
            "run_data": meta,
            "archive_sha256": digest(packet),
            "evidence": "isolated_macro",
            "approved": False,
            "physical": False,
            "decision": "HOLD",
        }
        d.write(path, {"capture.json": d.formatted(stamp), "delivery.tar.xz": packet})
    if args.collect_only:
        print(args.mode, args.run, "captured", len(files), digest(packet))
        return
    d.save(args.mode, meta, files, args.out)
    print(
        args.mode,
        args.run,
        "verified selected files",
        len(files),
        d.package(args.mode, args.out)[0]["archive_sha256"],
    )


if __name__ == "__main__":
    main()
