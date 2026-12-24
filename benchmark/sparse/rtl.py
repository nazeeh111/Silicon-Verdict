"""Integrate each half of a local program into an eight-column carry-save adder."""

from .program import CONTROLS, MODES, check_program, exact, need


def width(p):
    need(exact(p, 4), "product count")
    return 8 * (3 + p)


def terms(p, mask):
    """Return three byte expressions, truncated before the widening addition."""
    need(exact(mask, 8), "phase")
    indices = iter(range(3 + p))

    def take():
        k = next(indices) * 8
        return f"x[{k + 7}:{k}]"

    for j in range(3):
        expr = f"({take()} & {take()})" if j < p else take()
        yield ("~" if mask & (1 << j) else "") + expr


def widen(args):
    return " + ".join("{2'b0, " + a + "}" for a in args)


def cell(sol, n):
    names = [f"x[{8 * j + 7}:{8 * j}]" for j in range(n)]
    for i, (a, b, k) in enumerate(sol["gates"]):
        left = ("~" if k & 1 else "") + names[a]
        right = ("~" if k & 2 else "") + names[b]
        op = "^" if k == 4 else "&"
        yield f"wire [7:0] g{i} = {left} {op} {right};"
        names.append(f"g{i}")
    for target, code in zip(("lo", "hi"), sol["roots"], strict=True):
        value = names[code // 2] if code >= 0 else "8'h00"
        yield f"wire [7:0] {target} = {'~' if code & 1 else ''}{value};"


def source(p, mask, method, sol=None):
    lines = [f"module dut(input [{width(p) - 1}:0] x, output [9:0] y);"]
    need(exact(mask, 8), "phase")
    if method in CONTROLS:
        need(sol is None, "unexpected proposal")
        for name, expr in zip("abc", terms(p, mask), strict=True):
            lines.append(f"wire [7:0] {name} = {expr};")
        if method == "direct":
            lines.append("assign y = " + widen("abc") + ";")
        else:
            lo, hi = {
                "generate": ("(a ^ b) ^ c", "(a & b) | ((a ^ b) & c)"),
                "majority": ("(a ^ b) ^ c", "(a & b) | (a & c) | (b & c)"),
                "split": ("a ^ (b ^ c)", "(b & c) ^ (a & (b ^ c))"),
            }[method]
            lines.extend([f"wire [7:0] lo = {lo};", f"wire [7:0] hi = {hi};"])
    else:
        need(method in MODES and sol is not None, "missing solution")
        check_program(p, mask, sol)
        lines.extend(cell(sol, 3 + p))
    if method != "direct":
        lines.append("assign y = {2'b0, lo} + {1'b0, hi, 1'b0};")
    return "\n".join(lines + ["endmodule", ""])


def reference(p, mask):
    # An independent word formula uses eight-bit products XORed with a phase mask.
    args = []
    for j in range(3):
        index = j + min(j, p)
        part = f"x[{8 * index}+:8]"
        if j < p:
            part = f"({part} & x[{8 * index + 8}+:8])"
        args.append(f"({part} ^ 8'd{255 * ((mask >> j) & 1)})")
    return widen(args)


def oracle(p, mask, sequential=False):
    header = "input clk, rstn, " if sequential else ""
    start = f"module check({header}input [{width(p) - 1}:0] x, output wrong, mutation);\nwire [9:0] seen;\n"
    if sequential:
        start += (
            "wrapper chip(clk,rstn,x,seen);\nreg [9:0] prior, expected;\nalways @(posedge clk) begin\n  prior <= "
            + reference(p, mask)
            + ";\n  expected <= prior;\nend\n"
        )
    else:
        start += (
            "dut impl(x,seen);\nwire [9:0] expected = " + reference(p, mask) + ";\n"
        )
    return (
        start
        + """assign wrong = |(expected ^ seen);
assign mutation = |(expected ^ seen ^ 10'h200);
endmodule
"""
    )


def proof(net, lib=None):
    sequential = lib is not None
    need(net in (("net.v", "routed.v") if sequential else ("dut.v",)), "proof subject")
    start = f"read_liberty -ignore_miss_func {lib}\n" if sequential else ""
    flags = " -set rstn 1 -seq 3 -prove-skip 2" if sequential else ""
    post = "async2sync\ndffunmap\n" if sequential else ""
    return (
        start
        + f"""read_verilog {net} oracle.v
prep -top check -flatten
{post}opt_clean
check -assert
sat -verify{flags} -prove wrong 0 -show x
sat{flags} -prove mutation 0 -show x
"""
    )


def testbench(p, mask):
    # Stimulate every scalar row in each column, followed by mixed binary columns.
    return f"""module trial;
reg [{width(p) - 1}:0] x;
wire [9:0] y;
integer i;
reg [9:0] expected;
reg [{width(p) + 9}:0] vectors [0:4095];
dut chip(x,y);
initial begin
  $readmemh("vectors.hex",vectors);
  for(i=0;i<4096;i=i+1) begin
    {{expected,x}}=vectors[i];
    #1;
    if(y !== expected) $fatal(1,"input %h got %h expected %h",x,y,expected);
  end
  $display("PASS 4096 mixed words");
  $finish;
end
endmodule
"""


def wrapper(p):
    n = width(p)
    lines = [
        f"module wrapper(input clk, rstn, input [{n - 1}:0] x, output [9:0] y);",
        f"wire [{n - 1}:0] u;",
        "wire [9:0] s;",
        "dut arithmetic(.x(u),.y(s));",
    ]
    for label, origin, target, size in [("X", "x", "u", n), ("Z", "s", "y", 10)]:
        for k in range(size):
            lines.append(
                f"sg13cmos5l_dfrbpq_1 bank{label}{k} (.CLK(clk), .RESET_B(rstn), .D({origin}[{k}]), .Q({target}[{k}]));"
            )
    return "\n".join(lines + ["endmodule", ""])
