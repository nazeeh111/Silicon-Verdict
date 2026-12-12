"""Score only the externally published V1 data against the pre-scoring receipt."""
import argparse
import csv
from decimal import Decimal as D, localcontext
from itertools import combinations
import json

from experiment import (HELD, OUT, PUBLISHED, RULES, canonical, csv_bytes, fingerprint,
                        load, require, targets, validate)

TRAIN_RUN="49016478529"
TEST_RUN="49016819225"
PRIOR="a4b879c5dcfc8cacf1129e623497d944e5927251"
LOCK="dc15d0295c8882f211c8621e83d4d883f47f6a0376224555e2deb2facbe8b757"
RESPONSE="71e5da8752bfdf718556bb5d9fce879b31b44549c9dd5154580776f8037eb7aa"


def sources():
    require(fingerprint(PUBLISHED/"lock.json")==LOCK and fingerprint(PUBLISHED/"test.csv")==RESPONSE,
            "different historical data")
    for phase,run in (("fit",TRAIN_RUN),("test",TEST_RUN)):
        m=json.loads((PUBLISHED/(phase+"-receipt.json")).read_bytes())
        require(m["conclusion"]=="success" and m["path"]==".github/workflows/reproduce.yml"
                and m["html_url"]=="https://github.com/nazeeh111/Silicon-Verdict/actions/runs/"+run,
                "wrong workflow receipt")
        if phase=="test":
            require(m["head_sha"]==PRIOR,"test did not run on the published lock")
        names=("fit.csv","files.json","forecasts.csv","lock.json") if phase=="fit" else (
            "test.csv","test-files.json")
        require(m["files"]=={"audit/darus/report/"+n:fingerprint(PUBLISHED/n) for n in names},
                "archived samples differ")
    catalog=json.loads((PUBLISHED/"files.json").read_bytes())
    test=json.loads((PUBLISHED/"test-files.json").read_bytes())
    require(set(test)=={f"dut-5-{i:02d}" for i in HELD} and
            all(m["grid_rows"]==680000 for m in catalog.values()) and
            all(catalog[k]["sha256"]==v["sha256"] for k,v in test.items()),
            "mismatched source coverage")
    validate()


def locked():
    with (PUBLISHED/"forecasts.csv").open(newline="") as f:
        rows=list(csv.reader(f))
    require(rows[0]==["vdd","vbbn","vbbp","dut","donors",*RULES],"forecast header")
    data={}
    for v,b,p,i,d,*scores in rows[1:]:
        key=(int(i),(int(v),int(b),int(p)))
        require(key not in data and d=="1245" and len(scores)==4,"selection or donors")
        data[key]=[D(x) if x else None for x in scores]
    require(set(data)=={(k,t) for k in HELD for t in targets()},"forecast coverage")
    return data


def sign(value):
    return (value>0)-(value<0)


def compare(test,forecast):
    decisions=[]
    for t,kind in targets().items():
        for i,j in combinations(HELD,2):
            f,g=test[i,t],test[j,t]
            row=dict(setting=t,device_pair=(i,j),sample=kind)
            cells=forecast[i,t]+forecast[j,t]
            if f is None or g is None or any(k is None for k in cells):
                decisions.append(dict(row,eligible=False))
                continue
            row.update(eligible=True,gap=max(f,g)/min(f,g)-1,truth=sign(f-g))
            for name,left,right in zip(RULES,forecast[i,t],forecast[j,t],strict=True):
                order=sign(left-right)
                pick=i if order>=0 else j
                row[name]=dict(sign=order,pick=pick,loss=max(f,g)/(f if pick==i else g)-1,
                               reversal=int(order*row["truth"]<0))
            decisions.append(row)
    return decisions


def avg(values):
    v=list(values)
    return sum(v,D(0))/len(v) if v else None


def percent(x):
    return None if x is None else float(round(x*100,9))


def stats(records,rule):
    rows=[r for r in records if r["eligible"]]
    loss=[r[rule]["loss"] for r in rows]
    return dict(attempted=len(records),eligible=len(rows),excluded=len(records)-len(rows),
        strict=sum(r["truth"]!=0 and r[rule]["sign"]!=0 for r in rows),
        prediction_ties=sum(r[rule]["sign"]==0 for r in rows),
        recorded_ties=sum(r["truth"]==0 for r in rows),
        reversals=sum(r[rule]["reversal"] for r in rows),
        switched_from_central=sum(r[rule]["pick"]!=r["central"]["pick"] for r in rows),
        mean_regret_pct=percent(avg(loss)),worst_regret_pct=percent(max(loss,default=None)),
        difference_from_central_pp=percent(avg(r[rule]["loss"]-r["central"]["loss"] for r in rows)))


def block(rows):
    by_pair={}
    for a,b in combinations(HELD,2):
        sub=[r for r in rows if r["device_pair"]==(a,b)]
        by_pair[f"{a:02d}-{b:02d}"]={k:stats(sub,k) for k in RULES}
    methods={}
    for rule in RULES:
        methods[rule]=stats(rows,rule)
        pairmeans=[avg(r[rule]["loss"] for r in rows if r["eligible"] and r["device_pair"]==p)
                   for p in combinations(HELD,2)]
        methods[rule]["equal_pair_mean_regret_pct"]=percent(avg(x for x in pairmeans if x is not None))
        methods[rule]["excluding_dut_difference_pp"]={
            str(i):stats([r for r in rows if i not in r["device_pair"]],rule)["difference_from_central_pp"]
            for i in HELD}
    sensitivity={str(m):{rule:stats([r for r in rows if r["eligible"] and r["gap"]>m],rule)
                          for rule in RULES} for m in (D("0.001"),D("0.01"))}
    return dict(rules=methods,pairs=by_pair,sensitivity=sensitivity)


def export(records):
    header=["sample","vdd","vbbn","vbbp","dut_i","dut_j","actual_sign"]
    for k in RULES:
        header += [k+"_sign",k+"_picked",k+"_regret_fraction"]
    values=[header]
    for r in records:
        row=[r["sample"],*r["setting"],*r["device_pair"],r.get("truth","")]
        for k in RULES:
            row+=([r[k]["sign"],r[k]["pick"],format(r[k]["loss"],".15f")] if r["eligible"]
                  else ["","",""])
        values.append(row)
    return csv_bytes(values)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--snapshot",action="store_true")
    a=p.parse_args()
    sources()
    with localcontext() as c:
        c.prec=42
        rows=compare(load(PUBLISHED/"test.csv","test"),locked())
        panels={s:block([r for r in rows if r["sample"]==s]) for s in ("biased","zero")}
        report=dict(schema="sv-external-order-1",evidence="external_historical_reanalysis",
                    new_measurements=0,source_doi="10.18419/DARUS-5866",lock_sha256=LOCK,
                    forecast_commit=PRIOR,test_sha256=RESPONSE,panels=panels)
        outputs={"decisions.csv":export(rows),"report.json":canonical(report)}
    for name,raw in outputs.items():
        path=PUBLISHED/name
        if a.snapshot:
            with path.open("xb") as f:
                f.write(raw)
        require(path.read_bytes()==raw,"changed score "+name)
    for sample,panel in panels.items():
        for rule,d in panel["rules"].items():
            print(sample,rule,d["reversals"],"of",d["strict"],"mean regret pct",
                  d["mean_regret_pct"],"shift pp",d["difference_from_central_pp"],
                  "switches",d["switched_from_central"])
        print("Leave-one-device-out",panel["rules"]["learned"]["excluding_dut_difference_pp"])
    print("Historical external data. No Silicon Verdict devices.")


if __name__=="__main__":
    main()
