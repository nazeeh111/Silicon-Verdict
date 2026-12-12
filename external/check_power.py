"""Independent high-precision calculation of all held-out-board decisions.

Use a pinned upstream ODS. This verifier intentionally does not import
the estimator or its XML parser. No external board observations are included.
"""
from decimal import Decimal, localcontext
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys
from xml.dom import minidom
import zipfile

SHA = "3f6b7f8c5a71bbbe61ca420a0f347c39ecde1f9618cdcc16bff51643c716b264"
GROUPS = (range(1,7),range(7,13),range(13,18),[18],range(19,22),[22,23],[24])


def read(path):
    if sha256(path.read_bytes()).hexdigest()!=SHA:
        raise ValueError("different input ODS")
    with zipfile.ZipFile(path) as book:
        doc=minidom.parseString(book.read("content.xml"))
    rows=doc.getElementsByTagName("table:table-row")
    timepoints={}
    for i in range(1,25):
        cells=rows[i+1].getElementsByTagName("table:table-cell")
        def value(n):
            return Decimal(cells[n].getAttribute("office:value"))
        if i==14:
            continue
        if value(0)!=i:
            raise ValueError("changed sheet order")
        # Use cached per-register formulas, independent of volts and current.
        timepoints[i]=(10*value(9),4*value(13),value(17))
    return timepoints


def solve(a,b):
    """Solve the 3 by 3 system in raw units by pivoted elimination."""
    system=[list(cols)+[rhs] for cols,rhs in zip(a,b,strict=True)]
    for i in range(3):
        row=max(range(i,3),key=lambda j:abs(system[j][i]))
        system[i],system[row]=system[row],system[i]
        pivot=system[i][i]
        system[i]=[v/pivot for v in system[i]]
        for j in range(3):
            if j==i:
                continue
            factor=system[j][i]
            system[j]=[v-factor*w for v,w in zip(system[j],system[i],strict=True)]
    return [r[3] for r in system]


def repeat(data):
    def x(i):
        early,late,_=data[i]
        return Decimal(1),late,late-early
    def group(i):
        return next(g for g in GROUPS if i in g)
    points={k:[] for k in ("scale10","scale25","average","bias","ridge")}
    for i,j in combinations(data,2):
        train=[k for k in data if k not in group(i) and k not in group(j)]
        columns=list(zip(*(x(k) for k in train)))
        error=[data[k][-1]-data[k][1] for k in train]
        cov=[[sum(m*n for m,n in zip(a,b)) for a in columns] for b in columns]
        rhs=[sum(t*y for t,y in zip(col,error)) for col in columns]
        for k in (1,2):
            # The unit penalty in standardized coordinates becomes the
            # population variance on the diagonal of the unscaled system.
            col=columns[k]
            cov[k][k]+=(sum(v*v for v in col)/len(col)-(sum(col)/len(col))**2)
        w=solve(cov,rhs)
        def predictions(t):
            a,b,_=data[t]
            return a,b,(a+b)/2,b+sum(error)/len(error),b+sum(v*c for v,c in zip(x(t),w))
        a,b=data[i][-1],data[j][-1]
        for method,left,right in zip(points,predictions(i),predictions(j),strict=True):
            predicted=a if left<right else b if left>right else (a+b)/2
            points[method].append((int((a-b)*(left-right)<0),
                                   predicted-min(a,b),(abs(a-left)+abs(b-right))/2))
    for method,rr in points.items():
        n,l,e=zip(*rr)
        yield method,dict(pairs=len(rr),reversed=sum(n),mean_excess_uw=round(float(sum(l)/len(rr)),6),
                          mean_absolute_error_uw=round(float(sum(e)/len(rr)),6))


def verify(source,summary):
    report=json.loads(summary.read_bytes())["study"]["all"]
    with localcontext() as context:
        context.prec=50
        for method,pred in repeat(read(source)):
            if not all(report[method][k]==v for k,v in pred.items()):
                raise ValueError((method,pred,report[method]))
            print(method,pred["pairs"],pred["reversed"],pred["mean_excess_uw"])


if __name__=="__main__":
    verify(Path(sys.argv[1]),Path(__file__).with_name("power.json"))
