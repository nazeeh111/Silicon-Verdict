"""Replay a public, external USB-power experiment with leave-two-block-out decisions."""
import argparse
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal as D
import hashlib
from io import BytesIO
from itertools import combinations
import json
from math import sqrt
from pathlib import Path
from statistics import mean
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
HERE=ROOT/"external"
REV="77b3bfb326b52d0519eed9092876e3aeb6ea2b88"
URL=f"https://raw.githubusercontent.com/targeted/fpga-reg-power/{REV}/docs/power_data.ods"
SHA="3f6b7f8c5a71bbbe61ca420a0f347c39ecde1f9618cdcc16bff51643c716b264"
FIELDS=("scale10","scale25","average","bias","ridge")
BLOCKS=(6,12,17,18,21,23,24)


def require(ok, why):
    if not ok:
        raise ValueError(why)


@dataclass(frozen=True)
class Board:
    index:int
    group:int
    power:tuple
    low:D
    high:D


def read(blob):
    require(hashlib.sha256(blob).hexdigest()==SHA,"source digest")
    with ZipFile(BytesIO(blob)) as z:
        content=z.read("content.xml")
    tab,=ET.fromstring(content).findall(".//{*}table")
    rows=tab.findall("{*}table-row")
    require(len(rows)==29,"source shape")
    headers=["".join(p.itertext()) for p in rows[0]]
    require([headers[k] for k in (6,8,10)]==["10 MHz","25 MHz","100 MHz"],"frequency order")
    boards=[]
    for n,r in enumerate(rows[2:26],1):
        values=[]
        for p in r:
            meta={k.split("}")[-1]:v for k,v in p.attrib.items()}
            count=int(meta.get("number-columns-repeated",1))
            require(0<count<=1024,"column count")
            val=D(meta["value"]) if "value" in meta else None
            values.extend([val]*count)
        idx,regs,idle=values[0],values[4],values[5]
        require(idx==n and regs>0 and int(regs)==regs and idle>=0, "board metadata")
        samples=[]
        for k in (6,10,14):
            voltage,current,power,per_reg=values[k:k+4]
            if n==14 and k in (6,14):
                require(voltage is current is power is per_reg is None, "missingness differs")
                continue
            require(all(x is not None and x.is_finite() for x in (voltage,current,power,per_reg)),
                    f"missing number in board {n}, column {k}")
            require(voltage>0 and current>=0,"current or voltage")
            actual=(voltage*current-idle)*1000000/regs
            require(abs(actual-per_reg)<=D("0.000001") and
                    abs(power*1000/regs-per_reg)<=D("0.000001"), f"check stored formula for board {n}, column {k}")
            samples.append(actual)
        if n==14:
            require(len(samples)==1,"incomplete-board accounting")
            continue
        def bound(sign):
            v=voltage+sign*D("0.005")
            i=current+sign*D("0.0005")
            w=idle-sign*D("0.0005")
            return (v*i-w)*1000000/regs
        boards.append(Board(n,next(g for g,b in enumerate(BLOCKS) if n<=b),tuple(samples),bound(-1),bound(1)))
    return boards


def features(board):
    a,b,_=board.power
    return float(4*b),float(4*b-10*a)


def fit(training):
    features_=[features(b) for b in training]
    offsets=[float(b.power[-1]-4*b.power[1]) for b in training]
    center=mean(offsets)
    av=[mean(col) for col in zip(*features_)]
    sd=[sqrt(mean((v-u)**2 for v in col)) for col,u in zip(zip(*features_),av)]
    def z(b):
        return tuple((v-u)/s if s else 0 for v,u,s in zip(features(b),av,sd))
    a=d=1.0
    b=p=q=0.0
    for board,offset in zip(training,offsets):
        x,y=z(board)
        a+=x*x
        b+=x*y
        d+=y*y
        p+=x*(offset-center)
        q+=y*(offset-center)
    determinant=a*d-b*b
    require(determinant>0,"invalid ridge Gram matrix")
    alpha=(p*d-q*b)/determinant
    beta=(q*a-p*b)/determinant
    def predict(board):
        u,v,_=board.power
        x,y=z(board)
        return (float(10*u),float(4*v),float((10*u+4*v)/2),float(4*v)+center,
                float(4*v)+center+alpha*x+beta*y)
    return predict


def stats(rows):
    require(bool(rows),"empty evaluation")
    numeric=lambda x:round(float(x),6)
    grouped=defaultdict(list)
    for x in rows:
        grouped[x[0]].append(x[3])
    return dict(pairs=len(rows),strict=sum(x[1] for x in rows),
                unresolved=len(rows)-sum(x[1] for x in rows),
                reversed=sum(x[2] for x in rows),mean_excess_uw=numeric(mean(x[3] for x in rows)),
                mean_excess_pj=numeric(mean(x[3] for x in rows)/100),
                worst_excess_uw=numeric(max(x[3] for x in rows)),
                mean_absolute_error_uw=numeric(mean(x[4] for x in rows)),
                block_pair_mean_excess_uw=numeric(mean(mean(v) for v in grouped.values())),
                block_pairs=len(grouped))


def calculate(boards):
    fits={}
    rows=defaultdict(list)
    for one,two in combinations(boards,2):
        fold=tuple(sorted((one.group,two.group)))
        if fold not in fits:
            training=[v for v in boards if v.group not in fold]
            require(training and all(t.group not in fold for t in training),"test leakage")
            fits[fold]=fit(training)
        forecast=fits[fold]
        a,b=one.power[-1],two.power[-1]
        signs=[]
        for method,left,right in zip(FIELDS,forecast(one),forecast(two),strict=True):
            # Only relative signs are compared. A common intercept must cancel.
            if method=="bias":
                sign=signs[1]
            else:
                sign=int(left>right)-int(left<right)
            signs.append(sign)
            chosen=(a+b)/2 if sign==0 else (a if sign<0 else b)
            excess=chosen-min(a,b)
            mae=(abs(left-float(a))+abs(right-float(b)))/2
            row=(fold,int(bool(sign) and a!=b),int((a-b)*sign<0),excess,mae)
            rows[method,"all"].append(row)
            if one.high<two.low or two.high<one.low:
                rows[method,"box"].append(row)
    results={}
    for scope in ("all","box"):
        group={}
        for rule in FIELDS:
            sample=rows[rule,scope]
            report=stats(sample)
            diffs=[(x[0],x[3]-b[3]) for x,b in zip(sample,rows["scale25",scope],strict=True)]
            omitted=[mean(y for fold,y in diffs if i not in fold) for i in range(len(BLOCKS))]
            group[rule]=dict(**report,paired_vs_scale25_uw=round(float(mean(y for _,y in diffs)),6),
                             deletion_range_uw=[round(float(k),6) for k in [min(omitted),max(omitted)]])
        results[scope]=group
    return dict(schema="sv-external-power-v1",source=URL,sha256=SHA,
                evidence="historical_other_fpga_usb_measurements",silicon_verdict_device=False,
                boards=len(boards),omitted_board=14,missing_mhz=[10,100],supplier_folds=len(fits),study=results,
                nonpositive_counts=[sum(b.power[j]<=0 for b in boards) for j in range(3)])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--file",type=Path,default=ROOT/"build"/"external"/"power_data.ods")
    p.add_argument("--fetch",action="store_true",help="download only the pinned public ODS")
    p.add_argument("--write",type=Path)
    a=p.parse_args()
    if a.fetch and not a.file.exists():
        with urlopen(URL,timeout=60) as response:
            blob=response.read(30000)
        read(blob)
        a.file.parent.mkdir(exist_ok=True,parents=True)
        with a.file.open("xb") as f:
            f.write(blob)
    results=calculate(read(a.file.read_bytes()))
    content=(json.dumps(results,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()
    if a.write:
        with a.write.open("xb") as f:
            f.write(content)
    else:
        require(content==(HERE/"power.json").read_bytes(),"changed historical result")
    for key in ("all","box"):
        for name,record in results["study"][key].items():
            print(key,name,*[record[k] for k in ("pairs","strict","reversed","mean_excess_uw",
                  "mean_absolute_error_uw","paired_vs_scale25_uw","deletion_range_uw")])


if __name__=="__main__":
    main()
