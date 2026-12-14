"""Generate an uncut gate-level test for every credited vector and pin chain."""

import re
import subprocess

from .model import vector
from .polarity import BUILD, CMOS, ROOT, require, sha


def bench(net, scenes, ring, *, template=None):
    """A scene is a transition, shared by any number of path/corner claims."""
    if template is None:
        template = (ROOT / "test/tb.sv").read_text()
    require(template.count("  task automatic trial(") == 1, "changed scoreboard")
    first = template.split("  task automatic trial(")[0]
    prologue = [
        "integer k; reg locked=0;",
        "always @(uio or ui or rst_n or ena) if (locked && (uio!==8'hd0 || ui!==0 || rst_n!==1 || ena!==1))",
        '    $fatal(1,"stimulus changed between edges");',
        "wire [7:0] mid [0:14];",
    ]

    def q(word, bit):
        wire = f"{word}[{bit}]"
        if (
            ring
            and bit == 7
            and word in ("monitor.lo", "monitor.hi")
            and wire not in net.source
        ):
            wire = "edges[3]" if word == "monitor.lo" else "edges[7]"
        ff = net.source[wire]
        require(net.out[ff] == "Q" and re.fullmatch(r"\w+", ff), "incorrect state name")
        return f"dut.{ff}.Q"

    def bank(word):
        return "{" + ",".join(q(word, i) for i in range(7, -1, -1)) + "}"

    for k in range(15):
        prologue.append(f"assign mid[{k}]={bank(f'lane_{k}.sampled')};")
    if ring:
        prologue.append(
            "wire [15:0] mon={" + bank("monitor.hi") + "," + bank("monitor.lo") + "};"
        )
    else:
        prologue.append("wire [7:0] mon=" + bank("edges") + ";")
    expected_monitor = 127 if ring else 7
    steps = []
    transitions = held = count = slots = 0
    for pair, descriptions in sorted(scenes.items()):
        a, b, c, d = vector(pair)
        require(a != c or b != d, "static input")
        steps.extend(
            [
                "tests=tests+1; rst_n=0; rise(0,0,0,0); rst_n=1;",
                f"rise(1,{a},0,0);rise(2,{b},0,0);rise(3,{c},0,0);rise(4,{d},0,0);",
                "rise(5,0,1,0);rise(5,0,1,0);",
                f"for(k=0;k<15;k=k+1) check_byte(k,oracle(k,{a},{b}));",
                "check_byte(15,6);uio=8'hd0;ui=0;#30;locked=1;",
            ]
        )
        active = {}
        quiet = set()
        expected_side = {}
        for desc in descriptions:
            count += 1
            for wire, sense, src, dst in desc["path"]:
                for p in (src, dst):
                    require(
                        active.setdefault(p, sense) == sense, "conflicting transitions"
                    )
            quiet.update(desc["side"])
            if "case" in desc:
                require(set(desc["side"]) == set(desc["case"]), "missing side input")
                for pin, bit in desc["case"].items():
                    require(
                        bit in (0, 1) and expected_side.setdefault(pin, bit) == bit,
                        "different forced value for the same input",
                    )
        require(not quiet.intersection(active), "quiet input supposed to switch")
        transitions += len(active)
        held += len(quiet)
        slots = max(slots, len(quiet))

        def port(pin):
            require(re.fullmatch(r"\w+/\w+", pin), "untrusted pin")
            return "dut." + pin.replace("/", ".")

        for p, n in sorted(active.items()):
            steps.append(f"""if ({port(p)}!==1'b{n}) $fatal(1,"initial pin {p}");""")
        for i, p in enumerate(sorted(quiet)):
            steps.append(f"saved[{i}]={port(p)};")
            if p in expected_side:
                steps.append(
                    f"""if (saved[{i}]!==1'b{expected_side[p]}) $fatal(1,"case pin {p}");"""
                )
        steps.append("clk=1;#30;clk=0;#30;")
        for p, n in sorted(active.items()):
            steps.append(f"""if ({port(p)}!==1'b{1 - n}) $fatal(1,"final pin {p}");""")
        for i, p in enumerate(sorted(quiet)):
            steps.append(
                f"""if ((^saved[{i}]===1'bx)||{port(p)}!==saved[{i}]) $fatal(1,"side pin {p}");"""
            )
        steps.extend(
            [
                "for(k=0;k<15;k=k+1) begin checks=checks+1;",
                f'if (mid[k]!==oracle(k,{a},{b})) $fatal(1,"mid capture"); end',
                f'checks=checks+1; if(mon!=={expected_monitor}) $fatal(1,"mid monitor");',
                "clk=1;#30;clk=0;#30;locked=0;",
                f"for(k=0;k<15;k=k+1) check_byte(k,oracle(k,{c},{d}));",
                "check_byte(15,8);",
            ]
        )
    require(count > 0 and transitions > 0, "no exercises")
    stats = {
        "vectors": len(scenes),
        "claims": count,
        "value_checks": 48 * len(scenes),
        "switching_pins": transitions,
        "side_pins": held,
    }
    body = first + "\n".join(
        prologue
        + [f"reg [{max(slots - 1, 0)}:0] saved; initial begin"]
        + steps
        + [
            '$display("PASS tests=%0d checks=%0d",tests,checks);$finish;end',
            "endmodule",
            "",
        ]
    )
    return body, stats


def execute(label, verilog, net, scenes, ring, check_fault, *, template=None):
    body, stats = bench(net, scenes, ring, template=template)
    work = BUILD / label / "simulate"
    work.mkdir(parents=True, exist_ok=True)
    (work / "chip.v").write_bytes(verilog)
    lib = CMOS / "verilog"

    def run(name, text):
        (work / f"{name}.sv").write_text(text)
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "tb",
                "-o",
                name + ".vvp",
                lib / "sg13cmos5l_udp.v",
                lib / "sg13cmos5l_stdcell.v",
                "chip.v",
                name + ".sv",
            ],
            cwd=work,
            check=True,
        )
        result = subprocess.run(
            ["vvp", name + ".vvp"],
            cwd=work,
            text=True,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        (work / f"{name}.log").write_text(result.stdout)
        return result

    ok = run("check", body)
    receipt = f"PASS tests={stats['vectors']} checks={stats['value_checks']}"
    if ok.returncode != 0 or receipt not in ok.stdout.splitlines():
        raise ValueError(label + " simulation failed " + ok.stdout[-550:])
    if check_fault:
        wrong, count = re.subn(
            r"!==1'b([01])\) \$fatal\(1,\"initial pin",
            lambda m: m[0].replace("1'b" + m[1], "1'b" + str(1 - int(m[1]))),
            body,
            count=1,
        )
        require(count == 1, "mutation absent")
        bad = run("fault", wrong)
        require(
            bad.returncode != 0 and "initial pin" in bad.stdout,
            "wrong direction survived",
        )
    return dict(
        **stats,
        netlist_sha256=sha(verilog),
        testbench_sha256=sha(body.encode()),
        deliberate_polarity_fault="detected" if check_fault else "not_run",
    )
