"""A second implementation. Decimal log frequencies, donor-space regression.

No imports from the fitting or scoring modules. Check all forecast orderings
and every reported period loss against the original decimal frequency strings.
"""
import argparse
import csv
from decimal import Decimal as D, localcontext
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent/"data"
METHODS=("central","nearest","additive","learned")
POINTS=[(80,0,0),(80,-100,0),(80,0,100),(72,0,0),(88,0,0)]
TRAIN=(1,2,4,5)
TEST=(6,7,8,9,10)


def check(ok,message):
    if not ok:
        raise ValueError(message)


def inputs(file):
    with (BASE/file).open(newline="") as f:
        yield from csv.DictReader(f)


def location(row):
    return tuple(int(row[k]) for k in ("vdd","vbbn","vbbp"))


def matrix(file):
    rows={}
    skipped=0
    for row in inputs(file):
        i=int(row["dut"])
        k=(i,location(row))
        if row["state"]!="ok":
            check(i==3 and row["state"]=="flagged" and row["frequency"]=="","unexpected exclusion")
            skipped+=1
            continue
        check(k not in rows and D(row["frequency"])>0,"missing or repeated frequency")
        rows[k]=D(row["frequency"])
    check(skipped==(359 if file=="fit.csv" else 0),"exclusion count")
    return rows


def sample():
    # Independent heap selection in a different enumeration order.
    from heapq import nsmallest
    result={}
    for supply in range(88,71,-1):
        def key(p):
            return sha256(("sv-darus-1|"+"|".join(map(str,p))).encode()).hexdigest()
        candidates=((supply,-n,p) for p,n in product(range(200),repeat=2)
                    if (n or p) and (supply,-n,p) not in POINTS)
        for pos in nsmallest(20,candidates,key=key):
            result[pos]="biased"
        if supply not in (72,80,88):
            result[supply,0,0]="zero"
    return result


def avg(x):
    return sum(x,D(0))/len(x)


def inverse(rows):
    n=len(rows)
    a=[list(r)+[D(i==j) for j in range(n)] for i,r in enumerate(rows)]
    for j in range(n):
        k=max(range(j,n),key=lambda i:abs(a[i][j]))
        a[k],a[j]=a[j],a[k]
        p=a[j][j]
        a[j]=[v/p for v in a[j]]
        for i in range(n):
            if i!=j:
                f=a[i][j]
                a[i]=[x-f*y for x,y in zip(a[i],a[j])]
    return [r[n:] for r in a]


def dot(x,y):
    return sum(a*b for a,b in zip(x,y,strict=True))


def reproduce(fit,sites):
    logs={i:[fit[i,t].ln() for t in POINTS] for i in TRAIN+TEST}
    vectors={i:[a[0],*(x-a[0] for x in a[1:])] for i,a in logs.items()}
    columns=list(zip(*(vectors[i] for i in TRAIN)))
    centers=[avg(col) for col in columns]
    # Use covariance weights directly, avoiding square roots.
    variances=[avg([(x-m)**2 for x in col]) for col,m in zip(columns,centers)]
    def kernel(i,j):
        return sum((a-m)*(b-m)/v for a,b,m,v in
                   zip(vectors[i],vectors[j],centers,variances) if v)
    # X'X is never formed. Predict via K(test,train) (K(train,train)+I)^-1.
    gram=[[kernel(i,j)+int(i==j) for i in TRAIN] for j in TRAIN]
    inv=inverse(gram)
    design={i:[dot([kernel(i,j) for j in TRAIN],col) for col in zip(*inv)] for i in TEST}
    answers={}
    for t in sites:
        residuals=[(fit[j,t]/fit[j,POINTS[0]]).ln() for j in TRAIN]
        mu=avg(residuals)
        def metric(pt):
            return sum(((D(pt[j])-t[j])/s)**2 for j,s in enumerate((16,199,199)))
        closest=min(POINTS,key=metric)
        v,b,c=t
        for i in TEST:
            a=logs[i][0]
            dx=(D(80)-v)/8
            w0,w1,w2,w3,w4=(1+D(b)/100-D(c)/100-abs(dx),-D(b)/100,D(c)/100,
                            max(0,dx),max(0,-dx))
            answers[i,t]=(a,logs[i][POINTS.index(closest)],dot(logs[i],(w0,w1,w2,w3,w4)),
                          a+mu+dot(design[i],[r-mu for r in residuals]))
    return answers


def audit():
    data=matrix("fit.csv")
    test=matrix("test.csv")
    grid=sample()
    check(set(data)==set(product(TRAIN,grid))|set(product(TRAIN+TEST,POINTS)),"fit split")
    check(set(test)==set(product(TEST,grid)) and not set(test)&set(data),"response leakage")
    high=reproduce(data,grid)
    table={}
    worst=D(0)
    diff=0
    for row in inputs("forecasts.csv"):
        k=int(row["dut"]),location(row)
        check(row["donors"]=="1245" and k not in table,"training IDs")
        table[k]=tuple(D(row[m]) for m in METHODS)
        for u,v in zip(table[k],high[k]):
            worst=max(worst,abs(u-v))
            diff+=int(u!=v.quantize(D("0.000000000001")))
    check(set(table)==set(high) and worst<D("0.000000000002"),"numerical prediction drift")
    outcomes=json.loads((BASE/"report.json").read_bytes())["panels"]
    scores={(group,r):[] for group in ("zero","biased") for r in METHODS}
    keys=set()
    for row in inputs("decisions.csv"):
        i,j=int(row["dut_i"]),int(row["dut_j"])
        t=location(row)
        key=t,i,j
        check(key not in keys and grid[t]==row["sample"],"cell identity")
        keys.add(key)
        truth=1 if test[i,t]>test[j,t] else -1 if test[i,t]<test[j,t] else 0
        check(int(row["actual_sign"])==truth,"wrong observed sign")
        for idx,method in enumerate(METHODS):
            delta=high[i,t][idx]-high[j,t][idx]
            sign=1 if delta>0 else -1 if delta<0 else 0
            chosen=i if sign>=0 else j
            check(int(row[method+"_picked"])==chosen and int(row[method+"_sign"])==sign,
                  "high precision decision differs")
            period=1/test[chosen,t]
            best=min(1/test[i,t],1/test[j,t])
            cost=(period-best)/best
            check(abs(cost-D(row[method+"_regret_fraction"]))<=D("0.000000000000000501"),
                  "period cost differs")
            scores[grid[t],method].append((int(sign*truth<0),cost))
    check(keys=={(t,i,j) for t in grid for i,j in combinations(TEST,2)},"coverage")
    for (s,m),pairs in scores.items():
        published=outcomes[s]["rules"][m]
        check(sum(n for n,x in pairs)==published["reversals"]
              and len(pairs)==published["eligible"]
              and round(100*avg([x for n,x in pairs]),9)==D(str(published["mean_regret_pct"])),
              "aggregate differs")
    return dict(decimal_digits=50,coordinates_checked=4*len(high),decisions_checked=4*len(keys),
                changes_to_last_printed_decimal=diff,max_log_score_difference=str(worst),
                changed_orderings=0,changed_aggregate_scores=0,device_measurements_here=0)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--snapshot",action="store_true")
    a=p.parse_args()
    with localcontext() as c:
        c.prec=50
        result=audit()
    path=BASE/"decimal.json"
    if a.snapshot:
        with path.open("x") as f:
            f.write(json.dumps(result,sort_keys=True,indent=2)+"\n")
    check(result==json.loads(path.read_bytes()),"different independent receipt")
    print(result)
