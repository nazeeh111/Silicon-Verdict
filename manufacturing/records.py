"""Authenticate two TT builds, reconstruct the files and compare reruns.

All calculations run offline after checkout. Pass --fetch to rebuild the local
record from the pinned, independent public evidence trees. No workflow archive
is executed. The original action ZIPs retain their exact SHA-256 identities.
"""
import argparse
import csv
from hashlib import sha256
import io
import math
import json
from pathlib import Path
import re
import struct
import subprocess
import tarfile
from xml.etree import ElementTree as ET
import zipfile

HERE = Path(__file__).resolve().parent
BASE = HERE / "sv1"
TOP = "tt_um_silicon_verdict"
REV = "e73adb4045731ddec21634146d536380057f6a26"
REPOSITORY = "https://github.com/nazeeh111/Silicon-Verdict"
# run, evidence tree, kit tree, manifest sha256
PINS = [
    ("48936182704", "2c162310f78ade9ed62de24ebaae37e77a7d4113",
     "05f49faa05832a10335cfe633c3331abd09b37a1", "e9fa886c34c7c501ada362a07f96b62e4c25af87e76979d63b8a5f5089391a50"),
    ("48938314080", "68c0542adbcc5a450328fe9f2be20adf796886a1",
     "ac552454418ce2eee38bc849c1c2fe8a7f11242b", "562179e5d5a69195d3f55c67ef2ef875048e5d06dd1a62a6c924f1ce591afc4c"),
]
KIT = ("tt_submission.zip", "repeat.zip")
REPORTS = "reports.zip"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(data):
    return sha256(data).hexdigest()


def formatted(obj):
    return (json.dumps(obj, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()


def tree(sha, download=False):
    if download:
        subprocess.run(["git", "fetch", "--no-tags", REPOSITORY+".git", sha], check=True)
    raw = subprocess.check_output(["git", "archive", "--format=tar", sha])
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tr:
        return {f.name: tr.extractfile(f).read() for f in tr if f.isfile()}


def from_zip(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = z.namelist()
        require(len(set(names)) == len(names), "duplicate archive name")
        require(0 < sum(f.file_size for f in z.infolist()) < 128*1024**2, "archive size")
        return {key: z.read(key) for key in names}


def metadata(index, raw):
    run, _, _, commitment = PINS[index]
    require(digest(raw) == commitment, "evidence manifest changed")
    data = json.loads(raw)
    require(data["conclusion"] == "success" and data["html_url"] ==
            REPOSITORY+"/actions/runs/"+run and data["path"] == ".github/workflows/gds.yaml", "untrusted run")
    return data


def validate_kit(data, blob):
    target, = [r for r in data["artifacts"] if r["name"] == "tt_submission"]
    require(len(blob) == target["size_in_bytes"] and "sha256:"+digest(blob) == target["digest"], "kit integrity")
    files = from_zip(blob)
    for key in ("src/project.v", "src/config.json", "info.yaml", "LICENSE"):
        require(files[key] == (HERE.parent/key).read_bytes(), "changed project input " + key)
    require("docs/info.md" in files, "missing pin and operating guide")
    return {"submission/"+k.split("/", 1)[1]:v for k,v in files.items() if k.startswith("tt_submission/")}


def unpack(folder=BASE):
    reports = from_zip((folder/REPORTS).read_bytes())
    outputs = []
    for i, (run, _, _, _) in enumerate(PINS):
        data = metadata(i, (folder/(run+".json")).read_bytes())
        files = validate_kit(data, (folder/KIT[i]).read_bytes())
        require(len(files)==10, "incomplete manufacturing bundle")
        for k, expected in data["files"].items():
            if k not in files:
                files[k] = reports[expected]
            require(digest(files[k]) == expected, k)
        require(set(files)==set(data["files"]), "evidence differs")
        outputs.append((data,files))
    return outputs


def restore(target, fetch):
    target.mkdir(exist_ok=True, parents=True)
    reports = {}
    for i, (run, sha, kit, _) in enumerate(PINS):
        src, raw = tree(sha, fetch), tree(kit, fetch)["tt_submission.zip"]
        data = metadata(i, src["manifest.json"])
        members = validate_kit(data, raw)
        for k, expected in data["files"].items():
            require(digest(src[k]) == expected, k)
            if k in members:
                require(src[k] == members[k], "archive differs " + k)
            else:
                reports[expected] = src[k]
        (target/KIT[i]).write_bytes(raw)
        (target/(run+".json")).write_bytes(src["manifest.json"])
    with zipfile.ZipFile(target/REPORTS, "w") as out:
        for name, payload in sorted(reports.items()):
            out.writestr(zipfile.ZipInfo(name), payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return unpack(target)


def normalize_gds(raw):
    """Normalize only GDSII BGNLIB and BGNSTR timestamps, keeping record order."""
    pos = 0
    count = 0
    b = bytearray(raw)
    while pos < len(b):
        require(len(b)-pos >= 4, "truncated GDS header")
        size, code = struct.unpack_from(">HH", b, pos)
        require(4 <= size <= len(b)-pos and size % 2 == 0, "bad GDS record")
        if code in (0x0102, 0x0502):
            require(size == 28, "unexpected GDS timestamp length")
            b[pos+4:pos+28] = bytes(24)
            count += 1
        pos += size
    require(count >= 2 and code == 0x0400, "missing structure or ENDLIB")
    return bytes(b), count


def csv_metrics(blob):
    return {k:v for k,v in list(csv.reader(io.StringIO(blob.decode())))[1:]}


def norm(name, content):
    if name.endswith(".gds"):
        return normalize_gds(content)[0]
    if name.endswith("metrics.json") or name.endswith("metrics.csv"):
        # LibreLane writes an Infinity sentinel in some setup_r2r summaries.
        # Keep it distinct from strings and finite values during comparison.
        if name.endswith(".json"):
            obj = json.loads(content)
            require(all(type(v) not in (list, dict) for v in obj.values()), "nested metrics")
            obj = json.loads(content, parse_constant=lambda token: ["nonfinite", token])
        else:
            obj = csv_metrics(content)
        return formatted({k:v for k,v in obj.items() if not re.fullmatch("global_route__fastroute__[a-z_]+_s", k)})
    if name.endswith("commit_id.json"):
        obj = json.loads(content)
        return formatted({k:v for k,v in obj.items() if k not in ("commit","workflow_url")})
    if name.endswith("results.xml"):
        doc = ET.fromstring(content)
        for el in doc.iter("testcase"):
            el.attrib.pop("time", None)
        return ET.tostring(doc)
    pattern = {".spef": rb'^\*DATE "[^"\n]+"$', ".sdf": rb'^ \(DATE "[^"\n]+"\)$',
               ".sdc": rb'^# [A-Za-z]{3} [A-Za-z]{3} [ \d]\d \d\d:\d\d:\d\d \d{4}$'}.get(Path(name).suffix)
    if pattern:
        content, n = re.subn(pattern, b"DATE", content, flags=re.M)
        require(n == 1, "unknown date format " + name)
    return content


def check(data, files, gate_count=15180, expected_fanout_faults=0, *, gate_trials=276):
    ident = json.loads(files["submission/commit_id.json"])
    require(ident["commit"]==data["head_sha"] and ident["workflow_url"]==data["html_url"], "source mismatch")
    pdk = json.loads(files["submission/pdk.json"])
    require(pdk["PDK_VERSION"]==REV and pdk["PDK"]=="ihp-sg13cmos5l", "process revision")
    results = ET.fromstring(files["precheck/results.xml"])
    cases = [r.get("name") for r in results.iter("testcase")]
    require(len(set(cases))==10 and "KLayout SG13CMOS5L DRC" in cases and
            not any(results.findall(".//"+k) for k in ("failure","error","skipped")), "incomplete precheck")
    for k in ("drc_pin_label","drc_sg13cmos5l","drc_zero_area"):
        doc = ET.fromstring(files["precheck/"+k+".xml"])
        require(doc.tag=="report-database" and not list(doc.iter("item")), "DRC markers present")
    report = files["reports/66-netgen-lvs/reports/lvs.netgen.rpt"].decode()
    require("Final result: Circuits match uniquely." in report and "black boxes" in report, "LVS scope")
    require(f"PASS trials={gate_trials} checks={gate_count}".encode() in files["gatelevel/results.xml"], "gate regression")
    m = json.loads(files["final/metrics.json"])
    for name in ("flow__errors__count", "timing__unannotated_net_filtered__count",
                 "design__power_grid_violation__count", "design__max_slew_violation__count",
                 "design__max_cap_violation__count",
                 "route__antenna_violation__count","route__drc_errors","magic__drc_error__count",
                 "design__lvs_error__count","design__lvs_property_fail__count",
                 "design__lvs_unmatched_pin__count"):
        require(m[name] == 0, name)
    require(m["design__max_fanout_violation__count"] == expected_fanout_faults,
            "fanout constraint changed")
    for key in ("setup","hold"):
        slack = m["timing__"+key+"__ws"]
        require(math.isfinite(slack) and slack>0 and m["timing__"+key+"__tns"]==0, key+" timing")
    return dict(run=data["html_url"], commit=data["head_sha"], process=pdk, prechecks=cases,
                gds_sha256=digest(files["submission/"+TOP+".gds"]),
                spef_sha256=digest(files["submission/"+TOP+".nom.spef"]),
                lvs="unique macro match with black-box standard cells",
                setup_slack_ns=m["timing__setup__ws"], hold_slack_ns=m["timing__hold__ws"],
                area_um2=m["design__die__area"], signal_route_um=m["route__wirelength"],
                reported_warning_codes={k.split(":")[-1]:v for k,v in m.items() if k.startswith("flow__warnings__count:")})


def compare(outputs, gate_count=15180, *, gate_trials=276, expected_fanout_faults=0):
    record = [check(*result, gate_count=gate_count, gate_trials=gate_trials,
                    expected_fanout_faults=expected_fanout_faults) for result in outputs]
    (_,first),(_,repeat) = outputs
    require(first.keys() == repeat.keys(), "output inventory changed")
    changed = sorted(k for k in first if first[k] != repeat[k])
    for key in changed:
        require(norm(key,first[key]) == norm(key,repeat[key]), "substantive change in " + key)
    gds, count = normalize_gds(first["submission/"+TOP+".gds"])
    return dict(evidence="asic_implementation", submitted=False, powered_devices=0,
                builds=record, exact_files=len(first)-len(changed), total_files=len(first),
                metadata_differences=changed, gds_date_records=count, gds_normalized_sha256=digest(gds),
                spef_normalized_sha256=digest(norm("file.spef",first["submission/"+TOP+".nom.spef"])),
                compared_checks=["bit-exact OASIS, LEF, DEF and Verilog", "GDS excluding date records",
                                 "SPEF and SDF excluding dates", "post-route timing reports"])


def verify(folder=BASE):
    sources = unpack(folder)
    result = compare(sources)
    require(formatted(result)==(folder/"reproduction.json").read_bytes(), "stale comparison")
    return sources


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--fetch", action="store_true", help="recover raw records from public git trees")
    p.add_argument("--local-objects", action="store_true", help="recover using already-fetched git objects")
    p.add_argument("--out", type=Path, default=Path("build/recovered"))
    p.add_argument("--extract", type=Path, help="export verified reports by their original relative names")
    a = p.parse_args()
    dest = BASE
    if a.fetch or a.local_objects:
        dest = a.out
        results = restore(dest, a.fetch)
        (dest/"reproduction.json").write_bytes(formatted(compare(results)))
    verified = verify(dest)
    if a.extract:
        for i, (_,content) in enumerate(verified):
            for key, payload in content.items():
                f = a.extract/PINS[i][0]/key
                f.parent.mkdir(exist_ok=True, parents=True)
                require(not f.exists() or f.read_bytes()==payload, "refusing to overwrite " + key)
                if not f.exists():
                    f.write_bytes(payload)
    print("Verified two macro workflow records with black-box cell LVS.")
    print("All 96 files checked for each run. Fabrication approval remains separate.")
