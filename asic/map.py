"""Map the integrated macro, check lane independence and simulate IHP primitives."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import urllib.request

OUT=Path("build/asic")
PDK=Path("work/pdk")
TOP="tt_um_silicon_verdict"
FLOP="sg13cmos5l_dfrbpq_1"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(fetch=False):
    spec=json.loads(Path("asic/parts.json").read_text())
    for part,digest in spec["sha256"].items():
        dest=PDK/Path(part).name
        if fetch and not dest.exists():
            url="https://raw.githubusercontent.com/{repo}/{revision}/{library}/".format(**spec)+part
            with urllib.request.urlopen(url,timeout=120) as r:
                data=r.read(4000000)
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError("download checksum failed for "+part)
            PDK.mkdir(exist_ok=True,parents=True)
            with dest.open("xb") as f:
                f.write(data)
        if not dest.is_file() or sha(dest)!=digest:
            raise ValueError("missing or mismatched "+part+" (use --fetch for missing files)")
    return spec["revision"]


def topology(net):
    """Trace capture D to launch Q, retaining private cones and structural fingerprints."""
    drivers={}
    cells=net["cells"]
    for name,c in cells.items():
        if c["type"]=="$scopeinfo":
            continue
        if not c["type"].startswith("sg13cmos5l_"):
            raise ValueError("unexpected cell "+c["type"])
        for p,direction in c["port_directions"].items():
            if direction=="output":
                bit,=c["connections"][p]
                if bit in drivers:
                    raise ValueError("multiple drivers")
                drivers[bit]=name
    banks={}
    used=set()
    for k in range(15):
        def field(s):
            return net["netnames"][f"lane_{k}."+s]["bits"]
        q=field("sampled")
        launch=field("a_q")+([] if k==0 else field("b_q"))
        if len(set(q+launch))!=len(q+launch) or any(n in used for n in q+launch):
            raise ValueError("merged bank "+str(k))
        if any(cells[drivers[n]]["type"]!=FLOP for n in q+launch):
            raise ValueError("missing or retimed registers")
        used.update(q+launch)
        ds=[cells[drivers[n]]["connections"]["D"][0] for n in q]
        if ds!=field("comb"):
            raise ValueError("extra capture logic")
        cache={n:"L"+str(i) for i,n in enumerate(launch)}
        cone=set()
        def follow(bit):
            if bit in cache:
                return cache[bit]
            c=cells[drivers[bit]]
            if c["type"]==FLOP:
                raise ValueError("foreign launch source")
            cone.add(drivers[bit])
            inputs=sorted((pin,follow(c["connections"][pin][0]))
                          for pin,d in c["port_directions"].items() if d=="input")
            signature=json.dumps([c["type"],inputs],separators=(",",":"))
            cache[bit]=hashlib.sha256(signature.encode()).hexdigest()
            return cache[bit]
        fingerprint=hashlib.sha256("|".join(follow(n) for n in ds).encode()).hexdigest()
        for prev in banks.values():
            if cone & prev["cells"]:
                raise ValueError("shared combinational gates")
        banks[k]={"cells":cone,"launch":launch,"capture":q,"d":ds,"signature":fingerprint}
    return banks,drivers


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--fetch",action="store_true")
    args=cli.parse_args()
    rev=verify(args.fetch)
    OUT.mkdir(exist_ok=True,parents=True)
    with (OUT/"map.log").open("w") as log:
        subprocess.run(["yosys","-s","../../asic/map.ys"],cwd=OUT,stdout=log,
                       stderr=subprocess.STDOUT,check=True,timeout=900)
    text=(OUT/"map.log").read_text()
    area=float(re.search(r"Chip area for module .*?:\s*([.\d]+)",text)[1])
    net=json.loads((OUT/"map.json").read_text())["modules"][TOP]
    counts=Counter(c["type"] for c in net["cells"].values() if c["type"]!="$scopeinfo")
    banks,_=topology(net)
    lef=(PDK/"sg13cmos5l_stdcell.lef").read_text()
    sizes={n:float(a)*float(b) for n,a,b in re.findall(
        r"^MACRO (\w+).*?\bSIZE\s+([0-9.]+)\s+BY\s+([0-9.]+)",lef,re.M|re.S)}
    physical=sum(sizes[c]*v for c,v in counts.items())
    # This pinned library differs by one cell. Never substitute Liberty for LEF.
    lib=(PDK/"sg13cmos5l_stdcell_typ_1p20V_25C.lib").read_text()
    areas={n:float(a) for n,a in re.findall(r"^  cell \((\w+)\) \{\n +area : (.*?);",lib,re.M)}
    deltas={n:round(sizes[n]-areas[n],6) for n in counts if abs(sizes[n]-areas[n])>1e-6}
    allowed={"sg13cmos5l_a22oi_1":0.0378}
    if any(allowed.get(n)!=d for n,d in deltas.items()):
        raise ValueError("new LEF and Liberty difference")
    if abs(area-sum(areas[c]*v for c,v in counts.items()))>1e-4:
        raise ValueError("Yosys and parsed Liberty disagree")
    subprocess.run(["iverilog","-g2012","-DFUNCTIONAL","-DSIM","-s","tb","-o",OUT/"test.vvp",
                    PDK/"sg13cmos5l_udp.v", PDK/"sg13cmos5l_stdcell.v",OUT/"mapped.v",
                    "test/tb.sv"],check=True,timeout=300)
    sim=subprocess.run(["vvp",OUT/"test.vvp","+n=256"],capture_output=True,text=True,
                       check=True,timeout=900).stdout
    (OUT/"sim.log").write_text(sim)
    if "PASS trials=276 checks=15180" not in sim:
        raise ValueError("simulation incomplete")
    summary={"evidence":"asic_synthesis","pdk":rev,
             "rtl_sha256":sha(Path("src/project.v")),"netlist_sha256":sha(OUT/"mapped.v"),
             "yosys":subprocess.check_output(["yosys","-V"],text=True).strip(),
             "library_area_um2":area,"lef_area_um2":round(physical,5),
             "lef_minus_liberty_per_cell_um2":deltas,"cell_count":sum(counts.values()),
             "register_area_um2":round(counts[FLOP]*sizes[FLOP],4),
             "cells":dict(counts),"scoreboard":sim.split("PASS ")[-1].splitlines()[0],
             "banks":[{"lane":k,"registers":len(v["launch"]+v["capture"]),
                       "gates":len(v["cells"]),"pin_sensitive_hash":v["signature"]}
                       for k,v in banks.items()]}
    (OUT/"summary.json").write_text(json.dumps(summary,sort_keys=True,indent=2)+"\n")
    print(area,counts[FLOP],sim)


if __name__=="__main__":
    main()
