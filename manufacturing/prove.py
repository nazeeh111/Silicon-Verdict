"""Check every routed state element against a byte-level next-state function.

The implementation is cut only at named positive-edge DFFs. For the Johnson
monitor the structural step is checked here for every code. test/johnson.v
separately establishes equivalence to an up-counter on reachable states.
"""
import os
from pathlib import Path
import re
import subprocess

from .records import TOP, digest, require

DFF = re.compile(r"\bsg13cmos5l_dfrbpq_1\s+(\w+)\s*\(([^;]+)\);")


def state_map(text, ring, toggle=False):
    names = ["a0", "b0", "a1", "b1"]
    names.extend(["monitor.lo", "monitor.hi"] if ring else ["edges"])
    for i in range(15):
        names.append(f"lane_{i}.sampled")
        names.append(f"lane_{i}.a_q")
        if i:
            names.append(f"lane_{i}.b_q")
    lookup = {f"{word}[{bit}]":8*j+bit for j, word in enumerate(names) for bit in range(8)}
    groups = {}
    pins = {}
    for inst, block in DFF.findall(text):
        p = dict(re.findall(r"\.(\w+)\(([^()]*)\)",block))
        require(set(p)=={"CLK","RESET_B","D","Q"} and inst not in pins, "register format or duplicate")
        q = p["Q"].strip().lstrip("\\")
        if toggle and re.fullmatch(r"lane_([0-9]|1[0-4])\.a_d\[[1-7]\]", q):
            # A[7:1] are wires from the launch FF into the candidate.
            # Only the logical lookup is canonicalized. The cut uses p["Q"].
            q = q.replace(".a_d[", ".a_q[")
        if ring:
            # The top bit of each decoded nibble is the last ring flop itself.
            q = {"edges[3]":"monitor.lo[7]","edges[7]":"monitor.hi[7]"}.get(q,q)
        require(q in lookup, "unexpected or merged output "+q)
        pins[inst] = (lookup.pop(q),p)
        word = q.split("[")[0]
        if word.startswith("lane_"):
            left, right = word.split(".")
            groups[inst] = ("capture_" if right == "sampled" else "launch_")+left[5:].zfill(2)
        else:
            groups[inst] = "inputs" if word in names[:4] else "counter"
    require(not lookup and len(pins)==(400 if ring else 392), "incomplete state "+str(list(lookup)[:5]))
    return names, pins, groups


def harness(text, ring=False, phase=False, *, coefficients=None):
    names, pins, labels = state_map(text, ring, phase=="toggle")
    n = len(pins)

    def cut(cell):
        i,p = pins[cell[1]]
        return (f"assign {p['Q']} = sv_state[{i}]; assign sv_d[{i}] = {p['D']} ;\n"
                f"assign sv_clk[{i}] = {p['CLK']} ; assign sv_reset[{i}] = {p['RESET_B']} ;")

    dut = DFF.sub(cut,text)
    header = "module "+TOP+" ("
    require(dut.count(header)==dut.count(" input clk;")==dut.count("endmodule")==1, "top format")
    dut = dut.replace(header,header+"sv_state,sv_bad,sv_fault_d,sv_fault_clock,sv_fault_reset,sv_fault_out,")
    dut = dut.replace(" input clk;", f""" input clk;
 input [{n-1}:0] sv_state;
 output sv_bad,sv_fault_d,sv_fault_clock,sv_fault_reset,sv_fault_out;
 wire [{n-1}:0] sv_d, sv_truth, sv_clk, sv_reset;""")
    def name(word):
        return "sv_q_"+word.replace(".", "_")
    code = [f"wire [7:0] {name(w)}=sv_state[{j*8}+:8];" for j,w in enumerate(names)]
    code += ["wire [2:0] sv_cmd=uio_in[7:5];", "wire [3:0] sv_sel=uio_in[3:0];",
             "wire sv_inject=ena && (uio_in==8'hff) && ui_in[0];"]
    answers = {w:f"rst_n ? ((ena && sv_cmd=={j}) ? ui_in : {name(w)}) : 0"
               for j,w in enumerate(names[:4],1)}
    if ring:
        lo, hi = name("monitor.lo"),name("monitor.hi")
        code.append(f"wire sv_inc_hi=ena && {lo}[7] && !{lo}[6];")
        for word, enable in (("monitor.lo","ena"),("monitor.hi","sv_inc_hi")):
            q=name(word)
            answers[word]="!rst_n ? 0 : "+enable+" ? {"+q+"[6:0],~"+q+"[7]} : "+q
        def parity(q):
            return "{"+",".join("^("+q+"&8'h"+mask+")" for mask in ("80","88","aa","ff"))+"}"
        code.append("wire [7:0] sv_count={"+parity(hi)+","+parity(lo)+"};")
    else:
        answers["edges"]="rst_n ? sv_q_edges+ena : 0"
        code.append("wire [7:0] sv_count=sv_q_edges;")
    result = "sv_count"
    for i in range(15):
        lane = f"lane_{i}."
        result = f"(sv_sel=={i}) ? {name(lane+'sampled')} : "+result
        allow = f"ena && (uio_in[4] || sv_sel=={i})"
        args = []
        for l in "ab" if i else "a":
            word = lane+l+"_q"
            arg = name(word)
            answers[word]=(f"!rst_n ? 0 : ({allow} && sv_cmd==5) ? sv_q_{l}0 : "
                           f"({allow} && sv_cmd==6) ? sv_q_{l}1 : {arg}")
            if phase == "toggle":
                # Independent reference. Inverting bit 0 adds one when even,
                # and subtracts one when odd. B and A[7:1] remain fixed.
                if l == "a":
                    arg = f"(sv_inject ? ({arg}[0] ? {arg}-8'd1 : {arg}+8'd1) : {arg})"
                args.append(arg)
            else:
                args.append(f"(sv_inject ? sv_q_{l}1 : {arg})" if phase else arg)
        if i==0:
            out=args[0]
        elif i in (1,14):
            out=args[0]+"^"+args[1]
        elif coefficients is not None:
            require(len(coefficients)==2 and not phase and not ring, "standard paired vehicle required")
            a,b=coefficients[int(i>=8)]
            require(type(a) is int and type(b) is int and 1<=a<=255 and 1<=abs(b)<=255,
                    "invalid signed coefficients")
            op="+" if b>0 else "-"
            out=f"8'd{a}*{args[0]} {op} 8'd{abs(b)}*{args[1]}"
        elif i<8:
            out=args[0]+"+"+args[1]
        else:
            out="8'd3*"+args[0]+"+8'd5*"+args[1]
        answers[lane+"sampled"]=out
    for j,w in enumerate(names):
        code.append(f"assign sv_truth[{j*8}+:8]={answers[w]};")
    code.append("wire [7:0] sv_normal="+result+";")
    code.append("""wire [7:0] sv_diag=sv_sel==0 ? sv_q_a0 : sv_sel==1 ? sv_q_b0 :
       sv_sel==2 ? sv_q_a1 : sv_sel==3 ? sv_q_b1 : sv_sel==4 ? 83 : sv_sel==5 ? 86 : 0;
wire [7:0] sv_reply=!ena ? 0 : sv_cmd==7 ? sv_diag : sv_normal;
wire sv_data=(sv_truth!=sv_d) || sv_reply!=uo_out || uio_out!=0 || uio_oe!=0;
wire sv_clock=(sv_clk!={NUM{clk}});
assign sv_bad=sv_data || sv_clock || !(&sv_reset);
assign sv_fault_d=((sv_d ^ (NUM'd1 << 48))!=sv_truth);
assign sv_fault_clock=((sv_clk ^ NUM'd1)!={NUM{clk}});
assign sv_fault_reset=!(&(sv_reset ^ NUM'd1));
assign sv_fault_out=((uo_out ^ 8'h40)!=sv_reply);""".replace("NUM",str(n)))
    return dut.replace("endmodule","\n".join(code)+"\nendmodule"), labels


def prove(folder, text, liberty, ring, phase, *, coefficients=None):
    folder.mkdir(parents=True, exist_ok=True)
    model, groups = harness(text, ring, phase, coefficients=coefficients)
    (folder/"check.v").write_text(model)
    recipe = ["read_liberty -ignore_miss_func "+os.path.relpath(liberty,folder),
              "read_verilog -sv check.v", "prep -flatten -top "+TOP,
              "check -assert", "sat -verify -prove sv_bad 0 -show-inputs"]
    faults = ["d","clock","reset","out"]
    recipe += [f"sat -falsify -prove sv_fault_{f} 0" for f in faults]
    (folder/"prove.ys").write_text("\n".join(recipe)+"\n")
    log = folder/"proof.log"
    with log.open("w") as out:
        done = subprocess.run(["yosys","-s","prove.ys"],cwd=folder,stdout=out,stderr=subprocess.STDOUT,
                              timeout=2700)
    receipt = log.read_text()
    if done.returncode:
        raise ValueError(receipt[-1300:])
    require(receipt.count("SAT proof finished - no model found: SUCCESS!") == 1 and
            receipt.count("SAT proof finished - model found: FAIL!") == len(faults), "SAT receipt")
    return dict(registers=len(groups), harness=digest(model.encode()), negative_controls=faults,
                liberty=digest(Path(liberty).read_bytes()), one_transition="equivalent"),groups
