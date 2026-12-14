"""Verify an unpacked SV5 review kit and optionally recover all 192 files."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path,PurePosixPath
import re
import zipfile

PINS={"two":("tt_submission.zip","a2a7e0bdee6ef72a9f9e6c4d47c015b51e2dc7377a02c3d56d878ebbde1fea89","58b812e897fb33f6719c9fb55ef65cb864923fb71c371459664fad8df8741559"),
      "two-repeat":("repeat.zip","b473e89d342fbee441b6437fec86a809709c7090db34410143cb737ab893390b",
                    "246729300f8ce403a00f01ddf7a6063bcee5f6bcc5246d6ba48e28b13b18aa32")}


def require(ok,why):
    if not ok:
        raise ValueError(why)


def h(raw):
    return sha256(raw).hexdigest()


def unzip(raw):
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        require(len(archive.namelist())==len(set(archive.namelist())) and
                sum(f.file_size for f in archive.infolist())<128*1024**2,"input size or duplicates")
        return {n:archive.read(n) for n in archive.namelist()}


def restore(parts):
    vault=unzip(parts["signoff/records.zip"])
    require(all(h(b)==k for k,b in vault.items()),"changed report")
    used=set()
    recovered={}
    for key,(kit,expected,source) in PINS.items():
        meta=parts["signoff/"+key+"-manifest.json"]
        raw=parts["original/"+kit]
        require(h(raw)==expected and h(meta)==source,"unrecognized official release")
        bundle=unzip(raw)
        manifest=json.loads(meta)
        require(manifest["conclusion"]=="success" and len(manifest["files"])==96,"incomplete validation")
        result={}
        for name,value in manifest["files"].items():
            path=PurePosixPath(name)
            require(not path.is_absolute() and ".." not in path.parts and str(path)==name and
                    "\\" not in name,"nonlocal path")
            if name.startswith("submission/"):
                data=bundle["tt_"+name]
            else:
                data=vault[value]
                used.add(value)
            require(h(data)==value,"recovered file "+name)
            result[name]=data
        for f in ("src/project.v","src/config.json","info.yaml","docs/info.md","LICENSE"):
            require(bundle[f]==parts["source/"+f],"source differs "+f)
        recovered[key]=result
    require(used==set(vault),"unexpected report")
    return recovered


def audit(parts):
    review=json.loads(parts["review.json"])
    require(review["decision"]=="HOLD" and review["physical_observations"]==0
            and review["approved_for_submission"] is False and review["tiles"]=="1x2","approval drift")
    recovered=restore(parts)
    gds=h(recovered["two"]["submission/tt_um_silicon_verdict.gds"])
    rules=json.loads(parts["checks/drc.json"])
    require(gds==review["gds_sha256"]==rules["gds"] and rules["decision"]=="HOLD"
            and review["block_drc_markers"]==rules["markers"]==4 and
            set(rules["violations"])=={"M2.j","M3.j","M4.j","TM1.c"},"standalone markers")
    require(sum(data==recovered["two-repeat"][key] for key,data in recovered["two"].items())==80,
            "changed repeat count")
    return recovered


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recover",type=Path)
    opts=p.parse_args()
    home=Path(__file__).resolve().parent
    files={}
    for line in (home/"SHA256SUMS").read_text().splitlines():
        value,key=line.split("  ",1)
        path=PurePosixPath(key)
        require(re.fullmatch(r"[a-zA-Z0-9_./-]+",key) and key not in files and
                not path.is_absolute() and ".." not in path.parts and str(path)==key and
                (home/key).resolve().is_relative_to(home),"invalid inventory")
        data=(home/key).read_bytes()
        require(h(data)==value,"member changed "+key)
        files[key]=data
    records=audit(files)
    if opts.recover:
        opts.recover.mkdir(parents=True,exist_ok=False)
        for key,result in records.items():
            for name,data in result.items():
                path=opts.recover/key/name
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open("xb") as f:
                    f.write(data)
                require(path.read_bytes()==data,"disk recovery")
    print("Verified both 96-file runs. Four density markers. HOLD.")


if __name__=="__main__":
    main()
