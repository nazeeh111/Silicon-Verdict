"""Inspect only setting labels and replication structure in the first public file."""
from collections import Counter
import csv
from decimal import Decimal
import json
from source import fetch, require


def label(a):
    d=Decimal(a)
    require(d.is_finite(), "nonfinite setting")
    return format(d.normalize(),"f") if d else "0"


def check_header(h):
    require(len(h)==8 and h[1:7]==["vdd","vbbn","vbbp","frequency","vdd_current","jitter"],
            "unexpected fields")


def structure(path):
    counts=Counter()
    flags=Counter()
    off=Counter()
    with path.open(encoding="utf-8-sig",newline="") as f:
        rows=csv.reader(f)
        head=next(rows)
        check_header(head)
        for row in rows:
            require(len(row)==8,"wrong column count")
            k=tuple(label(x) for x in row[1:4])
            counts[k]+=1
            flags[row[-1]=="[]"]+=1
            if k[1:]==("0","0"):
                off[k[0]]+=1
    dimensions=[]
    for i in range(3):
        axis=sorted({r[i] for r in counts},key=Decimal)
        dimensions.append(dict(size=len(axis),start=axis[:5],end=axis[-5:],zero="0" in axis))
    return dict(dimensions=dimensions,configurations=len(counts),zero_body_bias=len(off),
                rows=sum(counts.values()),replicates=dict(Counter(counts.values()).most_common(12)),
                empty_flag=flags[True],other_flag=flags[False],
                off_first=sorted(off,key=Decimal)[:15],off_last=sorted(off,key=Decimal)[-15:],
                trailing_field=head[-1] if head[-1].isidentifier() else "unspecified")


if __name__=="__main__":
    p,entry=fetch(1)
    print(json.dumps(dict(entry,setting_labels=structure(p)),sort_keys=True))
