"""Two-tile diagnostic copy. No modifications of the shuttle archives."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import struct
import subprocess

from asic.accumulator.study import pack,unpack
from asic.recurrence.stage import BASE
from .density import place,compute,strips,stream
from .records import TOP,formatted,from_zip,require,digest

ROOT=Path(__file__).resolve().parent/"dsp"
KEY="accumulator_two"
TAG="sv5-dsp-density-v1"


def original():
    data=(ROOT/"tt_submission.zip").read_bytes()
    require(digest(data)=="a2a7e0bdee6ef72a9f9e6c4d47c015b51e2dc7377a02c3d56d878ebbde1fea89",
            "unexpected kit")
    return from_zip(data)["tt_submission/"+TOP+".gds"]


def polygons(gds,receipt):
    """Recover only the appended boxes, then verify the complete stream."""
    stamp=receipt["insert"]
    a=stamp["position"]
    body=gds[a:a+stamp["length"]]
    require(digest(body)==stamp["sha256"] and gds[:a]+gds[a+len(body):]==original(),
            "edited conductor stream")
    lookup={v:k for k,v in place.LEVELS.items()}
    output={k:[] for k in place.LEVELS}
    for row in struct.iter_unpack(">10H10i2H",body):
        layer=lookup[row[4]]
        output[layer].append(tuple(row[i] for i in (10,11,14,15)))
    require(place.insert(original(),output)==(gds,stamp),"unrecognized filler")
    return output


def run(pdk,fetch):
    work=compute.ROOT/"build/dsp-density"
    work.mkdir(parents=True,exist_ok=False)
    out=work/"reports"
    out.mkdir()
    raw=original()
    facts,rect=compute.project(KEY,raw,work)
    bounds={}
    for mode in ("manual","strict"):
        bounds[mode]=compute.apply(compute.compile_grid(work,mode=="strict"),
                                   facts["width_nm"],facts["height_nm"],rect)
        print(mode,bounds[mode],flush=True)
    prior=dict(facts,design=KEY,gds=digest(raw),**bounds["manual"])
    exe=work/"place"
    place.compile_placer(exe)
    trial=place.attempt(KEY,pdk,fetch,exe,prior,True)
    groups=polygons((work/KEY/"layout.gds").read_bytes(),trial)
    report=dict(schema=TAG,original=facts,bounds=bounds,copy=trial,
                physical=False,authorized=False,signoff="HOLD",
                policy=digest((ROOT/"density.md").read_bytes()))
    print(trial["layers"],trial["rules"]["violations"],trial["lvs"],flush=True)
    (out/"density.json").write_bytes(formatted(report))
    (out/"rectangles.json").write_bytes(formatted(pack(groups)))
    (out/"comparisons.json").write_bytes((work/KEY/"comparisons.json").read_bytes())
    verify(out)


def verify(folder=ROOT):
    if folder==ROOT:
        meta=(ROOT/"fill-manifest.json").read_bytes()
        manifest=json.loads(meta)
        require(digest(meta)=="b4a29bbc8455c9f19a5ded7ab7887da9317de3d4d2ed341999246fe7ffad004d"
            and manifest["conclusion"]=="success" and manifest["path"]==".github/workflows/fill-demo.yml"
            and manifest["files"]=={"audit/"+k:digest((folder/k).read_bytes()) for k in
            ("rectangles.json","comparisons.json","density.json")},"unverified DSP geometry")
    receipt=json.loads((folder/"density.json").read_bytes())
    require(receipt["schema"]==TAG and receipt["policy"]==digest((ROOT/"density.md").read_bytes())
            and receipt["physical"] is receipt["authorized"] is False and receipt["signoff"]=="HOLD",
            "incorrect diagnostic status")
    info=receipt["copy"]
    boxes=unpack(json.loads((folder/"rectangles.json").read_bytes()))
    raw=original()
    gds,stamp=place.insert(raw,boxes)
    require(digest(raw)==info["original"] and digest(gds)==info["diagnostic"] and
            stamp==info["insert"] and info["approved"] is info["physical"] is info["operational"] is
            info["postfill_pex"] is False and info["diagnostic_only"] is True,
            "diagnostic identity")
    require(formatted(polygons(gds,info))==formatted(boxes),"geometry mismatch")
    area=receipt["original"]
    require((area["width_nm"],area["height_nm"])==(202080,313740),"outline")
    total=202080*313740
    for layer,rows in boxes.items():
        tally=info["layers"][layer]
        require(tally["count"]==len(rows) and tally["rectangles_sha256"]==digest(formatted(rows))
                and sum(map(place.square_area,rows))+area["metals_nm2"][layer]==tally["total_nm2"],
                "area computation")
        print(layer,tally["policy"],round(100*tally["total_nm2"]/total,5),"%")
    rules=info["rules"]
    require(rules["diagnostic_only"] is True and rules["gds"]==info["diagnostic"]
            and rules["markers"]==sum(sum(r.values()) for r in rules["violations"].values())
            and rules["runner_exit"]==int(rules["markers"]>0) and rules["decision"]=="HOLD",
            "density result")
    comparisons=(folder/"comparisons.json").read_bytes()
    require(info["lvs"]["new_pairs"]==digest(comparisons) and
            {k:r["match"] for k,r in json.loads(comparisons).items()}==info["lvs"]["outcomes"]
            and all(v is (k=="reference") for k,v in info["lvs"]["outcomes"].items()),
            "device controls")
    print("Diagnostic markers",rules["markers"],rules["violations"],"Never substitute in a kit.")
    return gds


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk",type=Path)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--diagnostic",type=Path)
    args=p.parse_args()
    if args.pdk:
        run(args.pdk.resolve(),args.fetch)
    else:
        blob=verify()
        if args.diagnostic:
            with args.diagnostic.open("xb") as out:
                out.write(blob)
