"""Four byte recodings. A model response never enters HDL or a command line."""
from contextlib import contextmanager
from pathlib import Path
import json

from infer import METHODS, ROOT, frame, require, sha_file
import designs
import screen

OUT = ROOT / "build/recoding"
TASKS = frame()


def digits(c, signed):
    """Nonzero (sign, shift) entries, least significant first."""
    k = 0
    while c:
        if c % 2:
            s = (2 - c % 4) if signed else 1
            yield s, k
            c -= s
        c //= 2
        k += 1


class Graph:
    """Render and independently execute a fixed straight-line program."""
    def __init__(self, x, y, method):
        require(method in METHODS and 3 <= x < y <= 31 and x%2 and y%2, "task or method")
        self.ops = []
        self.x, self.y = x, y

        def add(op, a, b):
            self.ops.append((op,a,b))
            return len(self.ops)+1

        def mul(a,c):
            return a if c == 1 else add("*",a,c)

        def balanced(words):
            while len(words)>1:
                words = [add("+",words[i],words[i+1]) if i+1 < len(words) else words[i]
                         for i in range(0,len(words),2)]
            return words[0]

        if method == "direct":
            add("+", mul(0,x), mul(1,y))
        elif method == "skew":
            base = add("+",0,1)
            half = add("+",mul(0,x//2),mul(1,y//2))
            add("+",base,add("<<",half,1))
        else:
            terms = {1: [], -1: []}
            for a,c in enumerate((x,y)):
                for s,k in digits(c,method=="signed"):
                    terms[s].append(a if k == 0 else add("<<",a,k))
            high = balanced(terms[1])
            if terms[-1]:
                add("-",high,balanced(terms[-1]))
        self.adders = sum(op in ("+","-") for op,_,_ in self.ops)

    def render(self):
        text = ["module dut(input wire [7:0] a, b, output wire [7:0] y);"]
        words = ["a","b"]
        for i, (op,a,b) in enumerate(self.ops,2):
            v = f"8'd{b}" if op in ("*","<<") else words[b]
            text.append(f"  wire [7:0] n{i} = {words[a]} {op} {v};")
            words.append(f"n{i}")
        text += [f"  assign y = {words[-1]};", "endmodule", ""]
        return "\n".join(text)

    def exhaustive(self):
        # One arbitrary-precision byte lane per input, with 16 guard bits.
        # Mask all lanes after every operation. In subtraction, bias each lane
        # by 256 to prevent cross-lane borrow before taking the low byte.
        n = 65536
        mask = int.from_bytes(b"\xff\x00\x00"*n,"little")
        bias = int.from_bytes(b"\x00\x01\x00"*n,"little")
        def packed(f):
            data = bytearray(3*n)
            data[::3] = bytes(f(v & 255, v >> 8) for v in range(n))
            return int.from_bytes(data,"little")
        q = [packed(lambda a,b:a), packed(lambda a,b:b)]
        for op, a, b in self.ops:
            if op == "+": z = q[a]+q[b]
            elif op == "-": z = bias+q[a]-q[b]
            elif op == "*": z = q[a]*b
            elif op == "<<": z = q[a]<<b
            else: raise ValueError("unknown operation")
            q.append(z & mask)
        require(q[-1]==packed(lambda a,b:(a*self.x+b*self.y)%256), "arithmetic mismatch")


@contextmanager
def screen_context():
    """Use exactly the SV1 wrapper, transitions and route code on a disjoint frame."""
    original = screen.BUILD
    require(not (TASKS.keys() & designs.TASKS.keys()), "task ID collision")
    designs.TASKS.update(TASKS)
    screen.BUILD = OUT
    try:
        yield
    finally:
        screen.BUILD = original
        for task in TASKS:
            del designs.TASKS[task]


def build(item):
    task, method = item
    path = OUT / task / method
    path.mkdir(parents=True,exist_ok=False)
    graph = Graph(*TASKS[task],method)
    graph.exhaustive()
    src = graph.render()
    (path/"dut.v").write_text(src + designs.miter(task) + designs.WRAP)
    (path/"pins.pcf").write_text(designs.PCF)
    screen.run(["yosys","-p",screen.CIRCUIT],path,"yosys.log")
    require("SAT proof finished - no model found: SUCCESS" in (path/"yosys.log").read_text(),
            "proof failed")
    generic = screen.Logic(path/"simple.json")
    ticks = max(generic.simulate(task))
    mapped = screen.Logic(path/"mapped.json")
    mapped.simulate(task)
    ice = json.loads((path/"ice.json").read_bytes())["modules"]["wrapper"]["cells"]
    return dict(task=task, method=method, rtl_sha256=designs.sha(src.encode()),
                sat="pass", exhaustive=65536, ticks=ticks, depth=mapped.depth,
                gates=len(mapped.nodes), cone_sha256=mapped.fingerprint, adders=graph.adders,
                lut=sum(g["type"]=="SB_LUT4" for g in ice.values()),
                carry=sum(g["type"]=="SB_CARRY" for g in ice.values()),
                netlist_sha256=sha_file(path/"ice.json"))


def route(r):
    path = OUT/r["task"]/r["method"]
    require(r["netlist_sha256"] == sha_file(path/"ice.json")
            and (path/"pins.pcf").read_text()==designs.PCF,"altered router inputs")
    return screen.route(r.copy())
