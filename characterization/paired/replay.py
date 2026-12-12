"""Replay frozen transition choices through full cell models and independent STA.

A confirmed timing path is a path in a file, with no physical interpretation
without a later calibrated experiment. Missing or divergent results stay visible.
"""
import argparse
import collections
from decimal import Decimal
import json
from pathlib import Path
import re
import shutil
import subprocess

from characterization.exercise.polarity import SENSE, ROOT
from characterization.library import verify, CMOS, LIB
from manufacturing.comparison import ARMS, CORNERS, fs
from manufacturing.records import TOP, digest, formatted, require
from .search import OUT, files, SCHEMA

BASE = ROOT/"build/paired"
PINS = {"period": ("selection.json","plan.md","held_launch_target_bit",
                   "b84d5bee4faf544d5c2868331c8df2a9794a9313e2cc8b5eecf61e5d2dd9df6f"),
        "lead": ("phase-selection.json","phase-plan.md","select_lead_target_bit",
                 "b550876899d3d271f056bddc4241994ab4ac90fa741a242410b36f7e0a07b302")}


def read(kind):
    src, plan, endpoint, pin = PINS[kind]
    raw = (OUT/src).read_bytes()
    require(digest(raw) == pin, "frozen selection changed")
    d = json.loads(raw)
    require(d["schema"] == SCHEMA and d["plan_sha256"] == digest((OUT/plan).read_bytes())
            and d["endpoint"] == endpoint and d["approved_for_testing"] is d["physical"] is False,
            "invalid prediction")
    return d["layouts"]


def expected(a, b, count):
    return [a, a^b]+[(a+b)%256]*6+[(3*a+5*b)%256]*6+[a^b,count]


def reference(pin):
    require(pin == "ui_in[0]" or re.fullmatch(r"\w+/\w+",pin), "pin name")
    return "dut."+pin.replace("/",".")


def tests(kind, layout):
    select = kind == "lead"
    template = (ROOT/"test/tb.sv").read_text().split("  task automatic trial(")[0]
    code = [template, "integer pin_reads=0; reg active=0;",
            "always @(uio or ena or rst_n) if(active) $fatal(1,\"changed command\");", "initial begin"]
    checks = pins = 0

    def readout(a, b, count):
        nonlocal checks
        for lane, value in enumerate(expected(a,b,count)):
            code.append(f"check_byte({lane},{value});")
            checks += 1

    def inspect(rows, after):
        nonlocal pins
        levels = {}
        for r in rows:
            for _,edge,a,b in r["path"]:
                for p in (a,b):
                    want = edge ^ after
                    require(levels.setdefault(p,want) == want, "inconsistent switching pin")
            for p,want in r["case"].items():
                require(levels.setdefault(p,want) == want, "inconsistent side pin")
        for p,value in sorted(levels.items()):
            code.append(f'if ({reference(p)}!==1\'b{value}) $fatal(1,"pin mismatch {p}");')
            pins += 1

    for k,r in layout["comparisons"].items():
        s = r["selected"]
        if s is None:
            continue
        a,b,c,d = s["stimulus"]
        require((a ^ c) + ((b ^ d)<<8) == 1 << s["changing_input"], "wrong input")
        paths = s["paths"]
        require(tuple(x["lane"] for x in paths) == ARMS[k], "replica mismatch")
        for row in paths:
            i = row["lane"]
            delta = expected(a,b,6)[i] ^ expected(c,d,8)[i]
            require(delta & (1<<s["target"]) and row["output"] == s["target"], "unchanged bit")
        if "control_paths" in s:
            extra = s["control_paths"]
            require(select and a^c == 1 and b == d and
                    [(r["lane"], r["output"]) for r in extra] == [(0,0), (1,0), (14,0)],
                    "wrong reference lanes or input change")
            paths = paths + extra
        for late in ([False, True] if select else [False]):
            code.append(f"""tests=tests+1; rst_n=0;rise(0,0,0,0);rst_n=1;
              rise(1,{a},1,0);rise(2,{b},1,0);rise(3,{c},1,0);rise(4,{d},1,0);
              rise(5,0,1,0);rise(5,0,1,0);""")
            readout(a,b,6)
            code.append(f"ui=0;uio={255 if select else 208};#30;active=1;")
            inspect(paths,0)
            if late:
                code.append("clk=1;#30;clk=0;#30;")
            code.append("ui=1;#30;" if select else "clk=1;#30;clk=0;#30;")
            inspect(paths,1)
            if not late:
                code.append("clk=1;#30;clk=0;#30;")
            code.append("active=0;#5;")
            readout(a if late else c, b if late else d, 7 if select else 8)
            for i, value in enumerate((a,b,c,d,83,86)):
                code.append(f"check_byte({224+i},{value});")
                checks += 1
    code.append(' $display("PASS trials=%0d checks=%0d",tests,checks); $finish; end endmodule')
    return "\n".join(code)+"\n", {"trials":checks//38, "byte_checks":checks, "pin_checks":pins}


def simulate(kind, d, net, dest, *, false_pin=None):
    dest.mkdir(parents=True, exist_ok=True)
    (dest/"chip.v").write_bytes(net)
    body, receipt = tests(kind,d)
    lib = CMOS/"verilog"
    def play(tag, text):
        (dest/(tag+".sv")).write_text(text)
        subprocess.run(["iverilog","-g2012","-s","tb","-o",tag+".vvp",
                        lib/"sg13cmos5l_udp.v",lib/"sg13cmos5l_stdcell.v","chip.v",tag+".sv"],
                       check=True, cwd=dest,timeout=600)
        process = subprocess.run(["vvp",tag+".vvp"],cwd=dest,stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT,text=True,timeout=600)
        (dest/(tag+".log")).write_text(process.stdout)
        return process
    p = play("replay",body)
    mark = f"PASS trials={receipt['trials']} checks={receipt['byte_checks']}"
    require(p.returncode == 0 and mark in p.stdout.splitlines(), p.stdout[-400:])
    pattern = r"!==1'b([01])\) \$fatal\(1,\"pin mismatch"
    if false_pin is not None:
        reference(false_pin)
        pattern += " " + re.escape(false_pin) + '"'
    wrong, count = re.subn(pattern,
                           lambda m:m[0].replace("1'b"+m[1],"1'b"+str(1-int(m[1]))), body, count=1)
    require(count == 1, "no mutation")
    first = play("negative",wrong)
    require(first.returncode != 0 and "pin mismatch" in first.stdout, "undetected pin error")
    if false_pin is not None:
        require("pin mismatch " + false_pin in first.stdout, "wrong mutation")
        receipt["false_pin"] = false_pin
    return dict(**receipt, test_sha256=digest(body.encode()), netlist_sha256=digest(net),
                false_pin_rejected=True, physical=False)


def command(kind, row):
    """One process per selected path so no case constraints can leak between runs."""
    select = kind == "lead"
    settings = collections.defaultdict(list)
    for pin, value in row["case"].items():
        reference(pin)
        require(value in (0,1), "case bit")
        settings[value].append(pin)
    lines = [
        "read_liberty cells.lib", "read_verilog chip.v", "link_design "+TOP,
        "read_sdc chip.sdc", "read_spef chip.spef",
        "set_case_analysis 1 [get_ports {ena rst_n}]"
    ]
    for bit in range(8):
        value = ((255 if select else 208) >> bit) & 1
        lines.append("set_case_analysis %d [get_ports {uio_in[%d]}]" % (value, bit))
    for value,pins in sorted(settings.items()):
        for pin in sorted(pins):
            lines.append("set a [get_pins {"+pin+"}]")
            lines.append('if {[llength $a] != 1} { error "ambiguous case pin" }')
            lines.append(f"set_case_analysis {value} $a")
    path = row["path"]
    for _,sense,start,end in path:
        reference(start)
        reference(end)
        require(sense in (0,1), "edge")
    if select:
        require(path[0][2]=="ui_in[0]" and path[0][1]==0,"expected rising UI0")
        origin = "-rise_from [get_ports {ui_in[0]}]"
    else:
        origin = "-from [all_registers -clock_pins] "
        origin += ("-rise_through " if not path[0][1] else "-fall_through ")
        origin += "[get_pins {"+path[0][2]+"}]"
    sink = ("-rise_to " if not path[-1][1] else "-fall_to ")+"[get_pins {"+path[-1][3]+"}]"
    lines.append("report_checks -path_delay max "+origin+" "+sink+
                 " -digits 8 -group_path_count 1 -endpoint_path_count 1 -format json > result.json")
    lines.append('puts "END_PROBE"')
    return "\n".join(lines)+"\n"


def evaluate(kind, row, body):
    checks = json.loads(body,parse_float=Decimal)["checks"]
    if not checks:
        return dict(status="missing")
    require(len(checks)==1, "ambiguous endpoint")
    path = checks[0]
    require(path["path_type"]=="max" and path["type"]=="check","unexpected timing type")
    expected_seq = [(p,str(edge)) for _,edge,start,end in row["path"] for p in (start,end)]
    actual = [(p["pin"],SENSE[p["sv_transition"]]) for p in path["source_path"]]
    correct = (path["startpoint"] == expected_seq[0][0] and path["endpoint"] == expected_seq[-1][0]
               and actual == expected_seq)
    if not correct:
        return dict(status="divergent", returned=actual)
    slack = Decimal(path["slack"]) * 10**15
    require(slack.is_finite(), "no slack")
    required = int(round(Decimal(16000000 if kind=="lead" else 20000000)-slack))
    require(-5_000_000 < required < 20_000_000, "out-of-scale score")
    return dict(status="exact", required_fs=required)


def run_sta(sta, kind, label, data, fileset, base):
    record, net, _, spef, sdc = fileset
    require(label == record["id"] and record["gds_sha256"] == data["gds_sha256"], "wrong layout")
    results = {}
    dest = base/kind/label
    dest.mkdir(exist_ok=True,parents=True)
    for k,blob in [("chip.v",net),("chip.spef",spef),("chip.sdc",sdc)]:
        (dest/k).write_bytes(blob)
    for c in CORNERS:
        lib = CMOS/"lib"/LIB[c].name.replace("sg13g2","sg13cmos5l")
        require(digest(lib.read_bytes())==record["timing"][c]["library_sha256"], "library digest")
        shutil.copyfile(lib,dest/"cells.lib")
        for key,row in data["comparisons"].items():
            item = row["selected"]
            if item is None:
                continue
            for probe in item["paths"]:
                index = f"{key}-{c}-{probe['lane']:02}"
                tcl = command(kind, probe)
                (dest/"run.tcl").write_text(tcl)
                # An empty file cannot satisfy the parser if STA fails to write a report.
                (dest/"result.json").write_bytes(b"")
                proc = subprocess.run([sta,"-no_init","-no_splash","-exit","run.tcl"], cwd=dest,
                                      stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=360)
                (dest/(index+".log")).write_text(proc.stdout)
                require(proc.returncode==0 and "END_PROBE" in proc.stdout and
                        "Error:" not in proc.stdout and "Warning:" not in proc.stdout, proc.stdout[-1200:])
                body = (dest/"result.json").read_bytes()
                out = (base/"records"/kind/label)
                out.mkdir(exist_ok=True,parents=True)
                (out/(index+".json")).write_bytes(body)
                results[index] = dict(**evaluate(kind,probe,body), report_sha256=digest(body),
                                      commands_sha256=digest(tcl.encode()))
    return results


def interpret(data, row, key, probes):
    item = row["selected"]
    if item is None:
        return dict(status="no stimulus")
    values = []
    controls = []
    for c in CORNERS:
        quartet = [probes[f"{key}-{c}-{k:02}"] for k in ARMS[key]]
        if any(r["status"] != "exact" for r in quartet):
            return dict(status="unresolved path")
        a,b,x,y = [r["required_fs"] for r in quartet]
        values.extend([x-a,y-b])
        controls.append(min(a,b,x,y)-data["control_fs"][c])
    delta = min(values) if item["direction"] == "direct" else -max(values)
    return dict(status="matched pins", gaps_fs=values, direction=item["direction"],
                margin_fs=delta, control_gap_fs=min(controls),
                clears_25ps=min(delta,min(controls))>50_000,
                both_models_clear_25ps=item["clears_25ps"] and min(delta,min(controls))>50_000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sta", type=Path)
    parser.add_argument("--gates", action="store_true")
    parser.add_argument("--out", type=Path, default=BASE)
    args = parser.parse_args()
    require(args.sta or args.gates, "choose --sta PATH or --gates")
    verify()
    args.out.mkdir(parents=True,exist_ok=True)
    report = dict(physical=False, authorized_for_testing=False,
                  input_hashes={k:v[-1] for k,v in PINS.items()}, scenarios={})
    for kind in PINS:
        for label,data in read(kind).items():
            record = files(label)
            require(data["netlist"] == digest(record[1]), "unexpected netlist")
            out = {}
            tag = kind+"_"+label
            if args.gates:
                out["gate"] = simulate(kind,data,record[1],args.out/"gates"/tag)
                print(tag,out["gate"],flush=True)
            if args.sta:
                paths = run_sta(args.sta.resolve(),kind,label,data,record,args.out)
                out["paths"] = paths
                out["contrasts"] = {k:interpret(data,v,k,paths) for k,v in data["comparisons"].items()}
                print(tag,collections.Counter(p["status"] for p in paths.values()),flush=True)
                print(tag, out["contrasts"],flush=True)
            report["scenarios"][tag] = out
    dest = args.out/"records"
    dest.mkdir(exist_ok=True,parents=True)
    body = formatted(report)
    (dest/"replay.json").write_bytes(body)
    print("Replay SHA-256",digest(body))


if __name__=="__main__":
    main()
