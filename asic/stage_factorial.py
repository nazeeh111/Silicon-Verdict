"""Generate the three additional cells in the fixed-area monitor experiment."""
from pathlib import Path
import argparse
import json
import hashlib

import stage_counter
import stage_phase
from phase import variant


MODES = ("plain","ring","dual")


def stage(mode):
    if mode not in MODES:
        raise ValueError("unknown mode")
    dst=Path("build/matrix")/mode
    if mode!="plain":
        stage_counter.stage()
        src=stage_counter.OUT
    else:
        src=Path(".")
    data={k:(src/k).read_text() for k in ("src/project.v","test/tb.sv","test/xunit.py")}
    info=Path("info.yaml").read_text()
    config=json.loads(Path("src/config.json").read_bytes())
    config["SYNTH_STRATEGY"]="AREA 0"
    if mode=="dual":
        # Generate the select mux from the primary first. Then reuse exactly
        # the verified counter replacement in the independently staged file.
        primary=Path("src/project.v").read_text()
        staged=variant(primary)
        start="    reg [7:0] a0,"
        stop="    wire load ="
        section=data["src/project.v"].split(start)[1].split(stop)[0]
        body=staged.split(start)[1].split("    wire inject =")[0]
        if body != primary.split(start)[1].split(stop)[0]:
            raise ValueError("incompatible injection point")
        marker=chr(96)+"default_nettype wire"
        staged=staged.replace(start+body,start+section,1)
        data["src/project.v"]=staged.replace(marker,Path("asic/johnson.v").read_text()+"\n"+marker)
        pos='    $display("PASS trials='
        data["test/tb.sv"]=data["test/tb.sv"].replace(pos,stage_phase.ADDITIONAL.replace("23372","24909")+pos)
        data["test/xunit.py"]=data["test/xunit.py"].replace(
            'or "PASS trials=276 checks=16717" not in p.stdout:',
            'or "PHASE PASS combinations=512 checks=8192" not in p.stdout or '
            '"PASS trials=276 checks=24909" not in p.stdout:')
        if "24909" not in data["test/xunit.py"] or data["src/project.v"].count("module sv_edge_monitor(")!=1:
            raise ValueError("variant assembly failed")
    data["info.yaml"]=info.replace('title: "Silicon Verdict"',f'title: "Silicon Verdict {mode} mapping study"')
    data["src/config.json"]=json.dumps(config,indent=2)+"\n"
    digests={}
    for k,v in data.items():
        path=dst/k
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(v)
        digests[k]=hashlib.sha256(path.read_bytes()).hexdigest()
    print(json.dumps(digests,sort_keys=True))
    return dst


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=MODES)
    stage(p.parse_args().mode)
