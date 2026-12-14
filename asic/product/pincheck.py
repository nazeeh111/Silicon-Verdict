"""Verify the stopped preload, the two-edge trial and a separate one-edge rehearsal."""

import re
import subprocess

from benchmark.product.sources import dump, need, put, sha
from characterization.library import CMOS, FIVE

from . import device, pairs, verify


def pin(p):
    instance, port = p.split("/")
    need(
        re.fullmatch(r"[A-Za-z_][\w.$\[\]]*", instance) and re.fullmatch(r"\w+", port),
        "gate identifier",
    )
    name = instance if re.fullmatch(r"\w+", instance) else "\\" + instance + " "
    return "dut." + name + "." + port


def assignments(rows, edge):
    def check(p, v):
        need(
            type(v) is int and v in (0, 1) and found.setdefault(p, v) == v,
            "conflicting gate predictions",
        )

    found = {}
    for row in rows:
        for _, level, src, dst in row["path"]:
            check(src, level ^ edge)
            check(dst, level ^ edge)
        for k, v in row["case"].items():
            check(k, v)
    return dict(sorted(found.items()))


def build(entries, *, grouped=False):
    base = (device.BASE / "tb.sv").read_text().split("    task automatic trial(")[0]
    need(base.count("task automatic scan;") == 1, "probe templates")
    code = [base, "    integer probes=0;", "    initial begin"]
    count = 0
    for t, item in enumerate(entries):
        u, v = item["u"], item["v"]
        ref = pairs.answer(u, v)
        if grouped:
            targets = item["targets"]
            need(
                targets
                and len({tuple(t) for t in targets}) == len(targets)
                and item["bit"] == targets[0][0]
                and all(
                    0 <= a < b < 3 and 0 <= bit < 16 and (v ^ ref["q2"]) & (1 << bit)
                    for bit, a, b in targets
                )
                and [(r["bit"], r["lane"], r["launch"]) for r in item["rows"]]
                == [
                    (bit, lane, item["launch"])
                    for bit, a, b in targets
                    for lane in (a, 5 - a, b, 5 - b)
                ],
                "incorrect joint test assignment",
            )
        need(
            all(item[k] == value for k, value in ref.items())
            and len(item["rows"]) == (4 * len(item["targets"]) if grouped else 4)
            and u ^ v == 1 << item["launch"]
            and ((v ^ item["q2"]) >> item["bit"]) & 1,
            "ordered pair",
        )
        m = item["mask"]
        code.append(f"""        tests={t + 1};
        mask=16'd{m};
        rst_n=0;cycle(0,0);rst_n=1;
        cycle(8'h40,8'd{u & 255});cycle(8'h41,8'd{u >> 8});
        cycle(8'h1c,8'd{m & 255});cycle(8'h1d,8'd{m >> 8});
        cycle(8'h1e,0);cycle(8'h30,255);
        ctrl=0; count=8'ha0;
        for(j=0;j<6;j=j+1) expected[j]=16'd{u};
        scan();scan();cycle(8'h2f,255);
        for(j=0;j<6;j=j+1) expected[j]=16'd{v};
        ctrl=255;count=8'ha1;scan();scan();
        rst_n=0;cycle(0,0);rst_n=1;
        cycle(8'h40,8'd{u & 255});cycle(8'h41,8'd{u >> 8});
        cycle(8'h1c,8'd{m & 255});cycle(8'h1d,8'd{m >> 8});
        cycle(8'h1e,0);cycle(8'h30,255);
        mask=16'd{m}; ctrl=0;count=8'ha0;
        for(j=0;j<6;j=j+1) expected[j]=16'd{u};
        scan();scan();
        uio=8'h2f;ui=255;#60;testing=1;""")
        for edge in (0, 1):
            for p, value in assignments(item["rows"], edge).items():
                expected = f"1'b{value}"
                if not count:
                    expected = (
                        "(" + expected + " ^ ($test$plusargs(\"bad_pin\")?1'b1:1'b0))"
                    )
                code.append(
                    f'        if({pin(p)} !== {expected}) $fatal(1,"gate check {count}");'
                )
                code.append("        probes=probes+1;")
                count += 1
            code.append("        clk=1;#40;clk=0;#40;")
        code.append(f"""        testing=0;ctrl=15;count=8'ha3;
        for(j=0;j<6;j=j+1) expected[j]=16'd{item["q2"]};
        scan();scan();
""")
    n = len(entries)
    mark = f"PASS trials={n} reads={128 * n} pins={count}"
    code.append(f"""        if(tests!={n} || checks!={128 * n} || probes!={count}) $fatal(1,"incomplete");
        $display("{mark}");$finish;
    end
endmodule
`default_nettype wire
""")
    return "\n".join(code), mark


def check(net, entries, result, *, grouped=False):
    body, mark = build(entries, grouped=grouped)
    need(
        sha(body.encode()) == result["testbench"]
        and sha(net) == result["source"]
        and result["population"] == sha(dump(entries))
        and result["models"]
        == {k: FIVE["files"]["verilog/" + k] for k in verify.LIBRARIES}
        and result["physical"] is result["approved"] is False
        and result["log"].splitlines().count(mark) == 1
        and "FATAL:" not in result["log"]
        and "gate check 0" in result["negative"]
        and "PASS" not in result["negative"]
        and "FATAL:" in result["negative"],
        "gate transcript",
    )
    return mark


def run(net, entries, folder, *, grouped=False):
    need(entries, "no gates to exercise")
    body, _mark = build(entries, grouped=grouped)
    put(folder / "tb.sv", body.encode())
    put(folder / "chip.v", net)
    models = [CMOS / "verilog" / k for k in verify.LIBRARIES]
    hashes = {p.name: sha(p.read_bytes()) for p in models}
    need(
        all(FIVE["files"]["verilog/" + k] == v for k, v in hashes.items()), "model hash"
    )
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "simulation",
            *models,
            "chip.v",
            "tb.sv",
        ],
        cwd=folder,
        check=True,
        timeout=300,
    )
    record = {
        "testbench": sha(body.encode()),
        "source": sha(net),
        "models": hashes,
        "population": sha(dump(entries)),
        "physical": False,
        "approved": False,
    }
    for k, arg in (("negative", "+bad_pin"), ("log", "+reference")):
        proc = subprocess.run(
            ["vvp", "simulation", arg],
            cwd=folder,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=1200,
            check=False,
        )
        put(folder / (k + ".rpt"), proc.stdout.encode())
        need(
            (proc.returncode == 0) == (k == "log"),
            "unexpected Icarus status " + proc.stdout[-400:],
        )
        record[k] = proc.stdout
    print(check(net, entries, record, grouped=grouped), flush=True)
    return record
