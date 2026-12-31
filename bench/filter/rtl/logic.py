"""A bit-exact gate obligation for an iCE40 serial test wrapper.

The proof covers every sample word, input bit and captured state at a rising
edge. It uses LUT truth tables, majority carry gates and positive-edge D flip-flops with optional synchronous controls.
"""

import re
from collections import Counter


def require(ok, why):
    if not ok:
        raise ValueError(why)


def ident(text):
    require(
        re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", text),
        "use plain Verilog identifiers",
    )
    return text


def interface(doc, top):
    require(set(doc["modules"]) == {top}, "use a single flattened module")
    mod = doc["modules"][top]
    require(
        not mod.get("memories") and "blackbox" not in mod.get("attributes", {}),
        "incomplete logic",
    )
    allowed = {
        "scopeinfo",
        "add",
        "sub",
        "neg",
        "pos",
        "mul",
        "div",
        "mod",
        "divfloor",
        "modfloor",
        "pow",
        "lt",
        "le",
        "gt",
        "ge",
        "eq",
        "ne",
        "eqx",
        "nex",
        "shift",
        "shiftx",
        "shl",
        "shr",
        "sshl",
        "sshr",
        "and",
        "or",
        "not",
        "xor",
        "xnor",
        "logic_and",
        "logic_or",
        "logic_not",
        "reduce_and",
        "reduce_bool",
        "reduce_or",
        "reduce_xor",
        "reduce_xnor",
        "mux",
        "pmux",
        "bwmux",
        "bmux",
        "demux",
        "concat",
        "slice",
        "alu",
        "fa",
        "lcu",
        "macc",
        "sop",
    }
    for item in mod.get("cells", {}).values():
        kind = item["type"]
        require(
            kind.startswith("$") and kind[1:] in allowed,
            f"requires entirely combinational logic, found {kind}",
        )
        for pins in item["connections"].values():
            require(
                all(bit in ("0", "1") or type(bit) is int for bit in pins),
                "undefined value on a cell connection",
            )
    ports = {"input": [], "output": []}
    for name, p in sorted(mod["ports"].items()):
        kind = p["direction"]
        require(kind in ports, "inout and tri-state ports are unsupported")
        bits = p["bits"]
        require(
            bits and all(bit in ("0", "1") or type(bit) is int for bit in bits),
            "undefined port bits",
        )
        ports[kind].append(
            [
                ident(name),
                len(bits),
                int(p.get("signed", 0)),
                int(p.get("offset", 0)),
                int(p.get("upto", 0)),
            ]
        )
    for side in ports.values():
        require(1 <= width(side) <= 128, "use 1 to 128 total bits on each side")
    return ports


def width(side):
    return sum(p[1] for p in side)


def bindings(ports, source, dest):
    assignments = []
    for direction, prefix in [("input", source), ("output", dest)]:
        low = 0
        for name, n, *_ in ports[direction]:
            assignments.append(f".{ident(name)}({prefix}[{low + n - 1}:{low}])")
            low += n
    return ", ".join(assignments)


def shifted(n):
    return "{samples[" + str(n - 2) + ":0], RX}" if n > 1 else "RX"


def wrapper(ports):
    n = width(ports["input"])
    m = width(ports["output"])
    return f"""module top(input wire CLK, input wire RX, output reg TX);
  (* keep *) reg [{n - 1}:0] samples;
  (* keep *) reg [{m - 1}:0] captured;
  (* keep *) wire [{m - 1}:0] y;
  sv_function core({bindings(ports, "samples", "y")});
  always @(posedge CLK) begin
    samples <= {shifted(n)};
    captured <= y;
    TX <= ^captured;
  end
endmodule
"""


def simulation(ports, top):
    n = width(ports["input"])
    m = width(ports["output"])
    return f"""module test;
  reg CLK=0,RX=0;
  // Shift real bits into unknown storage. An @* reference must see
  // a transition even when its first complete sample is all zero.
  reg [{n - 1}:0] samples;
  reg [{m - 1}:0] previous;
  reg [31:0] random_word=32'h6bc4a753;
  wire [{m - 1}:0] result;
  wire TX;
  integer k,checks=0;
  {ident(top)} original({bindings(ports, "samples", "result")});
  sv_mapping mapped(.CLK(CLK),.RX(RX),.TX(TX));
  initial begin
    for (k=0;k<{n + 1025};k=k+1) begin
      RX = (k<{n})?0:(k<{2 * n})?1:random_word[31];
      random_word={{random_word[30:0], random_word[31]^random_word[21]^random_word[1]^random_word[0]}};
      #2; CLK=1; #2;
      if (k>={n} && ((^result)===1'bx || mapped.captured!==result))
        $fatal(1,"capture mismatch at cycle %d",k);
      if(k>{n})begin
        if(TX!==( ^previous )) $fatal(1,"parity mismatch at cycle %d",k);
        checks=checks+1;
      end
      previous=result;
      samples={shifted(n)};
      if(k>={n} && mapped.samples!==samples)
        $fatal(1,"shift failure at cycle %d",k);
      CLK=0; #2;
    end
    $display("PASS %0d",checks);
    $finish;
  end
endmodule
"""


def graph(doc, ports):
    module = doc["modules"]["top"]
    require(not module.get("memories"), "unexpected memory in mapped design")
    wires = module["netnames"]

    def bus(key):
        values = wires[key]["bits"]
        require(
            len(values) > 0 and all(type(x) is int or x in ("0", "1") for x in values),
            "undefined mapped signal",
        )
        return values

    require(set(module["ports"]) == {"CLK", "RX", "TX"}, "wrong pins")
    for name, p in module["ports"].items():
        require(
            bus(name) == p["bits"]
            and len(p["bits"]) == 1
            and p["direction"] == ("output" if name == "TX" else "input"),
            "mismatched port",
        )
    clk, rx, tx = (bus(s)[0] for s in ("CLK", "RX", "TX"))
    require(
        type(clk) is int and type(rx) is int and clk != rx, "invalid clock or data pin"
    )
    n = width(ports["input"])
    m = width(ports["output"])
    samples, captured, y = map(bus, ("samples", "captured", "y"))
    require(
        len(samples) == len(set(samples)) == n and len(y) == len(captured) == m,
        "state dimensions",
    )
    counts = Counter()
    ff = {}
    gates = {}
    controls = {
        "SB_DFF": "",
        "SB_DFFE": "E",
        "SB_DFFSR": "R",
        "SB_DFFSS": "S",
        "SB_DFFESR": "ER",
        "SB_DFFESS": "ES",
    }
    drivers = {clk, rx}
    for cell in module["cells"].values():
        kind = cell["type"]
        if kind == "$scopeinfo":
            require(not cell["connections"], "scope metadata has signals")
            continue
        counts[kind] += 1
        require(
            kind in ("SB_LUT4", "SB_CARRY") or kind in controls,
            "unsupported primitive " + kind,
        )
        pins = cell["connections"]
        require(
            all(
                len(v) == 1 and (v[0] in ("0", "1") or type(v[0]) is int)
                for v in pins.values()
            ),
            "malformed cell connections",
        )
        pin = {k: v[0] for k, v in pins.items()}
        param = cell["parameters"]
        if kind in controls:
            require(
                set(pin) == {"C", "D", "Q", *controls[kind]}
                and pin["C"] == clk
                and not param,
                "flip-flop type",
            )
            out = pin["Q"]
            ff[out] = pin
        elif kind == "SB_LUT4":
            require(
                set(pin) == {"I0", "I1", "I2", "I3", "O"}
                and set(param) == {"LUT_INIT"}
                and re.fullmatch("[01]{16}", param["LUT_INIT"]),
                "invalid LUT",
            )
            out = pin["O"]
            gates[out] = (param["LUT_INIT"], [pin["I" + str(i)] for i in range(4)])
        else:
            require(set(pin) == {"I0", "I1", "CI", "CO"} and not param, "carry pinout")
            out = pin["CO"]
            gates[out] = (None, [pin["I0"], pin["I1"], pin["CI"]])
        require(type(out) is int and out not in drivers, "duplicate or constant driver")
        drivers.add(out)
    state = sorted(ff)
    require(
        tx not in (clk, rx) and not set(samples) & set(captured + [tx]),
        "overlapping state banks",
    )
    require(
        set(samples) <= set(state)
        and set(state) == set(samples) | {k for k in [*captured, tx] if type(k) is int},
        "state outside launch, capture or parity",
    )
    depth = dict.fromkeys([*state, clk, rx, "0", "1"], 0)
    active = set()

    def visit(x):
        require(x != clk, "clock used as data")
        if x in depth:
            return depth[x]
        require(x in gates and x not in active, "missing driver or logic loop")
        active.add(x)
        level = 1 + max(visit(p) for p in gates[x][1])
        active.remove(x)
        depth[x] = level
        return level

    paths = [
        v for pins in ff.values() for key, v in pins.items() if key not in ("Q", "C")
    ]
    for bit in [*gates, *y, *paths]:
        visit(bit)
    metrics = {
        "depth": max(depth[k] for k in paths),
        "lut": counts["SB_LUT4"],
        "carry": counts["SB_CARRY"],
        "registers": len(state),
        "types": dict(counts),
    }

    def net(x):
        return f"w{x}" if type(x) is int else "1'b" + x

    def vector(bits):
        return "{" + ", ".join(net(x) for x in reversed(bits)) + "}"

    def next_bit(k):
        if type(k) is not int:
            return net(k)
        p = ff[k]
        z = net(p["D"])
        if "S" in p:
            z = f"({net(p['S'])} ? 1'b1 : {z})"
        if "R" in p:
            z = f"({net(p['R'])} ? 1'b0 : {z})"
        if "E" in p:
            z = f"({net(p['E'])} ? {z} : {net(k)})"
        return z

    def next_vector(bits):
        return "{" + ", ".join(next_bit(k) for k in reversed(bits)) + "}"

    lines = [
        f"module obligation(input wire [{len(state) - 1}:0] state, input RX, output [3:0] mismatch);",
        *(f"  wire w{k};" for k in sorted(drivers - {clk})),
        f"  assign {net(rx)}=RX;",
        *(f"  assign w{k}=state[{i}];" for i, k in enumerate(state)),
    ]
    for out, (init, args) in sorted(gates.items()):
        if init is None:
            a, b, c = map(net, args)
            expr = f"({a}&{b})|({b}&{c})|({a}&{c})"
        else:
            lines.append(f"  wire [15:0] truth{out}=16'b{init};")
            expr = f"truth{out}[{vector(args)}]"
        lines.append(f"  assign {net(out)}={expr};")
    tests = [
        f"({next_vector(samples)} != {shifted(n)})",
        f"({next_vector(captured)} != expected)",
        f"({vector(y)} != expected)",
        f"({next_vector([tx])} != (^{vector(captured)}))",
    ]
    lines += [
        f"  wire [{n - 1}:0] samples={vector(samples)};",
        f"  wire [{m - 1}:0] expected;",
        f"  sv_reference refgen({bindings(ports, 'samples', 'expected')});",
        "  assign mismatch={" + ",\n    ".join(tests) + "};",
        "endmodule",
    ]
    return "\n".join(lines) + "\n", metrics
