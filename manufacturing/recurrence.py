"""Create or replay a deterministic two-tile DSP kit. Never operate a device."""
import argparse
import json
from pathlib import Path
import sys
import zipfile

from asic.accumulator import devices
from asic.recurrence import audit,evidence,stage,replay,mass
from bench.feedback import protocol,windows
from .dsp.verify import PINS,restore,audit as verify_standalone
from .records import compare,digest,formatted,from_zip,require,tree
from .kit import archive

STORE=Path(__file__).resolve().parent/"dsp"
NAME="silicon-verdict-dsp-review.zip"
BASE=stage.BASE
ROOT=stage.ROOT
RECORDS=BASE/"records"


def compact(folder,fetch):
    folder.mkdir(exist_ok=True,parents=True)
    ledger={}
    for key,(filename,expected,meta) in PINS.items():
        pin,m,files,raw=evidence.inputs(key,fetch)
        manifest=tree(pin["evidence"])["manifest.json"]
        require(digest(raw)==expected and digest(manifest)==meta,"changed workflow")
        (folder/(key+"-manifest.json")).write_bytes(manifest)
        for name,data in files.items():
            if not name.startswith("submission/"):
                ledger[digest(data)]=data
    with zipfile.ZipFile(folder/"records.zip","x") as out:
        for key,blob in sorted(ledger.items()):
            out.writestr(zipfile.ZipInfo(key),blob,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    return ledger


def core_parts(store=STORE):
    parts={"source/"+k:b.encode() for k,b in stage.project("two").items()}
    for key,(name,_,_) in PINS.items():
        parts["original/"+name]=(STORE/name).read_bytes()
        parts["signoff/"+key+"-manifest.json"]=(store/(key+"-manifest.json")).read_bytes()
        parts["signoff/"+key+".json"]=(STORE/(key+".json")).read_bytes()
    parts["signoff/records.zip"]=(store/"records.zip").read_bytes()
    return parts


def compare_kit(parts):
    sets=restore(parts)
    inputs=[(json.loads(parts["signoff/"+k+"-manifest.json"]),v) for k,v in sets.items()]
    result=compare(inputs,gate_count=12480,gate_trials=260)
    require(formatted(result)==(RECORDS/"repeat.json").read_bytes(),"repeat mismatch")
    for (label,files),observed in zip(sets.items(),result["builds"],strict=True):
        design=json.loads(parts["signoff/"+label+".json"])
        require(all(design[k]==v for k,v in observed.items()) and
                design["kit_sha256"]==PINS[label][1] and design["electrically_eligible"]
                and design["approved_for_submission"] is design["physical"] is False and
                design["stage"]==label and design["run_receipt"]==json.loads(
                    (BASE/"input"/(label+".json")).read_bytes()),"different source design")
        require(digest(files["submission/"+stage.TOP+".v"])==design["netlist"]
                and digest(files["final/sdc/"+stage.TOP+".sdc"])==design["sdc_sha256"]
                and design["forecast"]==digest((BASE/"forecast.json").read_bytes()),"chip inputs")
    devices.audit("two")
    return json.loads(parts["signoff/two.json"])


def verify_package(parts):
    verify_standalone(parts)
    design=compare_kit(parts)
    meta=json.loads(parts["review.json"])
    require(meta["original_kit_sha256"]==PINS["two"][1] and meta["git_source"]==design["commit"]
            and meta["pdk_build"]==design["run"] and meta["evidence"]=="pre_silicon"
            and meta["variant"]=="dsp_recurrence","wrong review metadata")
    require(parts["operator/bench/feedback/profiles.json"]==(protocol.HERE/"profiles.json").read_bytes()
            and digest(parts["operator/bench/feedback/profiles.json"])==protocol.PROFILES
            and protocol.profile("two")["gds"]==design["gds_sha256"],"controller")
    for key,path in parts.items():
        if key.startswith("checks/"):
            require((BASE/"silicon-checks/two"/Path(key).name).read_bytes()==path,"device report changed")
        if key.startswith("experiment/"):
            require((BASE/key.removeprefix("experiment/")).read_bytes()==path,"experiment changed")
    require({"checks/"+k+".json" for k in ("manifest","drc","deep","inventory")}<=parts.keys(),
            "device evidence incomplete")
    require(all("experiment/records/"+v in parts for v in
                ("proof.json","map-proof.json","extension.json","followup.json","population.json",
                 "two-selection.json","two-evaluation.json","monitor.json")),"timing evidence incomplete")
    return design


def payload():
    out=core_parts()
    data=compare_kit(out)
    out["verify.py"]=(STORE/"verify.py").read_bytes()
    out["source/NOTICE"]=(ROOT/"NOTICE").read_bytes()
    body=(ROOT/".github/workflows/gds.yaml").read_text()
    require(body.count("  push:")==body.count("permissions:")==1,"workflow changed")
    body=body.split("  push:",1)[0]+"permissions:"+body.split("permissions:",1)[1]
    body=body.replace("IHP physical verification","DSP hardening and review")
    out["source/.github/workflows/gds.yaml"]=body.encode()
    for filename in ("drc","inventory","deep","manifest"):
        out[f"checks/{filename}.json"]=(BASE/f"silicon-checks/two/{filename}.json").read_bytes()
    for filename in ("bench/__init__.py","bench/model.py","bench/trace.py","firmware/feedback.py",
                    *("bench/feedback/"+v for v in ("__init__.py","__main__.py","acquire.py",
                            "protocol.py","profiles.json","test_capture.py","windows.json","README.md"))):
        out["operator/"+filename]=(ROOT/filename).read_bytes()
    for sub in ("plan.md","extension.md","attempts.md","datasheet.md","forecast.json",
                "input/one-failure.json","input/two.json","input/two-repeat.json"):
        out["experiment/"+sub]=(BASE/sub).read_bytes()
    for path in sorted(RECORDS.iterdir()):
        if path.suffix in (".json",".csv"):
            out["experiment/records/"+path.name]=path.read_bytes()
    out["review.json"]=formatted(dict(schema="sv-engineering-review-v1",variant="dsp_recurrence",
        top=stage.TOP,git_source=data["commit"],tiles="1x2",pdk_build=data["run"],process=data["process"],
        approval_required=True,approved_for_submission=False,physical_observations=0,decision="HOLD",
        evidence="pre_silicon",original_kit_sha256=data["kit_sha256"],gds_sha256=data["gds_sha256"],
        block_drc_markers=4,manual_review=["integration boundary, density and fill rules",
            "PEX, timing, electrical verification and equivalence on final geometry",
            "separate calibrated pulse trace and environment verification",
            "predictive freeze, device provenance, itemized quote and explicit approval"]))
    out["README.md"]=f"""# Silicon Verdict · DSP engineering review · HOLD

Neither official archive is approved for submission. The original macro passed ten Tiny Tapeout prechecks and a hierarchical device comparison. The full standalone rule deck reports four density markers. Integration, density, re-extraction, operating limits, final forecasts, access and funding are unresolved. No device has been tested.

Verify the outer ZIP against a trusted release digest before running anything. Use Python 3.12+, GNU Make and Icarus Verilog. From this unpacked directory run

```sh
python3 verify.py --recover reports
make -C source/test
cd operator
python3 -m bench.feedback exercise example
python3 -m unittest bench.feedback.test_capture
```

The first command authenticates the two original public workflow archives and restores all 96 selected reports per run. The RTL check covers 260 trials, 12,480 bytes and 37 protocol controls. The host rehearsal uses invented waveforms. It never opens a physical port. Read [the adapter procedure](operator/bench/feedback/README.md). No nominal timing model is an approved instrument setting.

The source workflow is manual. For the exact [original run]({data["run"]}), the immutable source, PDK and GDS identities are in [review.json](review.json). Read the [full project](https://github.com/nazeeh111/Silicon-Verdict/tree/main/asic/recurrence) for external links, scripts and archived query evidence. Never swap in a diagnostic fill stream.
""".encode()
    out["SHA256SUMS"]="".join(f"{digest(v)}  {k}\n" for k,v in sorted(out.items())).encode()
    verify_package(out)
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--raw",action="store_true")
    p.add_argument("--compact",type=Path)
    a=p.parse_args()
    if a.compact:
        compact(a.compact,a.fetch)
        parts=core_parts(a.compact)
        compare_kit(parts)
    elif a.raw or a.fetch:
        parts=core_parts()
        for key,materials in restore(parts).items():
            require(evidence.inputs(key,a.fetch)[2]==materials,"published branch mismatch")
        compare_kit(parts)
    else:
        compare_kit(core_parts())
    if a.out:
        items=payload()
        blob=archive(items)
        require(from_zip(blob)==items,"round-trip")
        a.out.mkdir(exist_ok=True,parents=True)
        target=a.out/NAME
        if not target.exists():
            with target.open("xb") as f:
                f.write(blob)
        require(target.read_bytes()==blob,"different output")
        print(target,digest(blob))
    print("Both 96-file runs recovered. Four unwaived density markers. HOLD.")
