"""Extract the same DSP block with fill, without fill and with drawing controls."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import re

from asic.accumulator.study import pack,unpack
from . import dsp_fill
from .extraction import macro,probe,full
from .records import TOP,REV,digest,formatted,require

TARGET=probe.BUILD/"dsp"
STORE=dsp_fill.ROOT


def sources():
    d=json.loads((STORE/"density.json").read_bytes())["copy"]
    return macro.controls(d,dsp_fill.original(),dsp_fill.verify())


def extract(kind,stream,rc,out):
    """Preserve the raw capacitor multiset and its SPICE text without executing it."""
    work=TARGET/kind
    row=probe.probe(rc,stream,work,TOP)
    text=(work/"circuit.spice").read_text()
    row["elements"]=dict(Counter(line[0] for line in text.splitlines() if line and line[0].isalpha()))
    warnings=[s for s in (work/"run.log").read_text().splitlines() if
              re.search("error|warning",s,re.I)]
    print(kind,"diagnostics",warnings[:10],flush=True)
    row["diagnostics_sha256"]=digest(formatted(warnings))
    print(kind,row,flush=True)
    caps=full.verify((work/"capacitors.json").read_bytes(),row)
    require(row["capacitors"]>0 and row["ext_counts"]["node"]>0,"empty extraction")
    raw=pack(text)
    require(unpack(raw)==text,"encoding altered network")
    (out/(kind+".json")).write_bytes(formatted(raw))
    row["text_sha256"]=digest(text.encode())
    return kind,row,caps


def scores(results):
    result={}
    for case in ("filler","drawing"):
        result[case]={}
        for i,key in enumerate(("terms","values")):
            a,b=results["bare"][i],results[case][i]
            result[case][key]=dict(common=sum((a&b).values()),removed=sum((a-b).values()),
                                 added=sum((b-a).values()),same=a==b)
    return result


def run(pdk):
    rc=probe.setup(pdk)
    out=TARGET/"reports"
    out.mkdir(parents=True,exist_ok=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        runs=list(pool.map(lambda item:extract(*item,rc,out),sources().items()))
    detail=scores({kind:caps for kind,row,caps in runs})
    report=dict(schema="sv5-fill-response-1",evidence="diagnostic_extraction",physical=False,
                approved=False,decision="HOLD",pdk=REV,extractor=probe.MAGIC,
                method=digest((STORE/"extract.md").read_bytes()),technology=probe.PINS,
                script=digest((probe.HERE/"probe.tcl").read_bytes()),
                records={kind:row for kind,row,caps in runs},scoring=detail)
    print(detail,flush=True)
    (out/"response.json").write_bytes(formatted(report))


def audit(report,raw=None):
    require(report["physical"] is report["approved"] is False and report["decision"]=="HOLD"
            and report["pdk"]==REV and report["extractor"]==probe.MAGIC and
            report["method"]==digest((STORE/"extract.md").read_bytes())
            and report["technology"]==probe.PINS and report["script"]==
            digest((probe.HERE/"probe.tcl").read_bytes()),"unbound comparison")
    observed={}
    for label,buf in sources().items():
        record=report["records"][label]
        require(record["gds"]==digest(buf) and record["capacitors"]==record["elements"]["C"]
                and record["capacitors"]==sum(record["signs"].values()),"wrong GDS or count")
        if raw:
            text=unpack(json.loads(raw[label]))
            require(digest(text.encode())==record["text_sha256"],"SPICE drift")
            caps=sorted(" ".join(x.split()[1:]) for x in text.splitlines()
                        if re.match(r"^C[0-9]+\s",x))
            observed[label]=full.verify(formatted(caps),record)
        if label!="bare":
            for r in report["scoring"][label].values():
                require(r["common"]+r["added"]==record["capacitors"] and
                        r["common"]+r["removed"]==report["records"]["bare"]["capacitors"] and
                        r["same"]==(r["added"]==r["removed"]==0),"multiset totals")
    if raw:
        require(report["scoring"]==scores(observed),"independent recount")
    print(report["scoring"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk",type=Path)
    p.add_argument("--raw",action="store_true")
    p.add_argument("--fetch",action="store_true")
    a=p.parse_args()
    if a.pdk:
        run(a.pdk.resolve())
    else:
        from asic.recurrence import archives
        data,receipt=archives.read("dsp-extract",["response.json"],prefix="audit/pex/dsp/reports/",root=STORE)
        files=None
        if a.raw or a.fetch:
            files=archives.raw(receipt,"dsp-extract",a.fetch)
            files={k:files["audit/pex/dsp/reports/"+k+".json"] for k in full.VARIANTS}
        audit(data["response.json"],files)
