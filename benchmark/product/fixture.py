"""Fixed package pins for an abstract UP5K and a 32-register IHP fixture.

The FPGA pin map models an isolated timing experiment, never a board image.
"""

from .sources import LABELS, need

SEEDS = (1, 2, 3)
PCF = "set_io clk 35\n" + "".join(
    f"set_io {name}[{i}] {pin}\n"
    for name, pins in (
        ("a", [2, 3, 4, 6, 9, 10, 11, 12]),
        ("b", [13, 14, 15, 16, 17, 18, 19, 20]),
        ("y", [23, 25, 26, 27, 28, 31, 32, 34, 36, 37, 38, 39, 40, 41, 42, 43]),
    )
    for i, pin in enumerate(pins)
)

RTL_TEST = """module verify;
  reg [7:0] a,b;
  wire [15:0] y,swapped;
  integer k;
  reg [15:0] expected;
  dut normal(a,b,y);
  dut reverse(b,a,swapped);
  initial begin
    for(k=0;k<65536;k=k+1) begin
      a=k[7:0];
      b=k[15:8];
      expected = (k & 255) * (k >> 8);
      #1;
      if ((y !== expected) || (swapped !== expected))
        $fatal(1,"PRODUCT %d %d %h %h %h",a,b,expected,y,swapped);
    end
    $display("PASS 65536 products in both orders");
    $finish;
  end
endmodule
"""

ICE = """module wrapper(input clk, input [7:0] a,b, output reg [15:0] y);
  reg [7:0] launch_a,launch_b;
  wire [15:0] result;
  dut impl(launch_a,launch_b,result);
  always @(posedge clk) begin
    launch_a <= a;
    launch_b <= b;
    y <= result;
  end
endmodule
"""


def wrapper():
    lines = [
        "module wrapper(input clk, rstn, input [7:0] a,b, output [15:0] y);",
        "wire [7:0] u,v;",
        "wire [15:0] s;",
        "dut arithmetic(.a(u),.b(v),.y(s));",
    ]
    for label, source, sink, n in [
        ("A", "a", "u", 8),
        ("B", "b", "v", 8),
        ("Z", "s", "y", 16),
    ]:
        for i in range(n):
            lines.append(
                f"sg13cmos5l_dfrbpq_1 bank{label}{i} (.CLK(clk), .RESET_B(rstn), .D({source}[{i}]), .Q({sink}[{i}]));"
            )
    return "\n".join(lines + ["endmodule", ""])


ORACLE = """module check(input clk, rstn, input [7:0] a,b, output wrong, mutation);
  reg [15:0] prior, expected;
  always @(posedge clk) begin
    prior <= a*b;
    expected <= prior;
  end
  wire [15:0] seen;
  wrapper chip(clk,rstn,a,b,seen);
  assign wrong = |(expected ^ seen);
  assign mutation = |(expected ^ seen ^ 16'h8000);
endmodule
"""


def start(label, top):
    need(label in LABELS and top in ("dut", "wrapper"), "unknown label")
    text = (
        "read_verilog dut.v"
        + (" ice.v" if top == "wrapper" else "")
        + f"\nhierarchy -check -top {top}\nproc\nflatten\nopt_clean\n"
    )
    if label == "booth":
        text += "select -assert-count 1 t:$mul\nbooth\nselect -assert-none t:$mul\nlog SV_PRODUCT_BOOTH_APPLIED\n"
    return text


def logic(label):
    return (
        start(label, "dut")
        + """synth -top dut -flatten -noabc
clean
check -assert
write_json simple.json
design -reset
"""
        + start(label, "wrapper")
        + """synth_ice40 -top wrapper -device u -json ice.json
check -assert
log SV_LOGIC_DONE
"""
    )


def mapping(label, lib):
    return (
        start(label, "dut")
        + f"""synth -top dut -flatten -noabc
read_liberty -lib -ignore_miss_func {lib}
abc -liberty {lib}
clean
check -assert
read_verilog wrapper.v
hierarchy -check -top wrapper
flatten
splitnets
opt_clean -purge
check -assert
stat -liberty {lib}
write_verilog -noattr -noexpr net.v
log SV_MAPPING_DONE
"""
    )


def proof(net, lib):
    return f"""read_liberty -ignore_miss_func {lib}
read_verilog {net} oracle.v
prep -top check -flatten
async2sync
dffunmap
opt_clean
check -assert
sat -verify -set rstn 1 -seq 3 -prove-skip 2 -prove wrong 0 -show a,b
sat -set rstn 1 -seq 3 -prove-skip 2 -prove mutation 0 -show a,b
"""


def pnr(seed):
    need(seed in SEEDS, "route seed")
    return [
        "nextpnr-ice40",
        "--up5k",
        "--package",
        "sg48",
        "--pcf",
        "pins.pcf",
        "--json",
        "ice.json",
        "--report",
        f"route-{seed}.json",
        "--seed",
        str(seed),
        "--freq",
        "12",
        "--timing-allow-fail",
    ]
