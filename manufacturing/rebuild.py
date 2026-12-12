"""Verify two separate hardenings each for the Johnson and dual-mode macros."""
import argparse
import json
import math
from pathlib import Path
import zipfile

from .records import (HERE, REPOSITORY, TOP, compare, digest, formatted, from_zip,
                      require, tree)

STORE = HERE / "candidates"
# Actions run, evidence commit, unmodified ZIP commit, manifest SHA-256.
BUILDS = {
    "counter_two": ("counter", 16717, [
        ("48941617128", "cbd138c427e9ea5fd33a6e81393f86092d452195",
         "088fe4de19533b2e3d7608fec827c2db9b0c8375",
         "4825e2a5cdb182c68622c9caffc0659ee96551fe13f1434c8bf21beac2c650c9"),
        ("48952028363", "ce1f1c0fc96c720be36504cc4e1c089f416b3649",
         "627359fce35391c304011633824f7d85e2447816",
         "cfb45e10d090af1ac37f4324c90b9f304a1325fb9c110abd86497e6177dc8398"),
    ]),
    "dual": ("matrix", 24909, [
        ("48945894384", "7c02a5bd04c66896125f74b181ba5cc64ebb7f92",
         "2cde82eba61a9fb1a7ca442b515929bef595aaeb",
         "5313557ef79d09522b0cece4122f648208b4c6fd553a40582a42ffb4fabc3512"),
        ("48952038557", "36a49bb1b72aa0cb86c71191eab322e200788999",
         "12b75387cdec350e3d359d0555c8bff4703c74fd",
         "8facc6f4278782690f8aa73f8b3bbad77f48a3782cb6135525427f16c93ea28c"),
    ]),
}
REPORTS = "reports.zip"


def metadata(pins, workflow, raw):
    require(digest(raw) == pins[3], "pinned manifest digest")
    obj = json.loads(raw)
    require(obj["conclusion"] == "success" and len(obj["files"]) == 96 and
            obj["html_url"] == REPOSITORY + "/actions/runs/" + pins[0] and
            obj["path"] == ".github/workflows/" + workflow + ".yaml", "build provenance")
    return obj


def kit_name(label, i):
    return label + ("-repeat" if i else "") + ".zip"


def validate_kit(info, raw):
    artifact, = [r for r in info["artifacts"] if r["name"] == "tt_submission"]
    require(artifact["digest"] == "sha256:" + digest(raw) and
            artifact["size_in_bytes"] == len(raw), "archive integrity")
    members = from_zip(raw)
    outputs = {k[3:]: v for k, v in members.items() if k.startswith("tt_submission/")}
    require(len(outputs) == 10 and outputs.keys() <= info["files"].keys(), "kit outputs")
    for name, content in outputs.items():
        require(digest(content) == info["files"][name], "kit/manifest " + name)
    return members, outputs


def collect(dest, fetch):
    """The evidence trees and Actions ZIP trees are separately authenticated."""
    dest.mkdir(parents=True, exist_ok=True)
    reports = {}
    for label, (workflow, _, revisions) in BUILDS.items():
        for i, pins in enumerate(revisions):
            files = tree(pins[1], fetch)
            raw = tree(pins[2], fetch)["tt_submission.zip"]
            meta = metadata(pins, workflow, files["manifest.json"])
            _, kit = validate_kit(meta, raw)
            for name, expected in meta["files"].items():
                require(digest(files[name]) == expected, name)
                if name not in kit:
                    reports[expected] = files[name]
            (dest/(pins[0]+".json")).write_bytes(files["manifest.json"])
            (dest/kit_name(label, i)).write_bytes(raw)
    with zipfile.ZipFile(dest/REPORTS, "w") as z:
        for key, data in sorted(reports.items()):
            z.writestr(zipfile.ZipInfo(key), data, compress_type=zipfile.ZIP_DEFLATED,
                       compresslevel=9)


def review_pair(label, folder, reports, used):
    workflow, total, revisions = BUILDS[label]
    runs = []
    kits = []
    unavailable = []
    for i, pins in enumerate(revisions):
        info = metadata(pins, workflow, (folder/(pins[0]+".json")).read_bytes())
        raw = (folder/kit_name(label, i)).read_bytes()
        members, outputs = validate_kit(info, raw)
        kits.append(members)
        for name, expected in info["files"].items():
            if name not in outputs:
                outputs[name] = reports[expected]
                used.add(expected)
            require(digest(outputs[name]) == expected, name)
        require(outputs.keys() == info["files"].keys(), "inventory")
        bad = sorted(k for k, v in json.loads(outputs["final/metrics.json"]).items()
                     if type(v) is float and not math.isfinite(v))
        require(all(k.split("__corner:")[0] == "timing__setup_r2r__ws" for k in bad),
                "unexpected nonfinite metric")
        unavailable.append(bad)
        runs.append((info, outputs))
    result = compare(runs, gate_count=total)
    require(unavailable[0] == unavailable[1], "summary availability changed")
    a, b = kits
    for key in ("LICENSE", "info.yaml", "src/project.v", "src/config.json", "docs/info.md"):
        require(a[key] == b[key], "source input changed " + key)
    publications = sorted(k for k in a.keys() | b.keys()
                          if not k.startswith("tt_submission/") and a.get(k) != b.get(k))
    require(all(k.startswith("docs/") for k in publications), "different project inputs")
    reports_checked = [k for k in runs[0][1] if k.endswith(("/max.rpt", "/min.rpt"))]
    require(len(reports_checked) == 6 and
            all(runs[0][1][k] == runs[1][1][k] and runs[0][1][k] for k in reports_checked),
            "timing reports changed or missing")
    record = json.loads((HERE/"comparison"/(label+".json")).read_bytes())
    require(record["gds_sha256"] == result["builds"][0]["gds_sha256"] and
            record["kit"] == digest((folder/kit_name(label, 0)).read_bytes()) and
            record["netlist"] == digest(runs[0][1]["submission/"+TOP+".v"]),
            "candidate identity mismatch")
    result.update(variant=label, kit_documentation_changes=publications,
                  unavailable_metrics=unavailable[0], exact_min_max_reports=sorted(reports_checked),
                  gate_readbacks_each=total)
    return result


def verify(folder=STORE):
    data = from_zip((folder/REPORTS).read_bytes())
    used = set()
    result = {label: review_pair(label, folder, data, used) for label in BUILDS}
    require(data.keys() == used, "unexpected reports")
    if folder.resolve() == STORE.resolve():
        require(formatted(result) == (STORE/"reproduction.json").read_bytes(), "stale report")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--restore", type=Path, help="restore from Git objects in a new directory")
    p.add_argument("--fetch", action="store_true", help="fetch pinned commits for --restore")
    a = p.parse_args()
    if a.fetch and not a.restore:
        p.error("supply --restore DEST with --fetch")
    if a.restore:
        require(not a.restore.exists(), "use a fresh destination")
        collect(a.restore, a.fetch)
        result = verify(a.restore)
        (a.restore/"reproduction.json").write_bytes(formatted(result))
        if (STORE/"reproduction.json").exists():
            require((STORE/"reproduction.json").read_bytes() == formatted(result), "different evidence")
    else:
        result = verify()
    for label, r in result.items():
        print(label, r["exact_files"], "/", r["total_files"], "exact,",
              r["gds_date_records"], "GDS date records,",
              len(r["unavailable_metrics"]), "unavailable summary fields")


if __name__ == "__main__":
    main()
