"""Cross-check the small full-adder search with Yosys SAT on an independent circuit template."""

import subprocess

from .program import need


def lookup(names, selector):
    # Unused selector indices select the final legal operand.
    return (
        "".join(
            f"({selector} == 3'd{i}) ? {wire} : " for i, wire in enumerate(names[:-1])
        )
        + names[-1]
    )


def template(size):
    lines = [
        f"module search(input [{9 * size - 1}:0] choices, output feasible, output [7:0] cost);"
    ]
    wires = ["8'haa", "8'hcc", "8'hf0"]
    legal = []
    bills = []
    for j in range(size):
        n = len(wires)
        start = 9 * j
        lines.extend(
            [
                f"wire [2:0] a{j} = choices[{start}+:3];",
                f"wire [2:0] b{j} = choices[{start + 3}+:3];",
                f"wire [2:0] kind{j} = choices[{start + 6}+:3];",
                f"wire [7:0] left{j} = {lookup(wires, 'a' + str(j))};",
                f"wire [7:0] right{j} = {lookup(wires, 'b' + str(j))};",
                f"wire [7:0] y{j} = kind{j}[2] ? (left{j} ^ right{j}) : ((left{j} ^ {{8{{kind{j}[0]}}}}) & (right{j} ^ {{8{{kind{j}[1]}}}}));",
            ]
        )
        wires.append(f"y{j}")
        legal.append(f"(a{j}<b{j} && b{j}<{n} && kind{j}<=4)")
        bills.append(f"(kind{j}[2] ? 8'd17 : 8'd10)")
    for label, truth in (("parity", 0x96), ("majority", 0xE8)):
        tests = [
            f"({out}==8'h{truth:02x} || {out}==8'h{truth ^ 255:02x})"
            for out in wires[3:]
        ]
        lines.append(f"wire {label} = " + " || ".join(tests) + ";")
    lines.append("assign cost = " + " + ".join(bills) + ";")
    lines.append("assign feasible = parity && majority && " + " && ".join(legal) + ";")
    return "\n".join(lines + ["endmodule", ""])


def run(size, limit, expected):
    src = template(size).replace(
        "assign feasible = ", f"assign feasible = cost <= {limit} && "
    )
    script = (
        "read_verilog <<SVEND\n"
        + src
        + "SVEND\nprep -top search\nopt_clean\nsat -show choices,cost -prove feasible 0\n"
    )
    result = subprocess.run(
        ["yosys", "-Q", "-T", "-s", "-"],
        input=script,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=600,
        check=False,
    )
    need(result.returncode == 0, result.stdout[-1000:])
    lines = [s.strip() for s in result.stdout.splitlines() if "SAT proof finished" in s]
    message = "model found: FAIL!" if expected else "no model found: SUCCESS!"
    need(lines == ["SAT proof finished - " + message], result.stdout[-650:])
    print(size, limit, "satisfiable" if expected else "impossible", flush=True)


if __name__ == "__main__":
    for n, bound, hit in (
        (5, 64, True),
        (4, 63, False),
        (5, 63, False),
        (6, 63, False),
    ):
        run(n, bound, hit)
