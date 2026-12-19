"""Source, independent integer oracle and two registered comparison fixtures."""

import random
from hashlib import sha256

from manufacturing.records import digest, require

from . import model

METHODS = (*model.METHODS, "stagger")
OPERATIONS = ("add", "sub", "cin", "addsub", "fir3", "fir5")
PINS = "set_io CLK 35\nset_io DATA 6\nset_io CAPTURE 10\nset_io OUT 9\n"
PILOT = ((20, "add", "default"), (68, "addsub", "ks"), (20, "fir3", "stagger"))


def sparse(n):
    """Codex-assisted control. Use distance 4, 8 or 16 on aligned carries.

    Alternate ripple and two-input blocks between anchors. Clip each jump
    so that an earlier carry exists at the low end of the chosen block.
    """
    return [0] + [min(i, 16, (i + 1) & -(i + 1)) for i in range(1, n)]


def spec(n, op):
    require(type(n) is int and 8 <= n <= 80 and op in OPERATIONS, "arithmetic task")
    return {
        "add": "",
        "sub": "",
        "cin": "cin",
        "addsub": "sub",
        "fir3": "",
        "fir5": "",
    }[op]


def rtl(n, op, p):
    spec(n, op)
    if not op.startswith("fir"):
        return model.construct(n, op, p)
    shift = 1 if op == "fir3" else 2
    text = model.construct(n, "add", p)
    a, b = (
        ("assign y = a+b;", f"assign y = a + b + (b << {shift});")
        if p is None
        else (" t = b;", f" t = b + (b << {shift});")
    )
    require(text.count(a) == 1, "generator drift")
    return text.replace(a, b)


def plan(n, op, k):
    require(k in METHODS, "unknown candidate")
    if k == "default":
        return None
    if k == "stagger":
        return sparse(n)
    if k in model.BASELINES:
        return model.fixed(n, k)
    return model.select(n, "add" if op.startswith("fir") else op)[0][k]


def reference(op):
    return {
        "add": "a + b",
        "sub": "a - b",
        "addsub": "a + (b ^ {N{sub}}) + sub",
        "cin": "a + b + cin",
        "fir3": "a + 3 * b",
        "fir5": "a + 5 * b",
    }[op]


def mathematical(n, op, a, b, c):
    spec(n, op)
    value = {
        "add": a + b,
        "sub": a - b,
        "cin": a + b + c,
        "addsub": a - b if c else a + b,
        "fir3": a + 3 * b,
        "fir5": a + 5 * b,
    }[op]
    return value % (1 << n)


def oracle(n, op, registered=False):
    extra = spec(n, op)
    decl = ",input " + extra if extra else ""
    param = f",.{extra}({extra})" if extra else ""
    mod = "wrapper" if registered else "top"
    clk = ".clk(clk),.rstn(rstn)," if registered else ""
    top = "input clk,rstn," if registered else ""
    return f"""module compare({top}input [{n - 1}:0] a,b{decl}, output wrong,mutation);
localparam N={n};
wire [N-1:0] y;
{mod} candidate({clk}.a(a),.b(b){param},.y(y));
wire [N-1:0] expected = {reference(op)};
{("reg [N-1:0] one,two; always @(posedge clk) begin one<=expected; two<=one; end" if registered else "")}
wire [N-1:0] delta=y ^ {"two" if registered else "expected"};
assign wrong=|delta;
assign mutation=|(delta ^ 1);
endmodule
"""


def bank(n, op):
    control = spec(n, op)
    decl = ", input " + control if control else ""
    actual = ",t" if control else ""
    port = "wire t;\n" if control else ""
    lines = [
        f"module wrapper(input clk,rstn,input [{n - 1}:0] a,b{decl},output [{n - 1}:0] y);",
        f"wire [{n - 1}:0] u,v,s;",
        port + f"top arithmetic(u,v{actual},s);",
    ]

    def flop(name, start, end):
        lines.append(
            f"sg13cmos5l_dfrbpq_1 bank{name} (.CLK(clk), .RESET_B(rstn), .D({start}), .Q({end}));"
        )

    for name, start, end in (("A", "a", "u"), ("B", "b", "v"), ("Z", "s", "y")):
        for j in range(n):
            flop(f"{name}{j}", f"{start}[{j}]", f"{end}[{j}]")
    if control:
        flop("T0", control, "t")
    return "\n".join(lines + ["endmodule", ""])


def serial(n, op):
    extra = spec(n, op)
    w = 2 * n + bool(extra)
    control = ",buffered[I-1]" if extra else ""
    return f"""module serial(input CLK,DATA,CAPTURE,output OUT);
localparam I={w}, N={n};
reg [I-1:0] buffered;
reg [N-1:0] reply;
wire [N-1:0] result;
top arithmetic(buffered[N-1:0],buffered[N+N-1:N]{control},result);
always @(posedge CLK) begin
  if (!CAPTURE) buffered <= {{buffered[I-2:0],DATA}};
  if (CAPTURE) reply<=result;
  else reply<={{reply[N-2:0],1'b0}};
end
assign OUT=reply[N-1];
endmodule
"""


def vectors(n, op):
    full = (1 << n) - 1
    alt = sum(1 << j for j in range(0, n, 2))
    cases = [
        (0, 0),
        (1, full),
        (full, 1),
        (full, full),
        (alt, full - alt),
        (full - alt, alt),
        (full >> 1, 1),
        (1 << (n - 1), 1 << (n - 1)),
    ]
    cases.extend(((1 << j) - 1, 1) for j in range(1, n + 1))
    seed = int(sha256(f"sv-prefix-vectors-1/{n}/{op}".encode()).hexdigest(), 16)
    sampler = random.Random(seed)
    cases.extend((sampler.getrandbits(n), sampler.getrandbits(n)) for _ in range(48))
    control = bool(spec(n, op))
    for x, y in cases:
        for t in range(1 + control):
            u = x + (y << n) + (t << (2 * n))
            v = mathematical(n, op, x, y, t)
            yield f"{u:0{2 * n + control}b} {v:0{n}b}\n"


def bench(n, op):
    extra = spec(n, op)
    w = 2 * n + bool(extra)
    control = ",bits[I-1]" if extra else ""
    return f"""module tb;
localparam N={n},I={w};
reg [I-1:0] bits;
reg [N-1:0] good;
wire [N-1:0] result;
reg clk=0, data=0, trigger=0;
wire pin;
integer fin,k,r,count=0;
top core(bits[N-1:0],bits[2*N-1:N]{control},result);
serial port(clk,data,trigger,pin);
task pulse;
begin #2; clk=1; #2; clk=0; #1; end
endtask
initial begin
  fin=$fopen("vectors.txt","r");
  if (!fin) $fatal(1,"vectors");
  while (!$feof(fin)) begin
    r=$fscanf(fin,"%b %b\\n",bits,good);
    if (r != 2) $fatal(1,"record");
    #1; if (result!==good) $fatal(1,"arithmetic");
    for(k=I-1;k>=0;k=k-1) begin data=bits[k]; pulse; end
    trigger=1; pulse; trigger=0;
    for(k=N-1;k>=0;k=k-1) begin
      if(pin!==good[k]) $fatal(1,"serial");
      data=1'b0; pulse;
    end
    count=count+1;
  end
  $display("PASS %0d words",count);
  $finish;
end
endmodule
"""


def identity(n, op, k):
    p = plan(n, op, k)
    source = rtl(n, op, p)
    return {
        "width": n,
        "operation": op,
        "method": k,
        "graph": p,
        "sha256": digest(source.encode()),
    }
