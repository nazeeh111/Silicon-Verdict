"""Verify the isolated SV Open 01 practice chip. No publication or device I/O."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from characterization.library import CMOS, LIB, verify
from .experiments import timing
from .kit import archive
from .prove import prove
from .records import (HERE, REPOSITORY, TOP, check, compare, digest, formatted, from_zip,
                      require, tree)

ROOT=HERE.parent
BASE=ROOT/"benchmark/rehearsal"
WORK=ROOT/"build/contest"
PUBLIC=BASE/"implementation.json"
VEHICLE="14e7d06deda424f117a262f2c273a2af791eab023b7d1010928d7bea976bf0fb"
COMMITMENT="3d8b50753396a14f008371e5872e4cea0702ed1e9ee02453b70a631df6e668fc"
PAIR=((1,-1),(5,7))


def verify_sources():
    body=(BASE/"vehicle.json").read_bytes()
    require(digest(body)==VEHICLE and digest((BASE/"roster/roster.json").read_bytes())==COMMITMENT,
            "wrong rehearsal manifest")
    v=json.loads(body)
    require(v["role"]=="practice" and v["physical"] is False and
            v["approved_for_submission"] is False and v["roster_sha256"]==COMMITMENT
            and v["beacon"]=="31".zfill(64),"rehearsal only")
    for j,coefficients in enumerate(PAIR):
        for i in range(3):
            require(v["implementations"][f"set{j}_design{i}"]["coefficients"]==list(coefficients),
                    "coefficient drift")
    return v


def materialize(dest):
    project=dest/"chip"
    subprocess.run([sys.executable,"benchmark/rehearsal/restore.py",project],
        cwd=ROOT,check=True,timeout=300)
    require(digest((project/"vehicle.json").read_bytes())==VEHICLE,"cannot regenerate vehicle")
    subprocess.run([sys.executable,"chip_score.py","self-test"],cwd=project,
                   check=True,timeout=300,stdout=subprocess.DEVNULL)
    return project


def inspect(fetch,name="physical"):
    v=verify_sources()
    pin=json.loads((BASE/(name+".json")).read_bytes())
    return inspect_vehicle(pin,v,VEHICLE,".github/workflows/round-chip.yml",fetch)


def inspect_vehicle(pin,v,vehicle_hash,workflow,fetch, *, johnson=False, tiles="1x2"):
    """Bind both the complete tool ZIP and the retained report tree before use."""
    require(v["role"]=="practice" and v["approved_for_submission"] is False
            and v["physical"] is False and len(v["chosen"])==2, "unrecognized practice chip")
    files=tree(pin["evidence"],fetch)
    package=tree(pin["kit_tree"],fetch)
    meta=files["manifest.json"]
    require(digest(meta)==pin["manifest_sha256"],"wrong report archive")
    info=json.loads(meta)
    require(info["conclusion"]=="success" and info["html_url"]==REPOSITORY+"/actions/runs/"+pin["run"]
            and info["head_sha"]==pin["revision"] and
            info["path"]==workflow,"unexpected source")
    for name,h in info["files"].items():
        require(digest(files[name])==h,"altered report "+name)
    raw=package["tt_submission.zip"]
    a,=[r for r in info["artifacts"] if r["name"]=="tt_submission"]
    require(a["size_in_bytes"]==len(raw) and a["digest"]=="sha256:"+digest(raw),
            "official archive mismatch")
    kit=from_zip(raw)
    for name in ("src/project.v","src/config.json","info.yaml","docs/info.md","LICENSE"):
        require(digest(kit[name])==v["checks"][name],"wrong generated input "+name)
    for name in info["files"]:
        if name.startswith("submission/"):
            require(kit["tt_"+name]==files[name],"output mismatch "+name)
    require(tiles in {"1x2","2x1","3x1","2x2","4x1"} and
            kit["info.yaml"].splitlines().count(f'  tiles: "{tiles}"'.encode()) == 1,
            "wrong practice outline")
    count = 16717 if johnson else 15180
    if johnson:
        require(b"EDGE PASS cycles=512 added=1537" in files["gatelevel/results.xml"],
                "missing 512-cycle counter regression")
    result=check(info,files,gate_count=count)
    result.update(schema="sv-practice-layout-1",evidence="asic_implementation",
                  vehicle_sha256=vehicle_hash,kit_sha256=digest(raw),roster_sha256=v["roster_sha256"],
                  role="practice",physical=False,submission_allowed=False,gate_checks=count,
                  synthesis="AREA 0",tasks=[row["task"] for row in v["chosen"]],tiles=tiles)
    return result,files,raw


def compare_runs(fetch):
    cases=[]
    for name in ("physical","repeat"):
        _,files,_=inspect(fetch,name)
        info=json.loads(files["manifest.json"])
        cases.append((info,{k:files[k] for k in info["files"]}))
    require(cases[0][0]["html_url"]!=cases[1][0]["html_url"],"not a new build")
    result=compare(cases)
    require(result["builds"][0]["gds_sha256"]==check_record()["gds_sha256"],
            "not the verified stream")
    return result


def regenerate(sta,fetch):
    verify()
    info,files,_=inspect(fetch)
    analyze_vehicle(sta,info,files,PAIR,WORK,"contest",materialize,PUBLIC)


def analyze_vehicle(sta,info,files,coefficients,work,label,create,public, *, johnson=False):
    """Use the same capture, controls, transition proof and PDK for either practice vehicle."""
    text=files["submission/"+TOP+".v"].decode()
    sdc=files["final/sdc/"+TOP+".sdc"]
    spef=files["submission/"+TOP+".nom.spef"]
    require(b"-period 20.0000" in sdc and b"set_clock_uncertainty 0.2500" in sdc,"changed clock")
    lib=CMOS/"lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
    info["transition"],groups=prove(work/"proof",text,lib,johnson,False,coefficients=coefficients)
    require(info["transition"]["registers"]==(400 if johnson else 392),"all registers required")
    info["timing"]={c:timing(sta,label,c,text,spef,sdc,groups) for c in LIB}
    info["sdc_sha256"]=digest(sdc)
    info["netlist_sha256"]=digest(text.encode())
    with TemporaryDirectory(dir=work,ignore_cleanup_errors=True) as tmp:
        chip=create(Path(tmp))
        full=chip/"gate_with_cells.v"
        with full.open("wb") as gate:
            for filename in ("sg13cmos5l_udp.v","sg13cmos5l_stdcell.v"):
                gate.write((CMOS/"verilog"/filename).read_bytes()+b"\n")
            gate.write(text.encode())
        result=subprocess.check_output([sys.executable,"-m","bench.rtl","--source",full],
                                       cwd=chip,timeout=360,text=True)
        require("272 firmware trials and 14688 byte reads" in result,"incomplete gate firmware replay")
        info["firmware_model_reads"]=14688
    file=work/"reports/implementation.json"
    file.parent.mkdir(exist_ok=True)
    file.write_bytes(formatted(info))
    print(file.name,digest(file.read_bytes()))
    if public.exists():
        require(public.read_bytes()==file.read_bytes(),"record drift")


def check_record():
    verify_sources()
    raw=PUBLIC.read_bytes()
    receipt=json.loads((BASE/"analysis-receipt.json").read_bytes())
    require(receipt["head_sha"]=="ea47a222ccdc786f729704315b47da3712c856c5"
            and receipt["html_url"]==REPOSITORY+"/actions/runs/49017148070"
            and receipt["conclusion"]=="success" and
            digest(raw)==receipt["files"]["audit/contest/reports/implementation.json"]
            =="9057ca5f9f9f57c409a559fd666530f345abd82c31e577c197947f29f0b703d1",
            "different hosted record")
    data=json.loads(raw)
    require(data["vehicle_sha256"]==VEHICLE and data["role"]=="practice"
            and data["physical"] is False and data["submission_allowed"] is False
            and data["tasks"]==["sub","fir57"] and data["firmware_model_reads"]==14688
            and data["gate_checks"]==15180, "incompatible record")
    proof=data["transition"]
    require(proof["registers"]==392 and proof["one_transition"]=="equivalent"
            and proof["negative_controls"]==["d","clock","reset","out"], "incomplete proof")
    require(set(data["timing"])=={"tt","ff","ss"},"incomplete views")
    for c,info in data["timing"].items():
        for k in ("reg","held"):
            require(all(f"capture_{n:02d}" in info[k]["paths_ps"] for n in range(15)),
                    "missing captured lane")
        print(c, "held-command control vetoes",info["held"]["possible_veto"])
    return data


def make_kit(dest,fetch):
    record=check_record()
    data,_,raw=inspect(fetch)
    require(all(record[k]==v for k,v in data.items()),"inconsistent stream")
    repeat=compare_runs(fetch)
    require((BASE/"reproduction.json").read_bytes()==formatted(repeat),"changed reproduction")
    body={"original/tt_submission.zip":raw,
          "checks/analysis-receipt.json":(BASE/"analysis-receipt.json").read_bytes(),
          "checks/reproduction.json":formatted(repeat),
          "checks/repeat.json":(BASE/"repeat.json").read_bytes(),"checks/implementation.json":PUBLIC.read_bytes(),
          "checks/physical.json":(BASE/"physical.json").read_bytes(),
          "checks/receipt.txt":(BASE/"receipt.txt").read_bytes()}
    for f in (BASE/"roster").glob("*.json"):
        body["checks/roster/"+f.name]=f.read_bytes()
    with TemporaryDirectory(dir=WORK,ignore_cleanup_errors=True) as tmp:
        chip=materialize(Path(tmp))
        for name in (*verify_sources()["checks"],"vehicle.json"):
            body["source/"+name]=(chip/name).read_bytes()
    body["review.json"]=formatted(dict(schema="sv-competition-rehearsal-v1",
        role="practice",gds_sha256=record["gds_sha256"],kit_sha256=record["kit_sha256"],
        submission_allowed=False,approved_for_submission=False,physical_observations=0))
    body["README.md"]=("""# SV Open 01 rehearsal · offline review

This practice macro is excluded from physical scoring, purchase and submission.
Verify the outer digest and then run the following in this extracted folder.

```sh
shasum -a 256 -c SHA256SUMS
cd source
python3 chip_score.py self-test
make -C test
python3 -m bench.rtl
```

The original folder holds the unmodified action ZIP with GDS and SPEF.
The checks folder identifies the roster, build artifact hashes and extracted
timing estimates. They include control-limited lanes. The design has never
been submitted for manufacturing or tested on a physical device.
""").encode()
    from .devices.review import attach
    attach(body)
    body["SHA256SUMS"]="".join(f"{digest(b)}  {n}\n" for n,b in sorted(body.items())).encode()
    blob=archive(body)
    require(from_zip(blob)==body,"failed package round trip")
    dest.mkdir(parents=True,exist_ok=True)
    target=dest/"silicon-verdict-open01-practice.zip"
    if target.exists():
        require(target.read_bytes()==blob,"choose a new output folder")
    else:
        with target.open("xb") as f:
            f.write(blob)
    print(digest(blob),target.name)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch",action="store_true")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--repeat",action="store_true")
    mode.add_argument("--inspect",action="store_true")
    mode.add_argument("--sta",type=Path)
    mode.add_argument("--out",type=Path)
    a=p.parse_args()
    WORK.mkdir(parents=True,exist_ok=True)
    if a.sta:
        regenerate(a.sta,a.fetch)
    elif a.out:
        make_kit(a.out,a.fetch)
    elif a.repeat:
        result=compare_runs(a.fetch)
        f=WORK/"reproduction.json"
        f.write_bytes(formatted(result))
        if (BASE/"reproduction.json").is_file():
            require((BASE/"reproduction.json").read_bytes()==f.read_bytes(),"reproduction differs")
        print(result["exact_files"],"exact files of",result["total_files"])
        print("Geometry excluding timestamps",result["gds_normalized_sha256"])
    elif a.inspect:
        print(formatted(inspect(a.fetch)[0]).decode())
    else:
        check_record()


if __name__=="__main__":
    main()
