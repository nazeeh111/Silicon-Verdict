"""Drive both edge counts on the intact gates and check internal arc polarities."""
import subprocess
from asic.accumulator.gates import levels
from characterization.library import CMOS
from characterization.paired.replay import reference
from manufacturing.records import require, digest
from .paths import PANELS
from .stage import BASE


def expected(panel,a,b,edges):
    """Closed form. No RTL, symbolic truth table or estimator reused."""
    require(panel in PANELS and type(edges) is int and 0<=edges<=3, "trial type")
    require(all(type(i) is int and 0<=i<256 for i in (a,b)), "stimulus")
    if not edges:
        return [b]*15+[160]
    xor=(a^b) if edges%2 else b
    row=[a,xor]
    for lane in range(2,14):
        x,y=PANELS[panel][1][lane]
        row.append((b*y**edges + a*x*sum(y**i for i in range(edges)))%256)
    return row+[xor,159+(1<<edges)]


def build(data,original,*,extra=None,words=None):
    """A lost path still receives its original transaction and output checks."""
    panel=data["panel"]
    trials={}
    for key,arm in data["arms"].items():
        prior=original["arms"][key]["selected"]
        choice=arm["selected"]
        if prior is not None:
            probes=trials.setdefault(tuple(prior["ab"]),[])
            if choice is not None:
                require(all(prior[k]==choice[k] for k in ("ab","winner","launch","states","target")),
                        "selection mismatch")
                require([q["lane"] for q in choice["paths"]]==arm["lanes"],"incomplete copy panel")
                probes.extend(choice["paths"])
        else:
            require(choice is None,"unregistered gate input")
    for key,items in (extra or {}).items():
        trials.setdefault(key,[]).extend(items)
    # Sentinel transactions independent of the search, including no data activity.
    for ab in ((0,0),(255,255),(26,139),(253,1)):
        trials.setdefault(ab,[])
    code=[(BASE/"tb.sv").read_text().split("  function automatic")[0],
          (BASE/"tb.sv").read_text().split("  endfunction\n")[1].split("  task automatic trial(")[0],
          """reg active=0;
          always @(ui or uio or rst_n or ena) if(active) $fatal(1,"command changed within burst");
          initial begin"""]
    pins=reads=targets=0
    bad_d=None

    def read(a,b,n):
        nonlocal reads
        for lane,v in enumerate(expected(panel,a,b,n) if words is None else words(a,b,n)):
            code.append(f"check_byte({lane},{v});")
            reads+=1

    def probe(paths,after):
        nonlocal pins,bad_d,targets
        points=levels(paths,after)
        if after:
            targets+=len(paths)
            if paths and bad_d is None:
                first=paths[0]
                bad_d=first["capture_d"]
                p=reference(bad_d)
                require(first["path"][-1][3]==bad_d and bad_d.endswith("/D"),"wrong capture")
                # Drive the first D to its *old* value and require the pin checker to fail.
                code.append(f"""if ($test$plusargs("bad_data")) begin
                  force {p}=1'b{first['path'][-1][1]}; #1; end""")
        for i in range(0,len(points),40):
            segment=points[i:i+40]
            want="".join(str(v) for p,v in segment)
            actual="{"+",".join(reference(p) for p,v in segment)+"}"
            code.append(f"""if ({actual} !== {len(segment)}'b{want})
                    $fatal(1,"direction mismatch snapshot {after} group {pins}");""")
            pins+=len(segment)

    for (a,b),paths in sorted(trials.items()):
        for count in (1,2):
            code.append(f"""tests=tests+1; rst_n=0; pulse(0,0); rst_n=1; load({a},{b},0);""")
            read(a,b,0)
            code.append("uio=8'h2f; #40; active=1;")
            probe(paths,0)
            code.append("clk=1; #30; clk=0; #30;")
            probe(paths,1)
            if count==2:
                code.append("""clk=1; #30; clk=0; #30;
                    if ($test$plusargs("extra_pulse")) begin clk=1; #30; clk=0; #30;
                      active=0; #5; check_byte(15,8'ha3); end""")
            code.append("active=0; #5;")
            read(a,b,count)
            if count==2:
                read(a,b,2)
                # Dedicated third edge, distinct from the burst, proves overflow detection.
                code.append(f"pulse(8'h2f,{a});")
                read(a,b,3)
    code.append(' $display("PASS trials=%0d checks=%0d",tests,checks); $finish; end endmodule')
    require(reads==96*len(trials),"byte tally")
    return "\n".join(code)+"\n",dict(words=len(trials),trials=2*len(trials),bus_reads=reads,
            internal_pin_checks=pins,directed_snapshots=targets,mutated_pin=bad_d)


def simulate(folder,net,data,original,*,extra=None,words=None):
    folder.mkdir(parents=True,exist_ok=False)
    body,counts=build(data,original,extra=extra,words=words)
    require(digest(net)==data["net"],"wrong gate netlist")
    (folder/"tb.sv").write_text(body)
    (folder/"chip.v").write_bytes(net)
    lib=CMOS/"verilog"
    subprocess.run(["iverilog","-g2012","-s","tb","-o","dut.vvp",lib/"sg13cmos5l_udp.v",
                    lib/"sg13cmos5l_stdcell.v","chip.v","tb.sv"],cwd=folder,check=True,timeout=300)
    mark="PASS trials=%d checks=%d"%(counts["trials"],counts["bus_reads"])
    mutations={"extra_pulse":"sel=0f expected=a3 actual=a7"}
    if counts["mutated_pin"]:
        mutations["bad_data"]="direction mismatch snapshot 1"
    for k,want in [("reference",mark),*mutations.items()]:
        result=subprocess.run(["vvp","dut.vvp","+"+k],cwd=folder,stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,text=True,timeout=180)
        (folder/(k+".log")).write_text(result.stdout)
        require((result.returncode==0)==(k=="reference")== (mark in result.stdout.splitlines())
                and want in result.stdout, k+"\n"+result.stdout[-700:])
    return dict(counts,testbench=digest(body.encode()),netlist=digest(net),mutations=mutations,
                evidence="functional_gate_simulation",device_tested=False)
