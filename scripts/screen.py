"""Rebuild SV1 screen. Isolated FPGA estimates are not device measurements."""
import argparse
import concurrent.futures
import csv
import json
import os
import subprocess
from pathlib import Path
from statistics import median

from designs import (METHODS, PCF, SEEDS, TASKS, TEST, TRAIN, WRAP, expected,
                     group, miter, render, sample, sha)

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build/screen"
DATA = ROOT / "data"
SAT = "prep -top miter -flatten; sat -verify -prove mismatch 0 -show a,b"
MAPPED = "synth -top dut -flatten -noabc; write_json simple.json; abc -g simple; clean; check -assert; write_json mapped.json"
ICE = "synth_ice40 -device u -top wrapper -json ice.json"
CIRCUIT = "; design -reset; ".join("read_verilog dut.v; " + stage for stage in (SAT, MAPPED, ICE))


def run(cmd, folder, logfile):
    with (folder / logfile).open("wb") as log:
        subprocess.run(cmd, cwd=folder, stdout=log, stderr=subprocess.STDOUT,
                       check=True, timeout=1800)


def transitions():
    # Sequential directed carry transitions plus independent digest-derived pairs.
    endpoints = [(0,0), (255,0), (255,1), (0,255), (128,128), (85,170),
                 (170,85), (127,0), (127,1), (255,255)]
    for old in endpoints:
        for new in endpoints:
            if old != new:
                yield (*old, *new)
    for i in range(256):
        yield tuple(bytes.fromhex(sha(f"sv1-vectors|{i}".encode())[:8]))


OPS = {"AND": lambda a,b: a & b, "OR": lambda a,b: a | b,
       "XOR": lambda a,b: a ^ b, "NOT": lambda a: a ^ 1,
       "MUX": lambda a,b,s: b if s else a, "XNOR": lambda a,b: a ^ b ^ 1,
       "ANDNOT": lambda a,b: a & (1-b), "ORNOT": lambda a,b: a | (1-b),
       "NOR": lambda a,b: (a | b)^1, "NAND": lambda a,b: (a & b)^1,
       "BUF": lambda a: a}


class Logic:
    """Checked topological graph of scalar Yosys gates, with parallel transport delays."""
    def __init__(self, path):
        mod = json.loads(path.read_text())["modules"]["dut"]
        self.ins = mod["ports"]["a"]["bits"] + mod["ports"]["b"]["bits"]
        self.outs = mod["ports"]["y"]["bits"]
        self.nodes = []
        depth = {i: 0 for i in self.ins + ["0","1"]}
        todo = []
        digest = {"0":"0", "1":"1", **{i:f"in{k}" for k,i in enumerate(self.ins)}}
        for cell in mod["cells"].values():
            kind = cell["type"][2:-1]
            assert kind in OPS, cell
            nets = cell["connections"]
            assert all(len(port) == 1 for port in nets.values())
            pins = tuple(nets[k][0] for k in ("A", "B", "S") if k in nets)
            todo.append((kind, pins, nets["Y"][0]))
        while todo:
            pending = []
            for kind, pins, out in todo:
                if not all(i in depth for i in pins):
                    pending.append((kind, pins, out))
                    continue
                assert out not in depth
                depth[out] = max(depth[k] for k in pins) + 1
                args = [digest[k] for k in pins]
                if kind in ("OR","AND","XOR","XNOR","NAND","NOR"):
                    args.sort()
                digest[out] = sha("|".join([kind] + args).encode())
                self.nodes.append((OPS[kind], pins, out))
            if len(pending) == len(todo):
                raise ValueError("undriven, unknown or cyclic graph")
            todo = pending
        self.depth = max(depth[o] for o in self.outs)
        self.fingerprint = sha("|".join(digest[i] for i in self.outs).encode())

    def simulate(self, task):
        # Python big integers simulate one vector pair per bit in parallel.
        # Lift each gate to bit slices, retaining the truth table for unary NOT/MUX.
        v = list(transitions())
        mask = (1 << len(v))-1
        def inputs(offset):
            return {pin:sum(((t[offset+i//8] >> (i%8)) & 1) << j for j,t in enumerate(v))
                    for i,pin in enumerate(self.ins)}
        def check(q, offset):
            for j, t in enumerate(v):
                observed = sum(((q[p] >> j) & 1) << k for k,p in enumerate(self.outs))
                if observed != expected(task,*t[offset:offset+2]):
                    raise ValueError((task,t,offset,observed))
        def gate(op, pins, q):
            if op == OPS["NOT"]:
                return mask ^ q[pins[0]]
            if op == OPS["MUX"]:
                a,b,s = (q[k] for k in pins)
                return (a & ~s) | (b & s)
            if op not in (OPS["XOR"], OPS["AND"], OPS["OR"], OPS["BUF"]):
                # Handle composite primitives without relying on scalar complements.
                return sum(op(*[(q[k] >> j)&1 for k in pins]) << j for j in range(len(v)))
            return op(*(q[k] for k in pins))
        q = {"0":0,"1":mask, **inputs(0)}
        for op,pins,out in self.nodes:
            q[out] = gate(op,pins,q)
        check(q,0)
        old = q.copy()
        q.update(inputs(2))
        settled = [0] * len(v)
        for tick in range(1,self.depth+2):
            updated = q.copy()
            for op,pins,out in self.nodes:
                updated[out] = gate(op,pins,q)
            changed = 0
            for p in self.outs:
                changed |= q[p] ^ updated[p]
            for j in range(len(v)):
                if changed >> j & 1:
                    settled[j] = tick
            if updated == q:
                break
            q = updated
        else:
            raise ValueError("did not settle")
        check(q,2)
        assert any(q[k] != old[k] for k in self.outs)
        return settled


def build(task_method, resume=False):
    task, method = task_method
    folder = BUILD / task / method
    folder.mkdir(exist_ok=True, parents=True)
    rtl = render(task,method)
    source = rtl + miter(task) + WRAP
    design, log = folder/"dut.v", folder/"yosys.log"
    cached = (resume and design.exists() and log.exists() and design.read_text()==source
              and "End of script. Logfile hash:" in log.read_text()
              and CIRCUIT in log.read_text()
              and all((folder/f).is_file() and (folder/f).stat().st_size
                      for f in ("simple.json","mapped.json","ice.json")))
    (folder / "pins.pcf").write_text(PCF)
    if not cached:
        design.write_text(source)
        run(["yosys", "-p", CIRCUIT], folder, "yosys.log")
    if "SAT proof finished - no model found: SUCCESS" not in (folder/"yosys.log").read_text():
        raise RuntimeError(f"missing SAT proof {folder}")
    logic = Logic(folder / "simple.json")
    settled = logic.simulate(task)
    mapped = Logic(folder / "mapped.json")
    mapped.simulate(task)
    ice = json.loads((folder / "ice.json").read_text())["modules"]["wrapper"]["cells"]
    row = dict(task=task, method=method, source=group(method), sampled=int(sample(task)==method),
               rtl_sha256=sha(rtl.encode()), sat="pass", ticks=max(settled), depth=mapped.depth,
               gates=len(mapped.nodes), cone_sha256=mapped.fingerprint,
               lut=sum(g["type"]=="SB_LUT4" for g in ice.values()),
               carry=sum(g["type"]=="SB_CARRY" for g in ice.values()))
    print(task,method,row["ticks"],row["depth"],flush=True)
    return row, [dict(task=task,method=method,index=k,settle_tick=tick)
                 for k,tick in enumerate(settled)]


def route(row):
    folder = BUILD / row["task"] / row["method"]
    periods = []
    for seed in SEEDS:
        report = f"route-{seed}.json"
        run(["nextpnr-ice40","--up5k","--package","sg48","--pcf","pins.pcf",
             "--json","ice.json","--report",report,"--seed",str(seed),"--freq","12",
             "--timing-allow-fail"], folder, f"route-{seed}.log")
        timing = json.loads((folder / report).read_text())["fmax"]
        assert len(timing)==1
        (clock,) = timing.values()
        assert clock["constraint"] == 12 and clock["achieved"] > 0
        periods.append(round(1e6/clock["achieved"]))
        row[f"seed_{seed}_ps"] = periods[-1]
    row["route_ps"] = median(periods)
    print(row["task"],row["method"],periods,flush=True)
    return row


def write(path, rows):
    with path.open("w",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("phase",choices=["train","test"])
    p.add_argument("--jobs",type=int,default=min(3,os.cpu_count() or 1))
    p.add_argument("--out",type=Path,default=BUILD/"data")
    args = p.parse_args()
    out = args.out
    out.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        if args.phase == "train":
            rows, times = zip(*pool.map(build, [(t,m) for t in TASKS for m in METHODS]))
            write(out/"vectors.csv", [dict(index=i,a0=a,b0=b,a1=c,b1=d)
                                      for i,(a,b,c,d) in enumerate(transitions())])
            write(out/"settling.csv",[r for table in times for r in table])
            write(out/"features.csv",rows)
            write(out/"train.csv",list(pool.map(route,[r for r in rows if r["task"] in TRAIN])))
        else:
            from choice import check_commitment
            check_commitment(out)
            rows=[r for r in read(out/"features.csv") if r["task"] in TEST]
            for row in rows:
                src=render(row["task"],row["method"])
                folder=BUILD/row["task"]/row["method"]
                assert sha(src.encode())==row["rtl_sha256"]
                assert (folder/"dut.v").read_text()==src+miter(row["task"])+WRAP
                assert (folder/"pins.pcf").read_text()==PCF
                run(["yosys","-qp","read_verilog dut.v; "+ICE], folder, "remap.log")
            write(out/"test.csv",list(pool.map(route,rows)))


if __name__ == "__main__":
    main()
