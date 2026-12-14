"""Can the third pulse become visible? Audit both register transitions and widths."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from characterization.library import CMOS,verify
from characterization.paired.replay import reference,evaluate
from manufacturing.comparison import CORNERS,fs
from manufacturing.records import digest,formatted,require
from . import evidence,paths,replay,stage
from transitions import PathRecord,score,Signal,expression,logic,FULL


def counter(net,phase):
    """Audit the entire monitor D cone at count 0→1 and count 1→3."""
    require(phase in (0,1),"phase")
    state=(0,1,3,7)
    values={}

    def visit(w):
        if w in values:
            return
        g=net.source.get(w)
        if g and net.out[g]!="Q":
            inputs={k:v for k,v in net.pins[g].items() if k!=net.out[g]}
            expr=expression(net.kind[g],net.out[g])
            for v in inputs.values():
                visit(v)
            signals=[logic(expr,{k:Signal(values[v][i],values[v][2] if i==0 else FULL)
                              for k,v in inputs.items()}) for i in (0,1)]
            old,new=signals
            values[w]=(old.value,new.value,old.stable)
        else:
            if m:=re.fullmatch(r"count\[([0-2])\]",w):
                a,b=[FULL*(i>>int(m[1])&1) for i in state[phase:phase+2]]
            elif w=="extra":
                a=b=0
            elif w in ("ena","rst_n"):
                a=b=FULL
            else:
                m=re.fullmatch(r"uio_in\[([0-7])\]",w)
                require(m,"unexpected monitor source "+w)
                a=b=FULL*(47>>int(m[1])&1)
            values[w]=(a,b,FULL^(a^b))

    cells={}
    for bit in range(4):
        g=net.source["extra" if bit==3 else f"count[{bit}]"]
        cells[bit]=g
        wire=net.pins[g]["D"]
        visit(wire)
        expected=tuple(FULL*(n>>bit&1) for n in state[phase+1:phase+3])
        require(values[wire][:2]==expected and
                values[wire][2]==(0 if bit==phase+1 else FULL),"wrong counter state")
    cap=cells[phase+1]
    node=net.pins[cap]["D"]
    steps=[]
    while True:
        g=net.source[node]
        if net.out[g]=="Q":
            break
        arcs={p:v for p,v in net.pins[g].items() if p!=net.out[g]}
        toggles=[p for p,v in arcs.items() if values[v][0]!=values[v][1]]
        require(len(toggles)==1 and all(values[v][2]==FULL for p,v in arcs.items()
                                      if p!=toggles[0]),"uncertain monitor arc")
        p=toggles[0]
        steps.append((g,p,int(bool(values[arcs[p]][0])),int(bool(values[node][0]))))
        node=arcs[p]
    require(g==cells[phase] and steps and values[node][:2]==(0,FULL),"wrong source FF")
    return PathRecord(FULL,0,g,tuple(reversed(steps))),cap,values


def width(tbl,flops):
    """For each pin, convert local high/low minima to a sufficient input width."""
    result={}
    for e,name in [(0,"high"),(1,"low")]:
        rows=[]
        for g,(i,_) in flops.items():
            width=fs(tbl.width[g,e][1])
            late=fs(tbl.clock(g,e)[1])
            early=fs(tbl.clock(g,1-e)[0])
            rows.append((width+late-early,i,width,late,early))
        worst,index,w,a,b=max(rows)
        require(len(rows)==124 and min(x[0] for x in rows)>0,"pin census")
        result[name]=dict(sufficient_fs=worst,bit=index,pin_fs=w,opening_late_fs=a,
                          closing_early_fs=b,all_sha256=digest(formatted(sorted(rows))))
    return result


def design(files):
    net=paths.Network(files[1])
    tables={c:paths.Delays(net,v) for c,v in files[4].items()}
    rows=[]
    for j in (0,1):
        route,cap,bits=counter(net,j)
        delays={c:score(t,route,cap) for c,t in tables.items()}
        rows.append(paths.describe(net,15,j+1,0,(route,delays,cap,bits)))
    widths={c:width(t,net.registers) for c,t in tables.items()}
    return rows,widths


def simulate(files,rows,dest):
    dest.mkdir(parents=True,exist_ok=False)
    body=(stage.BASE/"tb.sv").read_text()
    code=[body.split("  function automatic")[0],
          body.split("  endfunction\n")[1].split("  task automatic trial(")[0],
          """initial begin
            pulse(0,0); rst_n=1; load(205,2,0);
            check_byte(15,8'ha0); uio=47; #40;"""]
    pins=0
    for i in range(3):
        for phase,r in enumerate(rows):
            if i not in (phase,phase+1):
                continue
            for pin,bit in replay.gates.levels([r],i-phase):
                code.append(f"""if ({reference(pin)} !== 1'b{bit})
                              $fatal(1,"incorrect monitor pin {pin} at {i}");""")
                pins+=1
        code.append("clk=1;#30;clk=0;#30;")
    q=reference(rows[1]["capture_d"])
    # An extra pulse can be hidden by a late D2 at that very pulse.
    code[-1]=f"""if ($test$plusargs("late")) begin force {q}=1'b0; #1; end
        clk=1;#30;clk=0;#30;
        if ($test$plusargs("late")) begin
           release {q}; check_byte(15,8'ha3);
           $display("THREE clocks HIDDEN A3");
        end else begin check_byte(15,8'ha7); $display("THREE clocks REPORTED A7"); end
        $finish; end endmodule"""
    source="\n".join(code)+"\n"
    (dest/"test.sv").write_text(source)
    (dest/"chip.v").write_bytes(files[1])
    models=CMOS/"verilog"
    subprocess.run(["iverilog","-g2012","-s","tb","-o","run.vvp",models/"sg13cmos5l_udp.v",
                   models/"sg13cmos5l_stdcell.v","chip.v","test.sv"],cwd=dest,timeout=180,check=True)
    checks={}
    for case,want in [("normal","THREE clocks REPORTED A7"),("late","THREE clocks HIDDEN A3")]:
        log=subprocess.check_output(["vvp","run.vvp","+"+case],text=True,cwd=dest,timeout=120)
        require(want in log.splitlines(),"counter fault not reproduced")
        checks[case]=want
    return dict(test_sha256=digest(source.encode()),observed=checks,pin_checks=pins,
                injected=q,physical=False,requires_waveform=True)


def requests(rows):
    return {f"count{i+1}-{c}":(r,replay.command(r,c))
            for i,r in enumerate(rows) for c in CORNERS}


def interpret(rows,raw):
    tasks=requests(rows)
    require(set(tasks)==set(raw),"missing timing report")
    scores={}
    for k,(r,tcl) in tasks.items():
        check=evaluate("period",r,raw[k])
        require(check["status"]=="exact","different counter path")
        scores[k]=dict(check,query=digest(tcl.encode()),report=digest(raw[k].encode()))
    return scores


def run(sta,fetch,dest):
    verify()
    results={}
    reports={}
    for key in evidence.DESIGNS:
        files=evidence.record(key,fetch)
        rows,widths=design(files)
        sim=simulate(files,rows,dest/key/"gate")
        print(key,sim,flush=True)
        if sta:
            raw=replay.run(sta,dest/key/"sta",files,requests(rows),2)
            scores=interpret(rows,raw)
            print(key,[(uid,r["required_fs"]) for uid,r in scores.items()],flush=True)
            results[key]=dict(simulation=sim,widths=widths,paths=rows,sta=scores,net=digest(files[1]))
            reports[key]=raw
    if sta:
        target=stage.OUT/"analysis"
        target.mkdir(exist_ok=False,parents=True)
        (target/"monitor.json").write_bytes(formatted(dict(schema="sv5-monitor-1",physical=False,
                    authorized=False,measure_edges_independently=True,layouts=results)))
        (target/"monitor-raw.json").write_bytes(formatted(replay.pack(reports)))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sta",type=Path)
    p.add_argument("--out",type=Path,default=stage.OUT/"monitor")
    p.add_argument("--fetch",action="store_true")
    args=p.parse_args()
    run(args.sta.resolve() if args.sta else None,args.fetch,args.out)
