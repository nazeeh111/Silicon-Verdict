"""Obtain the common held-command electrical screen before selecting any bit."""
from decimal import Decimal as D
import json
import re
import shutil
import subprocess

from asic.accumulator.proof import state_map
from asic.accumulator.timing import assumptions
from characterization.toggle.run import library
from manufacturing.records import require, digest
from manufacturing.comparison import CORNERS
from .stage import ROOT


def script():
    original=(ROOT/"manufacturing/extra.tcl").read_text().split('if {$::env(SV_PHASE)')[0]
    require(original.endswith("}\n") and "reg_$kind.json" in original,"timing template")
    return original+"\n".join(assumptions())+"""
foreach kind {max min} {
    report_checks -path_delay $kind -from [all_registers -clock_pins] -to [all_registers -data_pins] -group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json > held_$kind.json
}
puts "SV5_HELD_DONE"
"""


def inspect(raw,reports):
    ff=state_map(raw.decode())
    endpoints={name+"/D":i for name,(i,p) in ff.items()}
    require(len(endpoints)==124,"register census")
    for name in ("limits","setup","fanout"):
        require(not reports[name+".rpt"].strip(),"electrical exception "+name)
    require("slack (MET)" in reports["pulse.rpt"] and "VIOLATED" not in reports["pulse.rpt"],
            "pulse width")
    ann=reports["annotation.rpt"].strip().splitlines()
    missing=[t.strip() for t in ann[1:-1]]
    require(ann[0]==f"Found {len(missing)} unannotated drivers."
            and ann[-1]=="Found 0 partially unannotated drivers." and
            all(re.fullmatch(r"clkload\d+/[XY]",p) and re.search(
                r"\b"+p.split("/")[0]+r"\s+\(\.A\([^)]+\)\);",raw.decode()) for p in missing),
            "lost parasitic loads")
    all_bits=set(range(124))
    # When sampling, count[0] is tied high, extra holds and the echo copies A.
    # The only necessary state-to-state monitor bits are count[1] and count[2].
    targets=set(range(8,120))|{121,122}
    saved={}
    for kind in ("max","min"):
        for mode in ("reg","held"):
            items=json.loads(reports[f"{mode}_{kind}.json"],parse_float=D)["checks"]
            bybit={}
            for item in items:
                q,d=item["startpoint"],item["endpoint"]
                require(item["path_type"]==kind and item["type"]=="check" and
                        d in endpoints and q.endswith("/Q") and q[:-2] in ff,"endpoints")
                start,end=ff[q[:-2]][0],endpoints[d]
                require(start//8==end//8 and end not in bybit,"independence or repeated bit")
                slack=int(round(D(item["slack"])*10**15))
                require(0<slack<25000000, "timing slack")
                bybit[end]=dict(start=start,slack_fs=slack,
                                fs=(20000000-slack if kind=="max" else slack))
            required=all_bits if mode=="reg" else targets
            require(required<=set(bybit), f"missing {mode} {kind} {sorted(required-set(bybit))}")
            saved[mode+"_"+kind]={str(k):bybit[k] for k in sorted(bybit)}
    held=saved["held_max"]
    costs={str(lane):max(r["fs"] for i,r in held.items() if int(i)//8==lane)
           for lane in range(16) if any(int(i)//8==lane for i in held)}
    reference={k:v for k,v in costs.items() if k in ("0","1","14","15")}
    require({"1","14","15"}<=set(reference) and all(v>0 for v in costs.values()),"unresolved control")
    return dict(registers=124,all_registers=saved,reference_fs=reference,
                ceiling_fs=max(reference.values()),bank_fs=costs,unused_clock_loads=sorted(missing),
                tcl_sha256=digest(script().encode()))


def run(sta,files,dest):
    report,net,sdc,spef,_=files
    output={}
    for c in CORNERS:
        folder=dest/c
        folder.mkdir(exist_ok=False,parents=True)
        for name,data in (("chip.v",net),("chip.spef",spef),("chip.sdc",sdc)):
            (folder/name).write_bytes(data)
        shutil.copyfile(library(c),folder/"cells.lib")
        (folder/"view.tcl").write_text(script())
        log=subprocess.run([sta,"-no_init","-no_splash","-exit","view.tcl"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,text=True,cwd=folder,timeout=300)
        (folder/"view.log").write_text(log.stdout)
        require(log.returncode==0 and "Error:" not in log.stdout and "Warning:" not in log.stdout and
                "REGISTER_CENSUS 124" in log.stdout and "SV5_HELD_DONE" in log.stdout, log.stdout[-900:])
        reports={file.name:file.read_text() for file in folder.iterdir() if file.suffix in (".json",".rpt")}
        detail=inspect(net,reports)
        output[c]=dict(library=digest(library(c).read_bytes()),summary=detail,reports=reports)
    return output
