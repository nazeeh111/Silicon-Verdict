"""Historical frequency reanalysis. Fit and evaluation use disjoint response rows."""
import argparse
from collections import Counter
import csv
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import mean

from frame import check_header
from source import DATA, HERE, fetch, require

DONORS = tuple(range(1,6))
HELD = tuple(range(6,11))
ANCHORS = ((80,0,0),(80,-100,0),(80,0,100),(72,0,0),(88,0,0))
RULES = ("central","nearest","additive","learned")
PUBLISHED = HERE/"data"
OUT = DATA/"report"
COLS = ("dut","vdd","vbbn","vbbp","frequency","state")


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def canonical(obj):
    return (json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()


def csv_bytes(rows):
    import io
    out=io.StringIO(newline="")
    w=csv.writer(out,lineterminator="\n")
    w.writerows(rows)
    return out.getvalue().encode()


@lru_cache(maxsize=1)
def targets():
    selected={}
    for v in range(72,89):
        def rank(t):
            return sha256(("sv-darus-1|%d|%d|%d"%t).encode("ascii")).digest()
        grid=((v,b,c) for b in range(-199,1) for c in range(200)
              if (b or c) and (v,b,c) not in ANCHORS)
        for t in sorted(grid,key=rank)[:20]:
            selected[t]="biased"
        if (v,0,0) not in ANCHORS:
            selected[v,0,0]="zero"
    require(Counter(selected.values())=={"biased":340,"zero":14},"frame")
    return selected


@lru_cache(maxsize=8192)
def index(s):
    d=Decimal(s)*100
    j=round(d)
    require(abs(d-j)<=Decimal("0.000001"),"setting off grid")
    return j


def sample(path,keys):
    """Only settings are read for unrequested rows. Duplicate settings fail closed."""
    seen=bytearray(17*200*200)
    result={}
    count=0
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.reader(f)
        head=next(reader)
        check_header(head)
        require(head[7]=="status","wrong flag column")
        for row in reader:
            require(len(row)==8,"source row length")
            t=v,b,c=index(row[1]),index(row[2]),index(row[3])
            require(72<=v<=88 and -199<=b<=0 and 0<=c<=199,"outside catalog grid")
            pos=((v-72)*200-b)*200+c
            require(not seen[pos],"duplicate condition")
            seen[pos]=1
            count+=1
            if t not in keys:
                continue
            if row[7].strip()!="[]":
                result[t]=("","flagged")
                continue
            try:
                number=Decimal(row[4])
                valid=number.is_finite() and number>0 and math.isfinite(float(number)) and float(number)>0
            except (InvalidOperation,OverflowError):
                valid=False
            result[t]=(str(number),"ok") if valid else ("","invalid")
    return count, [(t,*result.get(t,("","absent"))) for t in sorted(keys)]


def extract(stage):
    require(stage in ("fit","test"),"bad phase")
    manifest={}
    rows=[COLS]
    for i in DONORS+HELD if stage=="fit" else HELD:
        keys = set(ANCHORS) if stage=="fit" else set()
        if i in DONORS or stage=="test":
            keys.update(targets())
        path,record=fetch(i)
        size,values=sample(path,keys)
        name=path.name
        manifest[name]=dict(record,grid_rows=size,missing_settings=680000-size,
                            selection=dict(Counter(v[-1] for v in values)))
        print(name,manifest[name],flush=True)
        rows.extend((i,*v,key,status) for v,key,status in values)
    return csv_bytes(rows),manifest


def load(path,stage):
    with path.open(newline="") as f:
        r=csv.reader(f)
        require(tuple(next(r))==COLS,"sample header")
        values={}
        for i,v,b,c,x,label in r:
            k=int(i),(int(v),int(b),int(c))
            require(k not in values and label in ("ok","invalid","flagged","absent"),"duplicate or state")
            if label=="ok":
                require(0<float(x)<math.inf,"frequency range")
                values[k]=Decimal(x)
            else:
                require(x=="","noneligible numeric result")
                values[k]=None
    want=({(i,t) for i in DONORS+HELD for t in ANCHORS} |
          {(i,t) for i in DONORS for t in targets()} if stage=="fit" else
          {(i,t) for i in HELD for t in targets()})
    require(set(values)==want,"missing or leaked response row")
    return values


def solve(xs,ys):
    # Five standardized predictors, unit penalty. Centering removes the intercept.
    m=[[math.fsum(r[i]*r[j] for r in xs)+(i==j) for j in range(5)]
       +[math.fsum(r[i]*y for r,y in zip(xs,ys))] for i in range(5)]
    for i,r in enumerate(m):
        require(r[i]>0,"ridge pivot")
        r[:]=[q/r[i] for q in r]
        for j,s in enumerate(m):
            if i!=j:
                s[:]=[a-s[i]*b for a,b in zip(s,r)]
    return [s[-1] for s in m]


def predict(values):
    anchors={}
    for i in DONORS+HELD:
        f=[values[i,a] for a in ANCHORS]
        if None not in f:
            logs=[math.log(float(z)) for z in f]
            anchors[i]=(logs[0],*[z-logs[0] for z in logs[1:]])
    rows=[("vdd","vbbn","vbbp","dut","donors",*RULES)]
    for t in targets():
        donors=[i for i in DONORS if i in anchors and values[i,t] is not None]
        codes="".join(str(i) for i in donors)
        if len(donors)>=4:
            cs=list(zip(*(anchors[i] for i in donors)))
            center=list(map(mean,cs))
            sd=[math.sqrt(mean((a-m)**2 for a in col)) for m,col in zip(center,cs)]
            def z(i):
                return [(v-m)/s if s else 0 for v,m,s in zip(anchors[i],center,sd)]
            y=[math.log(float(values[i,t]))-anchors[i][0] for i in donors]
            intercept=mean(y)
            weights=solve([z(i) for i in donors],[q-intercept for q in y])
        v,b,c=t
        # Integer comparison avoids ties breaking through floating-point roundoff.
        def distance(i):
            x,y,h=ANCHORS[i]
            return (x-v)**2*199**2+((y-b)**2+(h-c)**2)*16**2
        closest=min(range(5),key=distance)
        for i in HELD:
            if i not in anchors or len(donors)<4:
                rows.append((*t,i,codes,"","","",""))
                continue
            base,u,w,low,high=anchors[i]
            near=base+(anchors[i][closest] if closest else 0)
            additive=base+(-b/100)*u+(c/100)*w+abs(v-80)/8*(low if v<80 else high)
            corrected=base+intercept+math.fsum(a*q for a,q in zip(z(i),weights))
            rows.append((*t,i,codes,*(f"{r:.12f}" for r in (base,near,additive,corrected))))
    return csv_bytes(rows)


def lock(here):
    return dict(schema="external-darus-ranking-v1",source="doi:10.18419/DARUS-5866",
                setting_counts=dict(Counter(targets().values())),held=list(HELD),
                evidence="historical_external_prediction",silicon_verdict_device=False,
                code_sha256={k:fingerprint(HERE/k) for k in
                             ("experiment.py","source.py","inputs.json","frame.py","plan.md")},
                input_sha256={k:fingerprint(here/k) for k in ("fit.csv","files.json","forecasts.csv")})


def validate():
    frozen=lock(PUBLISHED)
    require(canonical(frozen)==(PUBLISHED/"lock.json").read_bytes(),"public lock or inputs changed")
    require(predict(load(PUBLISHED/"fit.csv","fit"))==(PUBLISHED/"forecasts.csv").read_bytes(),
            "cannot reconstruct fitted predictions")
    return frozen


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("fit","test","verify"))
    a=p.parse_args()
    if a.stage in ("verify","test"):
        # The locked table is authenticated before reading any evaluation response.
        validate()
        print("Verified historical predictions",fingerprint(PUBLISHED/"lock.json"),flush=True)
        if a.stage=="verify":
            return
    OUT.mkdir(parents=True,exist_ok=False)
    rows,inventory=extract(a.stage)
    if a.stage=="fit":
        (OUT/"fit.csv").write_bytes(rows)
        (OUT/"files.json").write_bytes(canonical(inventory))
        (OUT/"forecasts.csv").write_bytes(predict(load(OUT/"fit.csv","fit")))
        (OUT/"lock.json").write_bytes(canonical(lock(OUT)))
    else:
        old=json.loads((PUBLISHED/"files.json").read_bytes())
        for k,d in inventory.items():
            for field in ("sha256","grid_rows","size","md5"):
                require(d[field]==old[k][field],"different held file")
        (OUT/"test.csv").write_bytes(rows)
        load(OUT/"test.csv","test")
        (OUT/"test-files.json").write_bytes(canonical(inventory))
    for f in sorted(OUT.iterdir()):
        if (PUBLISHED/f.name).exists():
            require(f.read_bytes()==(PUBLISHED/f.name).read_bytes(),"changed publication "+f.name)
        print(f.name,fingerprint(f))


if __name__=="__main__":
    main()
