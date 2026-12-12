"""Verify and score the four settled switching records."""
import argparse
from base64 import b64encode,b64decode
from collections import defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import zlib

from characterization.library import verify
from .hdl import simulate
from .model import (BASE, LANES, LIB, PACKAGES, UNITS, WORK, WORKLOAD, categories,
                    digest, physical, require, vectors)
from .state import binary, model

INPUTS=("model.py","state.py","hdl.py","plan.md")
RULES=("reported","grounded")
PAIR={"add_draw":(2,7,3,6),"add_search":(2,7,4,5),
      "fir_draw":(8,13,9,12),"fir_search":(8,13,10,11)}
PUBLISHED=BASE/"data"


def encode(o):
    return (json.dumps(o,separators=(",",":"),sort_keys=True,allow_nan=False)+"\n").encode()


def create(label):
    case=model(label)
    print("Logic model",label,len(case["names"]),"nets",flush=True)
    witness=simulate(case)
    witness["compiler"]=subprocess.check_output(["iverilog","-V"],text=True,
                         stderr=subprocess.STDOUT).splitlines()[0]
    count=len(case["cases"])
    raw=binary(case["rises"],count)
    return dict(schema="sv-settled-charging-v1",evidence="zero_delay_switching_model",
                device_measurements=0,design=case["design"],layout=label,
                scripts={n:digest((BASE/n).read_bytes()) for n in INPUTS},
                workload_sha256=digest(WORKLOAD.read_bytes()),liberty_sha256=digest(LIB.read_bytes()),
                units_per_pf=UNITS,net_loads=case["records"],verified=witness,
                rises_sha256=digest(raw),rises_zlib_base64=b64encode(zlib.compress(raw,6)).decode())


def decode(info,label):
    v,_,archive=physical(label)
    require(info["schema"]=="sv-settled-charging-v1" and info["layout"]==label
            and info["design"]==archive and info["evidence"]=="zero_delay_switching_model"
            and info["device_measurements"]==0 and info["units_per_pf"]==UNITS,
            "different layout or type")
    require(info["scripts"]=={n:digest((BASE/n).read_bytes()) for n in INPUTS}
            and info["workload_sha256"]==digest(WORKLOAD.read_bytes()), "different model")
    records=info["net_loads"]
    nets=[x[0] for x in records]
    require(sorted(set(nets))==nets and 3000<=len(nets)<=4500,"net inventory")
    n=2*len(LANES)*len(vectors())
    width=(n+7)//8
    size=4*width*len(nets)
    z=zlib.decompressobj()
    data=z.decompress(b64decode(info["rises_zlib_base64"],validate=True),size+1)
    require(z.eof and not z.unused_data and not z.unconsumed_tail and len(data)==size
            and digest(data)==info["rises_sha256"], "damaged mask archive")
    verified=info["verified"]
    require(verified["windows"]==n and verified["comparisons"]==n*5*len(nets)
            and verified["waveform_fault_rejected"] is True and verified["bus_reads"]==54*n,
            "incomplete simulator checks")
    _,_,tags,cones=categories(v,label)
    require(set(tags)<=set(nets),"missing clock or data load")
    return records,data,width,tags,cones


def add_bits(vector,mask,value):
    while mask:
        unit=mask&-mask
        vector[unit.bit_length()-1]+=value
        mask^=unit


def accumulated(info,label):
    records,raw,width,tags,cones=decode(info,label)
    n=info["verified"]["windows"]
    full=(1<<n)-1
    clock=0
    gross=defaultdict(int)
    bare=defaultdict(int)
    logic=defaultdict(int)
    span=n//len(LANES)
    allowed={i:((1<<span)-1)<<(span*j) for j,i in enumerate(LANES)}
    # Combine identical switching patterns before summing. Constant clock
    # activity and a net that rises on both pulses are charged twice.
    for w,(name,total,ground,pin) in enumerate(records):
        require(all(type(x) is int and x>=0 for x in (total,ground,pin))
                and ground*100000<=max(total,1)*100001, "negative or inconsistent load")
        include=0
        tag=tags.get(name)
        for lane in LANES:
            if name in cones[lane]:
                include|=allowed[lane]
        for step in range(4):
            start=width*(step*len(records)+w)
            mask=int.from_bytes(raw[start:start+width],"little")
            require(mask<=full,"unexpected padding")
            if tag=="clock":
                require(mask==(full if step%2==0 else 0),"lost clock pulse")
                if mask:
                    clock+=total+pin
            if mask:
                gross[mask]+=total+pin
                bare[mask]+=ground+pin
                if include:
                    logic[mask&include]+=total+pin
    def expand(patterns):
        values=[patterns.get(full,0)]*n
        for mask,amount in patterns.items():
            if mask!=full:
                add_bits(values,mask,amount)
        return values
    return clock,expand(gross),expand(bare),expand(logic)


def fj(value,n=1):
    # 1 pF * (1.2 V)^2 = 1.44 pJ = 1440 fJ, supply-side ideal charging.
    return round((1440*value)/(n*UNITS),9)


def score(info):
    label=info["layout"]
    clock,active,ground,inside=accumulated(info,label)
    count=len(vectors())
    rows=[]
    lane_stats={}
    means={}
    for j,n in enumerate(LANES):
        start=2*j*count
        all_idx=range(start,start+count*2,2)
        def total(arr,quiet=False):
            return sum(arr[i+int(quiet)] for i in all_idx)
        def diff(arr):
            return total(arr)-total(arr,True)
        signals=[active[i]-active[i+1] for i in all_idx]
        require(all(active[i]>=clock and active[i+1]>=clock for i in all_idx),"clock total")
        lane_stats[str(n)]=dict(active_fj=fj(total(active),count),quiet_fj=fj(total(active,True),count),
             contrast_fj=fj(diff(active),count),capture_cone_contrast_fj=fj(diff(inside),count),
             outside_contrast_fj=fj(diff(active)-diff(inside),count),
             ground_contrast_fj=fj(diff(ground),count),
             negative_contrasts=sum(x<0 for x in signals),zero_contrasts=signals.count(0))
        means[n]=(diff(active),diff(ground))
        for k,i in enumerate(all_idx):
            rows.append((label,n,k,fj(active[i]),fj(active[i+1]),fj(active[i]-active[i+1]),
                         fj(inside[i]-inside[i+1]),fj(ground[i]-ground[i+1])))
    comparisons={}
    for name,(a,b,c,d) in PAIR.items():
        tests={}
        for i,criterion in enumerate(RULES):
            gaps=[means[c][i]-means[a][i],means[d][i]-means[b][i]]
            same=gaps[0]*gaps[1]>0
            tests[criterion]=dict(alternative_minus_direct_fj=[fj(x,count) for x in gaps],
                lower=("direct" if gaps[0]>0 else "alternative") if same else "unresolved",
                exclusive_per_window_limit_fj=fj(min(map(abs,gaps)),4*count) if same else None)
        comparisons[name]=tests
    summary=dict(evidence="zero_delay_switching_model",physical=False,design=info["design"],
          net_count=len(info["net_loads"]),verified=info["verified"],clock_network_fj=fj(clock),
          lanes=lane_stats,comparisons=comparisons,rises_sha256=info["rises_sha256"],
          records_sha256=digest(encode(info)))
    return summary,rows


def report(folder):
    summary={}
    stream=io.StringIO(newline="")
    w=csv.writer(stream,lineterminator="\n")
    w.writerow(["layout","lane","vector","active_fj","quiet_fj","contrast_fj",
                "capture_cone_contrast_fj","grounded_contrast_fj"])
    for label in PACKAGES:
        data=json.loads((folder/(label+".json")).read_bytes())
        require(data["layout"]==label,"layout order")
        s,rows=score(data)
        w.writerows(rows)
        summary[label]=s
        print(label,s["net_count"],"nets, clock fJ",s["clock_network_fj"],"lower means",
              [r["reported"]["lower"] for r in s["comparisons"].values()],flush=True)
    return {"contrasts.csv":stream.getvalue().encode(),
            "summary.json":(json.dumps(summary,sort_keys=True,indent=2)+"\n").encode()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--simulate",action="store_true",help="requires Icarus and the pinned cell models")
    p.add_argument("--snapshot",action="store_true",help="derive first publication from archived raw records")
    a=p.parse_args()
    require(not (a.simulate and a.snapshot),"one action")
    folder=PUBLISHED
    if a.simulate:
        verify()
        folder=WORK/"records"
        folder.mkdir(parents=True,exist_ok=False)
        for label in PACKAGES:
            result=create(label)
            file=folder/(label+".json")
            file.write_bytes(encode(result))
            if (PUBLISHED/file.name).exists():
                original=json.loads((PUBLISHED/file.name).read_bytes())
                # A different compressor may encode an identical bit matrix.
                for r in (result,original):
                    decode(r,label)
                    del r["rises_zlib_base64"]
                require(encode(result)==encode(original),"different logic or capacitance record")
                # Reuse the original encoding for the summary's content hash.
                file.write_bytes((PUBLISHED/file.name).read_bytes())
    for name,data in report(folder).items():
        if a.snapshot or a.simulate:
            with (folder/name).open("xb") as f:
                f.write(data)
        if not a.simulate or (PUBLISHED/name).is_file():
            require((PUBLISHED/name).read_bytes()==data,"stale charging table "+name)


if __name__=="__main__":
    main()
