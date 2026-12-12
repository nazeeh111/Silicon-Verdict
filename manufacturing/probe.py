"""Reconstruct both one-bit AREA 0 builds or produce an offline review ZIP."""
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
import zipfile

from characterization.toggle.audit import check_receipts
from characterization.toggle.frame import OUT, ROOT, stage_toggle
from .kit import archive
from .records import (HERE, REPOSITORY, TOP, compare, digest, formatted, from_zip,
                      require, tree)

STORE = HERE/"probe"
ORDER = ["area","repeat_area"]


def sources():
    return json.loads((OUT/"builds.json").read_bytes())


def collect(dest, fetch=False):
    require(not dest.exists(), "restore into a new directory")
    dest.mkdir(parents=True)
    items = {}
    for mode in ORDER:
        pin = sources()[mode]
        files = tree(pin["evidence"],fetch)
        raw = tree(pin["archive"],fetch)["tt_submission.zip"]
        meta = files["manifest.json"]
        require(digest(meta) == pin["manifest"],"altered manifest")
        (dest/(mode+".json")).write_bytes(meta)
        (dest/(mode+".zip")).write_bytes(raw)
        for k,v in json.loads(meta)["files"].items():
            require(digest(files[k]) == v,"altered object "+k)
            if not k.startswith("submission/"):
                items[v] = files[k]
    with zipfile.ZipFile(dest/"reports.zip","w") as z:
        for k,v in sorted(items.items()):
            z.writestr(zipfile.ZipInfo(k),v,compress_type=zipfile.ZIP_DEFLATED,compresslevel=3)
    result = review(dest)
    (dest/"reproduction.json").write_bytes(formatted(result))
    return result


def review(base=STORE):
    staged = stage_toggle.stage("area")
    reports = from_zip((base/"reports.zip").read_bytes())
    used = set()
    pairs = []
    config = sources()
    for mode in ORDER:
        pin = config[mode]
        meta = (base/(mode+".json")).read_bytes()
        require(digest(meta)==pin["manifest"],"manifest digest changed")
        info = json.loads(meta)
        require(info["html_url"]==REPOSITORY+"/actions/runs/"+pin["run"] and
                info["path"]==".github/workflows/toggle.yaml" and info["conclusion"]=="success",
                "workflow identity")
        source = (base/(mode+".zip")).read_bytes()
        artifact, = [v for v in info["artifacts"] if v["name"]=="tt_submission"]
        require(len(source)==artifact["size_in_bytes"] and
                artifact["digest"]=="sha256:"+digest(source), "action archive changed")
        kit = from_zip(source)
        for key in ("src/project.v","test/tb.sv","src/config.json","info.yaml","docs/info.md","LICENSE"):
            path=staged/key if (staged/key).exists() else ROOT/key
            if key in kit:
                require(kit[key]==path.read_bytes(),"generated input differs "+key)
            else:
                require(key=="test/tb.sv","source missing "+key)
        files = {}
        for key,expect in info["files"].items():
            if key.startswith("submission/"):
                raw = kit["tt_"+key]
            else:
                raw = reports[expect]
                used.add(expect)
            require(digest(raw)==expect, "digest mismatch "+key)
            files[key]=raw
        require(b"TOGGLE PASS directions=256 added=4096" in files["gatelevel/results.xml"],
                "insufficient trigger coverage")
        pairs.append((info,files))
    require(reports.keys()==used,"extra report")
    result=compare(pairs, gate_count=29005)
    require(result["total_files"]==96,"different inventory")
    summary=json.loads((OUT/"area/implementation.json").read_bytes())
    require(result["builds"][0]["gds_sha256"]==summary["gds_sha256"] and
            digest((base/"area.zip").read_bytes())==summary["kit"],"not the study artifact")
    if base.resolve()==STORE.resolve():
        require((STORE/"reproduction.json").read_bytes()==formatted(result),"stale rerun report")
    return result


def payload():
    result = review()
    decision = check_receipts("area")
    staged = stage_toggle.stage("area")
    meta = result["builds"][0]
    require(decision["gds_sha256"]==meta["gds_sha256"],"GDS identity")
    body={"original/tt_submission.zip":(STORE/"area.zip").read_bytes(),
          "checks/reproduction.json":formatted(result)}
    for key in ("src/project.v","src/config.json","info.yaml","docs/info.md",
                "test/tb.sv","test/Makefile","test/xunit.py","LICENSE","NOTICE"):
        path=staged/key if (staged/key).is_file() else ROOT/key
        body["source/"+key]=path.read_bytes()
    yml=(ROOT/".github/workflows/gds.yaml").read_text()
    require(yml.count("  push:")==1 and yml.count("permissions:")==1, "changed triggers")
    body["source/.github/workflows/gds.yaml"]=(yml.split("  push:",1)[0]+"permissions:"+
                                                yml.split("permissions:",1)[1]).encode()
    for key in ("lock.json","transfer.md","area/selection.json","area/implementation.json",
                "area/manifest.json","area/gates.json","contrasts.csv"):
        body["checks/"+key]=(OUT/key).read_bytes()
    for key in ("firmware/phase_controller.py","bench/toggle.md","bench/toggle.py",
                "asic/toggle.md","characterization/access-and-cost.md"):
        body["operator/"+key]=(ROOT/key).read_bytes()
    model=json.loads((OUT/"area/implementation.json").read_bytes())
    body["review.json"]=formatted(dict(schema="sv-engineering-review-v1",variant="toggle_area",
        gds_sha256=meta["gds_sha256"],process=meta["process"],top=TOP,tiles="1x2",
        original_kit_sha256=model["kit"],git_source=meta["commit"],pdk_build=meta["run"],
        authorization="no procurement or lab approval",evidence="pre_silicon",physical_observations=0,
        approved_for_submission=False, required=["carrier reachability and calibration",
        "shuttle integrator review and applicable foundry checks","approved all-in cost and final revision",
        "signed measurement plan bound to the original GDS"]))
    body["README.md"]=f"""# Input-bit probe · engineering review

Check this package against the separately published digest, then run
`shasum -a 256 -c SHA256SUMS` from the extracted directory.
The original Tiny Tapeout archive is intact. Its GDSII SHA-256 is
`{meta["gds_sha256"]}`. The [hardening run]({meta["run"]})
identifies the generator revision.

The source folder is a standalone project with the staged stimulus circuit,
testbench and a manual hardening workflow. From source/test, run make with
Python and Icarus Verilog. Expect 29,005 checks. No payment, registration or
fabrication action is present. This is a macro with digital shuttle pins.

The frozen comparisons concern the lead of a one-bit perturbation at UI0
before the capture edge. They do not imply a clock frequency. The primary
search conditions on stable side inputs. The more conservative SDF
screen does not clear the four selected trials at 25 ps. Test the proposed
setup on a surrogate before considering hardware.

The checks folder preserves the development predictions and layout identity.
The operator folder is a reference excerpt. Run the [measurement software]({REPOSITORY}/blob/main/bench/toggle.md)
from the full repository. A separate operating procedure, qualified equipment
and physical forecast freeze are still required. No hardware testing or
submission is authorized by this package.
""".encode()
    from .devices.review import attach
    attach(body)
    body["SHA256SUMS"]="".join(f"{digest(b)}  {k}\n" for k,b in sorted(body.items())).encode()
    return body


def write(dest):
    body=payload()
    raw=archive(body)
    require(from_zip(raw)==body,"review archive round trip")
    dest.mkdir(parents=True,exist_ok=True)
    path=dest/"silicon-verdict-toggle-area-review.zip"
    if path.exists():
        require(path.read_bytes()==raw,"refusing to replace a different review")
    else:
        with path.open("xb") as f:
            f.write(raw)
    return f"{digest(raw)}  {path.name}"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch",action="store_true")
    g=p.add_mutually_exclusive_group()
    g.add_argument("--restore",type=Path)
    g.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.fetch and not a.restore:
        p.error("supply --restore DEST with --fetch")
    with redirect_stdout(sys.stderr):
        if a.out:
            message=write(a.out)
        else:
            result=collect(a.restore,a.fetch) if a.restore else review()
            message=f"{result['exact_files']}/{result['total_files']} exact. GDS differs only by timestamps."
    print(message)
    print("HOLD. Engineering review only.",file=sys.stderr)


if __name__=="__main__":
    main()
