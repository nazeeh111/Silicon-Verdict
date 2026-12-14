"""Component proofs of the mapped and routed macro with arbitrary initial state.

Partition only the property. Every job reads the same complete cut netlist,
and none constrains any input or state bit. Together the sixteen claims are
the conjunction in asic.accumulator.proof.harness, including clock polarity.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess

from asic.accumulator import proof
from .stage import gold, TOP
from manufacturing.records import digest, require, formatted


def partition(text, *, expression=gold):
    h=proof.harness(text,expression=expression)
    claims=[]
    for i in range(15):
        claims.append(f"assign check_{i} = observed[{8*i}+:8] != want[{8*i}+:8];")
    claims.append("""assign check_15=(observed[123:120]!=want[123:120]) || uo_out!=expected_reply
          || uio_oe!=0 || uio_out!=0 || ck!={124{clk}} || !(&rb);""")
    outputs=",".join(f"check_{i}" for i in range(16))
    head="module "+TOP+"(prior,"
    require(h.count(head)==1 and h.count("endmodule")==1,"proof declaration")
    h=h.replace(head,head+outputs+",").replace("input [123:0] prior;",
        f"input [123:0] prior; output {outputs}; output joint;")
    h=h.replace(head,head+"joint,")
    h=h.replace("endmodule","\n".join(claims)+"\n    assign joint = bad ^ (|{"+outputs+"});\nendmodule")
    return h


def prove(text,dest,workers=3, *, expression=gold):
    dest.mkdir(exist_ok=True,parents=True)
    h=partition(text,expression=expression)
    (dest/"partition.v").write_text(h)
    lib=os.path.relpath(proof.LIB,dest)
    checks=[f"check_{i}" for i in range(16)]+["joint"]+["corrupt_"+k for k in proof.FAULTS]

    def test(port):
        mutation=port.startswith("corrupt_")
        flag="-falsify" if mutation else "-verify"
        script=f"""read_liberty -ignore_miss_func {lib}
read_verilog -sv partition.v
prep -flatten -top {TOP}
check -assert
delete -output o:* w:{port} %d
opt_clean -purge
sat {flag} -prove {port} 0 -show-inputs
"""
        file=dest/(port+".ys")
        file.write_text(script)
        log=dest/(port+".log")
        with log.open("wb") as out:
            result=subprocess.run(["yosys","-s",file.name],cwd=dest,stdout=out,
                                  stderr=subprocess.STDOUT,timeout=900)
        lines=log.read_text()
        expected="model found: FAIL!" if mutation else "no model found: SUCCESS!"
        require(result.returncode==0 and lines.count("SAT proof finished")==1
                and ("SAT proof finished - "+expected) in lines,"failed "+port+"\n"+lines[-850:])
        return port,("counterexample" if mutation else "proved")

    with ThreadPoolExecutor(max_workers=workers) as jobs:
        outcomes=dict(jobs.map(test,checks))
    result=dict(schema="sv5-partition-v1",arbitrary_state_bits=124,property=outcomes,
                net=digest(text.encode()),miter=digest(h.encode()),
                library=digest(proof.LIB.read_bytes()),physical=False)
    (dest/"result.json").write_bytes(formatted(result))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("net",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    print(json.dumps(prove(a.net.read_text(),a.out),sort_keys=True))
