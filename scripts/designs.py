"""Finite frame for SV1. Every expression works in Z/256Z."""
import hashlib
from pathlib import Path

PILOT = ("add", "fir35")
TRAIN = ("add", "sub", "fir35", "fir57", "fir93", "fir117")
TEST = ("fir1311", "fir197")
TASKS = dict(zip(TRAIN + TEST, [(1, 1), (1, -1), (3, 5), (5, 7),
                                (9, 3), (11, 7), (13, 11), (19, 7)]))
EXPERT = ("ripple", "prefix", "select")
MODEL = ("skew", "compress", "split")
METHODS = ("direct",) + EXPERT + MODEL
SEEDS = (11, 29, 47)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def group(method):
    if method in EXPERT:
        return "textbook"
    if method in MODEL:
        return "model"
    if method == "direct":
        return "synthesis"
    raise ValueError(method)


def sample(task):
    return min(EXPERT + MODEL, key=lambda m: sha(f"sv1-draw|{task}|{m}".encode()))


def reference(task):
    x, y = TASKS[task]
    if y < 0:
        return "a - b"
    return f"8'd{x} * a + 8'd{y} * b" if x > 1 else "a + b"


def expected(task, a, b):
    x, y = TASKS[task]
    return (x * a + y * b) & 255


def render(task, method, name="dut"):
    """Expand an implementation without sharing Verilog helpers across candidates."""
    x, y = TASKS[task]
    lines = [f"module {name}(input wire [7:0] a, b, output wire [7:0] y);"]
    if method == "direct":
        lines.append(f"  assign y = {reference(task)};")
    elif method in METHODS:
        def wire(expr, width=8):
            net = f"n{len(lines)}"
            bus = "" if width == 1 else f"[{width-1}:0] "
            lines.append(f"  wire {bus}{net} = {expr};")
            return net

        def shift(net, bits):
            return wire(f"{net} << {bits}") if bits else net

        def merge(u, v, style):
            if style == "ripple":
                carry = "1'b0"
                bits = []
                for k in range(8):
                    p = wire(f"{u}[{k}] ^ {v}[{k}]", 1)
                    bits.append(wire(f"{p} ^ {carry}", 1))
                    if k < 7:
                        carry = wire(f"({u}[{k}] & {v}[{k}]) | ({p} & {carry})", 1)
                return wire("{" + ", ".join(bits[::-1]) + "}")
            if style == "prefix":
                # Seven generated carries. Avoid dead prefix nodes in the RTL.
                p = [wire(f"{u}[{k}] ^ {v}[{k}]", 1) for k in range(8)]
                g = [wire(f"{u}[{k}] & {v}[{k}]", 1) for k in range(7)]
                h = list(p)
                for d in (1, 2, 4):
                    for k in range(6, d-1, -1):
                        g[k] = wire(f"{g[k]} | ({h[k]} & {g[k-d]})", 1)
                        if k >= 2*d:
                            h[k] = wire(f"{h[k]} & {h[k-d]}", 1)
                return wire("{" + ", ".join(p[::-1]) + "} ^ {" +
                            ", ".join(g[::-1]) + ", 1'b0}")
            if style in ("select", "split"):
                low = 4 if style == "select" else (3 if x == 1 else 5)
                high = 8-low
                lo = wire(f"{{1'b0,{u}[{low-1}:0]}} + {{1'b0,{v}[{low-1}:0]}}", low+1)
                zero = wire(f"{u}[7:{low}] + {v}[7:{low}]", high)
                one = wire(f"{u}[7:{low}] + {v}[7:{low}] + {high}'d1", high)
                return wire(f"{{({lo}[{low}] ? {one} : {zero}),{lo}[{low-1}:0]}}")
            if style == "skew" and x == 1:
                # Two-bit carry blocks in a nonuniform 2+3+3 partition.
                lo = wire(f"{{1'b0,{u}[1:0]}} + {{1'b0,{v}[1:0]}}", 3)
                mid = wire(f"{{1'b0,{u}[4:2]}} + {{1'b0,{v}[4:2]}} + {{3'b0,{lo}[2]}}", 4)
                hi = wire(f"{u}[7:5] + {v}[7:5] + {{2'b0,{mid}[3]}}", 3)
                return wire(f"{{{hi},{mid}[2:0],{lo}[1:0]}}")
            return wire(f"{u} + {v}")

        terms = []
        for var, coef in (("a", x), ("b", y)):
            if coef == -1:
                terms += [wire("~b"), wire("8'd1")]
            else:
                terms += [shift(var, k) for k in range(coef.bit_length()) if coef >> k & 1]
        if method == "compress":
            # Split into carry/save rows then use OR-propagate majority carries.
            while len(terms) > 2:
                u, v, w = terms[:3]
                terms = terms[3:] + [wire(f"{u} ^ {v} ^ {w}"),
                                     wire(f"(({u} & {v}) | ({w} & ({u} | {v}))) << 1")]
            u, v = terms
            carries = ["1'b0"]
            for k in range(7):
                carries.append(wire(f"({u}[{k}] & {v}[{k}]) | "
                                    f"(({u}[{k}] | {v}[{k}]) & {carries[-1]})", 1))
            net = wire(f"{u} ^ {v} ^ {{" + ", ".join(carries[::-1]) + "}")
        elif method == "skew" and x > 1:
            # Odd coefficients: factor a+b, put the residual on bits [7:1].
            base = wire("a + b")
            residual = wire(f"(8'd{x//2} * a) + (8'd{y//2} * b)")
            net = wire(f"{base} + ({residual} << 1)")
        else:
            while len(terms) > 1:
                terms = [merge(terms[i], terms[i+1], method) if i+1 < len(terms)
                         else terms[i] for i in range(0, len(terms), 2)]
            net = terms[0]
        lines.append(f"  assign y = {net};")
    else:
        raise ValueError(method)
    return "\n".join(lines + ["endmodule", ""])


def miter(task):
    return f"""module miter(input [7:0] a, b, output mismatch);
wire [7:0] got;
wire [7:0] want = {reference(task)};
dut trial(a,b,got);
assign mismatch = |(got ^ want);
endmodule
"""


WRAP = """module wrapper(input clk, input [7:0] a, b, output reg [7:0] y);
reg [7:0] launch_a, launch_b;
wire [7:0] result;
dut trial(launch_a,launch_b,result);
always @(posedge clk) begin
    launch_a <= a;
    launch_b <= b;
    y <= result;
end
endmodule
"""

# Fixed package pins for *isolated timing experiments*, never a board image.
PCF = "set_io clk 35\n" + "".join(
    f"set_io {port}[{bit}] {pin}\n"
    for port, pins in [("a", [2,3,4,6,9,10,11,12]),
                       ("b", [13,14,15,16,17,18,19,20]),
                       ("y", [23,25,26,27,28,31,32,34])]
    for bit, pin in enumerate(pins))


if __name__ == "__main__":
    root = Path("build/check")
    root.mkdir(exist_ok=True, parents=True)
    for task in TASKS:
        print(task, sample(task))
    (root / "dut.v").write_text(render("fir35","prefix") + miter("fir35") + WRAP)
    (root / "pins.pcf").write_text(PCF)
